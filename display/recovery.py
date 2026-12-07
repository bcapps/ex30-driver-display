"""Screen-confirmed re-pairing using short, connectionless Bluetooth LE broadcasts."""
import hmac
import secrets
import time

import dbus
import dbus.service

BLUEZ = "org.bluez"
PROPS = "org.freedesktop.DBus.Properties"
ADV = BLUEZ + ".LEAdvertisement1"
AD = "/com/bcapps/repairAdvertisement"
DISPLAY_UUID = "a3b87d31-e055-489d-9a6e-41067324b943"
CAR_UUID = "6d20c242-98da-4795-9988-a6c966af132d"
ACCEPTED = 4


class RepairCode:
    def __init__(self):
        self.code = ""
        self.session = b""
        self.until = 0
        self.status = 0

    @property
    def visible(self):
        return self.code if time.monotonic() < self.until else ""

    @property
    def reply(self):
        if time.monotonic() >= self.until:
            return b""
        # 0 means enter the code, 1–3 count incorrect attempts, 4 acknowledges success.
        return self.session + bytes([self.status])

    def receive(self, address, packet):
        # A request carries the six-byte Classic address and a fresh three-byte session ID.
        if len(packet) == 9 and packet[:6] == address:
            if time.monotonic() >= self.until:
                self.session = packet[6:]
                self.code = f"{secrets.randbelow(1_000_000):06d}"
                self.until = time.monotonic() + 120
                self.status = 0
            return False
        # Broadcasts repeat. Count each numbered attempt once.
        if (len(packet) != 10 or not self.visible or packet[:3] != self.session
                or packet[3] != self.status + 1 or packet[3] > 3):
            return False
        proof = hmac.digest(self.code.encode("ascii"), address + packet[:4], "sha256")[:6]
        if hmac.compare_digest(proof, packet[4:]):
            self.status = ACCEPTED
            self.code = ""
            return True
        self.status = packet[3]
        if self.status == 3:
            self.code = ""
        return False


class RecoveryService(dbus.service.Object):
    def __init__(self, bus, adapter, receiver):
        super().__init__(bus, AD)
        self.receiver = receiver
        self.address = bytes.fromhex(receiver.address.replace(":", ""))
        self.path = str(adapter.object_path) + "/dev_"
        self.adapter = dbus.Interface(adapter, BLUEZ + ".Adapter1")
        self.manager = dbus.Interface(adapter, BLUEZ + ".LEAdvertisingManager1")
        self.payload = self.advertised = None
        self.wanted = None
        self.scanning = self.changing = False
        self.retry_after = self.retry_delay = 0
        bus.add_signal_receiver(self.added, dbus_interface="org.freedesktop.DBus.ObjectManager",
                                signal_name="InterfacesAdded", bus_name=BLUEZ)
        bus.add_signal_receiver(self.changed, dbus_interface=PROPS, signal_name="PropertiesChanged",
                                bus_name=BLUEZ, path_keyword="path")
        # Receiver.tick starts recovery discovery after the UI event loop is running.

    def added(self, path, interfaces):
        self.changed(BLUEZ + ".Device1", interfaces.get(BLUEZ + ".Device1", {}), (), path)

    def changed(self, interface, props, invalidated, path):
        if interface != BLUEZ + ".Device1" or not str(path).startswith(self.path) or not self.receiver.can_repair():
            return
        data = props.get("ServiceData", {}).get(CAR_UUID)
        if data is None:
            return
        previous = self.receiver.code.reply
        if self.receiver.code.receive(self.address, bytes(data)):
            self.receiver.request_repair()
        if previous != self.receiver.code.reply:
            self.receiver.redraw()
            self.update()

    @dbus.service.method(PROPS, in_signature="s", out_signature="a{sv}")
    def GetAll(self, interface):
        if interface != ADV:
            return {}
        return {"Type": "broadcast", "ServiceData": dbus.Dictionary(
            {DISPLAY_UUID: dbus.ByteArray(self.payload or self.address)}, signature="sv")}

    @dbus.service.method(ADV, in_signature="", out_signature="", sender_keyword="sender")
    def Release(self, sender=None):
        if sender == self.receiver.bluez:
            self.advertised = None

    def failed(self, error):
        self.changing = False
        self.retry_delay = min(300, max(5, self.retry_delay * 2))
        self.retry_after = time.monotonic() + self.retry_delay
        print(f"Bluetooth LE re-pairing unavailable, retry in {self.retry_delay}s: {error}", flush=True)

    def update(self):
        listen = self.receiver.can_repair()
        # Keep the acceptance visible briefly before the Pi reboots.
        reply = self.receiver.code.reply
        wanted = self.address + reply if listen or (self.receiver.restarting and reply) else None
        if wanted != self.wanted:
            self.wanted = wanted
            self.retry_after = self.retry_delay = 0
        if self.changing or time.monotonic() < self.retry_after:
            return

        # The Pi 4 rejects LE Set Random Address during discovery. Publish each
        # broadcast first, then listen for the car with that broadcast active.
        scan = listen and self.advertised == wanted
        if scan != self.scanning:
            try:
                if scan:
                    self.adapter.SetDiscoveryFilter({"Transport": "le", "RSSI": dbus.Int16(-127),
                                                     "DuplicateData": dbus.Boolean(False)})
                    self.adapter.StartDiscovery()
                    if not reply:
                        print("Bluetooth LE re-pairing ready", flush=True)
                else:
                    self.adapter.StopDiscovery()
                self.scanning = scan
            except dbus.DBusException as error:
                self.failed(error)
                return
        if wanted == self.advertised:
            self.retry_after = self.retry_delay = 0
            return
        self.changing = True
        registering = self.advertised is None
        self.payload = wanted

        def done():
            self.changing = False
            self.advertised = wanted if registering else None
            self.update()

        if registering:
            self.manager.RegisterAdvertisement(AD, {}, reply_handler=done, error_handler=self.failed)
        else:
            def remove_failed(error):
                if error.get_dbus_name() == BLUEZ + ".Error.DoesNotExist":
                    done()
                else:
                    self.failed(error)
            self.manager.UnregisterAdvertisement(AD, reply_handler=done, error_handler=remove_failed)
