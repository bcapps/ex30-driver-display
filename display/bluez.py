"""One authenticated Bluetooth Classic profile for a dedicated display."""
import json
import os
import socket
import time
from pathlib import Path

import cairo
import dbus
import dbus.service
from gi.repository import GLib
import dashboard_loader
from cluster import PairingPrompt, WAITING_FOR_CAR
from recovery import RecoveryService, RepairCode
from updates import Transfer

SERVICE = "9e457bc1-0291-4dcb-8427-919da22db81f"
PATH = "/com/bcapps/EX30Display"
BLUEZ = "org.bluez"
ADAPTER, DEVICE, AGENT, PROFILE = (BLUEZ + "." + name for name in ("Adapter1", "Device1", "Agent1", "Profile1"))
PROPS = "org.freedesktop.DBus.Properties"
WINDOW = 180


class Rejected(dbus.DBusException):
    _dbus_error_name = "org.bluez.Error.Rejected"


class AdapterNotReady(Exception):
    pass


class Receiver(dbus.service.Object):
    def __init__(self, bus, stream, redraw, quit_loop):
        # Wait for BlueZ before exporting any objects or registering the Classic profile.
        try:
            self.bluez = bus.get_name_owner(BLUEZ)
        except dbus.DBusException as error:
            if error.get_dbus_name() != "org.freedesktop.DBus.Error.NameHasNoOwner":
                raise
            raise AdapterNotReady from error
        root = bus.get_object(BLUEZ, "/")
        objects = dbus.Interface(root, "org.freedesktop.DBus.ObjectManager").GetManagedObjects()
        adapter_path = next((p for p, interfaces in objects.items() if ADAPTER in interfaces), None)
        if not adapter_path:
            raise AdapterNotReady
        self.controller = bus.get_object(BLUEZ, adapter_path)
        self.adapter = dbus.Interface(self.controller, PROPS)
        status = objects[adapter_path][ADAPTER]
        if not status["Powered"]:
            if status.get("PowerState") == "off-enabling":
                raise AdapterNotReady
            try:
                self.adapter.Set(ADAPTER, "Powered", dbus.Boolean(True))
            except dbus.DBusException as error:
                if error.get_dbus_name() not in (BLUEZ + ".Error.Failed", BLUEZ + ".Error.Busy",
                                                 BLUEZ + ".Error.InProgress", BLUEZ + ".Error.NotReady"):
                    raise
                raise AdapterNotReady(f"Waiting for Bluetooth power: {error}") from error
            # Re-read Powered before exporting or registering anything on this bus.
            raise AdapterNotReady
        super().__init__(bus, PATH)
        self.bus, self.stream, self.redraw = bus, stream, redraw
        self.quit_loop = quit_loop
        self.owner_file = Path(os.environ["STATE_DIRECTORY"]) / "car"
        self.owner = self.owner_file.read_text().strip() if self.owner_file.exists() else None
        self.link = None
        self.transfer = Transfer(self.reply) if self.owner and dashboard_loader.available else None
        if self.transfer:
            print("Dashboard update receiver ready", flush=True)
        self.device = None
        self.watch = None
        self.recovery = None
        self.code = RepairCode()
        self.restarting = False
        self.repair_window = False
        self.shown_code = ""
        self.open_until = time.monotonic() + WINDOW
        self.address = str(status["Address"])
        suffix = self.address.replace(":", "")[-4:]
        self.name = "EX30 Display " + suffix
        self.adapter.Set(ADAPTER, "Alias", self.name)
        manager = bus.get_object(BLUEZ, "/org/bluez")
        agents = dbus.Interface(manager, BLUEZ + ".AgentManager1")
        agents.RegisterAgent(PATH, "NoInputNoOutput")
        agents.RequestDefaultAgent(PATH)
        dbus.Interface(manager, BLUEZ + ".ProfileManager1").RegisterProfile(PATH, SERVICE, {
            "Name": self.name, "Role": "server", "Channel": dbus.UInt16(22),
            "RequireAuthentication": dbus.Boolean(True), "RequireAuthorization": dbus.Boolean(False),
        })
        self.adapter.Set(ADAPTER, "PairableTimeout", dbus.UInt32(WINDOW))
        self.adapter.Set(ADAPTER, "DiscoverableTimeout", dbus.UInt32(WINDOW))
        self.pairable(self.owner is None)
        if self.owner:
            self.enable_recovery()
            if Path("/run/ex30-repair-ready").exists():
                opened = Path(os.environ["RUNTIME_DIRECTORY"]) / "repair-opened"
                if not opened.exists():
                    self.open_repair()
                    opened.touch()
                elif not any(v.get(DEVICE, {}).get("Address") == self.owner and
                             v[DEVICE].get("Paired") for v in objects.values()):
                    self.start_window()
        bus.add_signal_receiver(self.daemon_changed, signal_name="NameOwnerChanged",
                                dbus_interface="org.freedesktop.DBus", arg0=BLUEZ)
        GLib.timeout_add(250, self.tick)

    def daemon_changed(self, name, old, new):
        if old == self.bluez:
            # systemd starts a fresh process to register with the new daemon.
            self.quit_loop()

    @property
    def waiting(self):
        if self.restarting:
            return "Restarting to re-pair"
        if self.code.visible:
            return "Re-pair code  " + self.code.visible
        if (not self.owner or self.repair_window) and time.monotonic() < self.open_until:
            return PairingPrompt(self.name)
        if self.owner:
            return WAITING_FOR_CAR
        return "Restart display to pair"

    def enable_recovery(self):
        self.recovery = RecoveryService(self.bus, self.controller, self)

    def can_repair(self):
        return bool(self.owner and not self.link and not self.restarting and not self.repair_window
                    and not (self.transfer and self.transfer.saving))

    def request_repair(self):
        self.restarting = True
        self.redraw()
        # Give the car time to hear the acceptance before stopping Bluetooth.
        def prepare():
            try:
                if Path("/etc/systemd/system/ex30-repair.path").exists():
                    (Path(os.environ["RUNTIME_DIRECTORY"]) / "request-repair").touch()
                else:
                    self.open_repair()
                    self.restarting = False
            except (OSError, dbus.DBusException) as error:
                print("Could not prepare re-pairing:", error, flush=True)
                self.restarting = False
            self.redraw()
            return False
        GLib.timeout_add(4_000, prepare)

    def start_window(self):
        self.repair_window = True
        self.open_until = time.monotonic() + WINDOW
        self.pairable(True)
        self.recovery.update()
        self.redraw()

    def open_repair(self):
        # Drop only the saved car's bond. Other peers cannot claim this window.
        objects = dbus.Interface(self.bus.get_object(BLUEZ, "/"),
                                 "org.freedesktop.DBus.ObjectManager").GetManagedObjects()
        for path, interfaces in objects.items():
            device = interfaces.get(DEVICE, {})
            if device.get("Address") == self.owner and device.get("Adapter") == self.controller.object_path:
                dbus.Interface(self.controller, ADAPTER).RemoveDevice(path)
        self.start_window()

    def pairable(self, enable):
        for setting in ("Pairable", "Discoverable"):
            # Powering up can leave a management command pending for a moment.
            for attempt in range(10):
                if bool(self.adapter.Get(ADAPTER, setting)) == enable:
                    break
                try:
                    self.adapter.Set(ADAPTER, setting, dbus.Boolean(enable))
                    break
                except dbus.DBusException as error:
                    if error.get_dbus_name() != BLUEZ + ".Error.Busy" or attempt == 9:
                        raise
                    time.sleep(0.1)

    def peer(self, device, sender):
        if sender != self.bluez:
            raise Rejected("Expected Bluetooth service")
        props = dbus.Interface(self.bus.get_object(BLUEZ, device), PROPS).GetAll(DEVICE)
        address = str(props["Address"])
        if self.owner != address and (self.owner is not None or time.monotonic() >= self.open_until):
            raise Rejected("Display is paired or pairing has closed")
        return address, props

    @dbus.service.method(AGENT, in_signature="o", out_signature="", sender_keyword="sender")
    def RequestAuthorization(self, device, sender=None):
        self.peer(device, sender)

    @dbus.service.method(AGENT, in_signature="ou", out_signature="", sender_keyword="sender")
    def RequestConfirmation(self, device, passkey, sender=None):
        self.peer(device, sender)

    @dbus.service.method(AGENT, in_signature="os", out_signature="", sender_keyword="sender")
    def AuthorizeService(self, device, uuid, sender=None):
        if uuid.lower() != SERVICE:
            raise Rejected("Unexpected service")
        self.peer(device, sender)

    @dbus.service.method(AGENT, in_signature="", out_signature="")
    def Cancel(self):
        pass

    @dbus.service.method(PROFILE, in_signature="oha{sv}", out_signature="", sender_keyword="sender")
    def NewConnection(self, device, fd, properties, sender=None):
        address, props = self.peer(device, sender)
        if self.link or self.restarting or not props.get("Paired"):
            raise Rejected("Expected a bonded car and an idle display")
        print("Bluetooth display connection accepted", flush=True)
        self.stream.reset()
        if not self.owner:
            temp = self.owner_file.with_suffix(".tmp")
            temp.write_text(address + "\n")
            temp.replace(self.owner_file)
            self.owner = address
        if self.repair_window:
            os.sync()
        if self.repair_window or self.open_until:
            self.repair_window = False
            self.pairable(False)
        self.code = RepairCode()
        self.device = device
        self.link = socket.socket(fileno=fd.take())
        self.link.setblocking(False)
        if self.recovery:
            self.recovery.update()
        self.watch = GLib.io_add_watch(self.link.fileno(), GLib.PRIORITY_DEFAULT,
                                       GLib.IO_IN | GLib.IO_ERR | GLib.IO_HUP, self.read)

    @dbus.service.method(PROFILE, in_signature="o", out_signature="", sender_keyword="sender")
    def RequestDisconnection(self, device, sender=None):
        if sender == self.bluez and self.device == device:
            self.disconnect()

    def reply(self, status, **values):
        if self.link:
            message = (json.dumps(dict(update=status, **values)) + "\n").encode()
            try:
                if self.link.send(message) != len(message):
                    self.disconnect()
            except BlockingIOError:
                pass  # The sender times out and rechecks the saved version.
            except OSError:
                self.disconnect()

    def read(self, source, condition):
        try:
            data = self.link.recv(65536)
            if not data or condition & (GLib.IO_ERR | GLib.IO_HUP):
                self.disconnect()
                return False
            observe = self.transfer.frame if self.transfer else None
            self.stream.feed(data, observe)
            if self.stream.live:
                self.redraw()
        except BlockingIOError:
            return True
        except (OSError, ValueError, TypeError, KeyError, RecursionError, cairo.Error) as error:
            print("Closed invalid display stream:", error, flush=True)
            self.disconnect()
            return False
        return True

    def disconnect(self):
        if self.transfer:
            self.transfer.reset()
        if self.watch is not None:
            GLib.source_remove(self.watch)
            self.watch = None
        if self.link:
            # bluetoothd retains a duplicate of this fd. Shutdown reaches the
            # peer immediately even when only its heartbeat has stopped.
            try:
                self.link.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.link.close()
        self.link = self.device = None
        self.stream.reset()
        if self.owner and not self.recovery:
            self.enable_recovery()
        elif self.recovery:
            self.recovery.update()
        self.redraw()

    def tick(self):
        if self.transfer:
            self.transfer.tick()
        if self.recovery:
            self.recovery.update()
        if self.code.visible != self.shown_code:
            self.shown_code = self.code.visible
            self.redraw()
        if self.link and time.monotonic() >= self.stream.deadline:
            self.disconnect()
        elif self.open_until and time.monotonic() >= self.open_until:
            self.open_until = 0
            if not self.owner or self.repair_window:
                self.repair_window = False
                if self.recovery:
                    self.recovery.update()
                self.redraw()
        return True

    @dbus.service.method(PROFILE, in_signature="", out_signature="", sender_keyword="sender")
    def Release(self, sender=None):
        if sender == self.bluez:
            self.disconnect()
