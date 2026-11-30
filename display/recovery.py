"""Screen-confirmed re-pairing over a separate Bluetooth LE service."""
import secrets
import time

import dbus
import dbus.service

BLUEZ = "org.bluez"
ROOT = "/com/bcapps/repair"
SERVICE = ROOT + "/service"
CHAR = SERVICE + "/code"
AD = "/com/bcapps/repairAdvertisement"
SERVICE_UUID = "a3b87d31-e055-489d-9a6e-41067324b943"
CHAR_UUID = "6d20c242-98da-4795-9988-a6c966af132d"
PROPS = "org.freedesktop.DBus.Properties"
GATT = BLUEZ + ".GattCharacteristic1"
ADV = BLUEZ + ".LEAdvertisement1"


class Denied(dbus.DBusException):
    _dbus_error_name = "org.bluez.Error.NotPermitted"


class RepairCode:
    def __init__(self):
        self.code = ""
        self.peer = None
        self.until = 0
        self.attempts = 0

    def show(self, peer):
        if time.monotonic() >= self.until:
            self.peer = peer
            self.code = f"{secrets.randbelow(1_000_000):06d}"
            self.until = time.monotonic() + 120
            self.attempts = 3
        return bool(self.code and peer == self.peer)

    def accept(self, peer, value):
        if not self.code or peer != self.peer or time.monotonic() >= self.until:
            return False
        accepted = secrets.compare_digest(value, self.code.encode("ascii"))
        self.attempts -= 1
        if accepted or not self.attempts:
            self.code = ""
        return accepted

    @property
    def visible(self):
        return self.code if time.monotonic() < self.until else ""


class Properties(dbus.service.Object):
    def __init__(self, bus, path, interface, values):
        super().__init__(bus, path)
        self.interface, self.values = interface, values

    @dbus.service.method(PROPS, in_signature="s", out_signature="a{sv}")
    def GetAll(self, interface):
        return self.values if interface == self.interface else {}


class Advertisement(Properties):
    @dbus.service.method(ADV, in_signature="", out_signature="")
    def Release(self):
        pass


class CodeCharacteristic(Properties):
    def __init__(self, bus, receiver):
        super().__init__(bus, CHAR, GATT, {
            "UUID": CHAR_UUID, "Service": dbus.ObjectPath(SERVICE),
            "Flags": dbus.Array(["read", "write"], signature="s"),
        })
        self.receiver = receiver

    def peer(self, sender, options):
        if (sender != self.receiver.bluez or not options.get("device") or options.get("offset")
                or options.get("prepare-authorize") or options.get("link", "LE") != "LE"):
            raise Denied("Expected a local Bluetooth LE request")
        return str(options["device"])

    @dbus.service.method(GATT, in_signature="a{sv}", out_signature="ay", sender_keyword="sender")
    def ReadValue(self, options, sender=None):
        peer = self.peer(sender, options)
        ready = self.receiver.can_repair() and self.receiver.code.show(peer)
        self.receiver.redraw()
        # LE can use a private address. Report the real Classic target explicitly.
        return dbus.ByteArray((self.receiver.address + ("+" if ready else "-")).encode("ascii"))

    @dbus.service.method(GATT, in_signature="aya{sv}", out_signature="", sender_keyword="sender")
    def WriteValue(self, value, options, sender=None):
        peer = self.peer(sender, options)
        if not self.receiver.can_repair() or not self.receiver.code.accept(peer, bytes(value)):
            raise Denied("Recovery code unavailable or incorrect")
        self.receiver.request_repair()


class RecoveryService(dbus.service.Object):
    def __init__(self, bus, adapter, receiver):
        super().__init__(bus, ROOT)
        self.receiver = receiver
        self.manager = dbus.Interface(adapter, BLUEZ + ".LEAdvertisingManager1")
        self.registered = self.advertising = self.changing = False
        self.service = Properties(bus, SERVICE, BLUEZ + ".GattService1", {
            "UUID": SERVICE_UUID, "Primary": dbus.Boolean(True),
        })
        self.code = CodeCharacteristic(bus, receiver)
        self.ad = Advertisement(bus, AD, ADV, {
            "Type": "peripheral", "ServiceUUIDs": dbus.Array([SERVICE_UUID], signature="s"),
            "LocalName": receiver.name.rsplit(" ", 1)[-1], "Discoverable": dbus.Boolean(True),
        })
        def advertise():
            self.registered = True
            self.update()

        dbus.Interface(adapter, BLUEZ + ".GattManager1").RegisterApplication(
            ROOT, {}, reply_handler=advertise, error_handler=self.failed)

    def failed(self, error):
        self.changing = False
        print("Bluetooth LE re-pairing unavailable:", error, flush=True)

    def update(self):
        enable = self.receiver.can_repair()
        if not self.registered or self.changing or enable == self.advertising:
            return
        self.changing = True

        def done():
            self.changing = False
            self.advertising = enable
            self.update()

        if enable:
            self.manager.RegisterAdvertisement(AD, {}, reply_handler=done, error_handler=self.failed)
        else:
            self.manager.UnregisterAdvertisement(AD, reply_handler=done, error_handler=self.failed)

    @dbus.service.method("org.freedesktop.DBus.ObjectManager", out_signature="a{oa{sa{sv}}}")
    def GetManagedObjects(self):
        return {SERVICE: {self.service.interface: self.service.values}, CHAR: {GATT: self.code.values}}
