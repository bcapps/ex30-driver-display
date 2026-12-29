import hmac
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import repair_storage as storage

try:
    from bluez import Receiver, Rejected
    from recovery import RecoveryService, RepairCode
except ModuleNotFoundError as error:
    if error.name != "dbus":
        raise
    RepairCode = None


@unittest.skipIf(RepairCode is None, "BlueZ tests run on Linux with python3-dbus")
class RepairCodeTests(unittest.TestCase):
    def test_first_pairing_enables_version_checks_only_on_the_next_start(self):
        import bluez

        with tempfile.TemporaryDirectory() as state, patch.dict("os.environ", STATE_DIRECTORY=state), \
                patch.object(bluez.dashboard_loader, "available", True), patch.object(bluez, "GLib"), \
                patch.object(bluez.dbus.service.Object, "__init__"), patch.object(bluez.dbus, "Interface") as iface, \
                patch.object(Receiver, "enable_recovery"), patch.object(Receiver, "pairable"), \
                patch.object(bluez.socket, "socket"):
            address = "00:11:22:33:44:55"
            iface.return_value.GetManagedObjects.return_value = {
                "/adapter": {bluez.ADAPTER: {"Powered": True, "Address": "AA:BB:CC:DD:EE:FF"}}
            }
            iface.return_value.GetAll.return_value = {"Address": address, "Paired": True}
            bus = Mock()
            receiver = Receiver(bus, Mock(), Mock(), Mock())
            receiver.NewConnection("/car", Mock(), {}, sender=receiver.bluez)
            self.assertEqual(receiver.owner, address)
            self.assertIsNone(receiver.transfer)
            restarted = Receiver(bus, Mock(), Mock(), Mock())
            self.assertIsInstance(restarted.transfer, bluez.Transfer)

    def test_repair_without_the_storage_service_opens_pairing_directly(self):
        receiver = Mock()
        with patch("bluez.GLib.timeout_add", side_effect=lambda delay, prepare: prepare()), \
             patch.object(Path, "exists", return_value=False):
            Receiver.request_repair(receiver)
        receiver.open_repair.assert_called_once_with()
        self.assertFalse(receiver.restarting)

    def test_repair_with_the_storage_service_requests_a_writable_boot(self):
        receiver = Mock()
        with tempfile.TemporaryDirectory() as runtime, patch.dict("os.environ", RUNTIME_DIRECTORY=runtime), \
             patch("bluez.GLib.timeout_add", side_effect=lambda delay, prepare: prepare()), \
             patch.object(Path, "exists", return_value=True):
            Receiver.request_repair(receiver)
            self.assertTrue((Path(runtime) / "request-repair").is_file())
        receiver.open_repair.assert_not_called()
        self.assertTrue(receiver.restarting)

    def test_publish_before_scanning_and_pause_scan_for_each_code_reply(self):
        receiver = Mock(address="00:11:22:33:44:55", restarting=False)
        receiver.can_repair.return_value = True
        receiver.code.reply = b""
        radio = Mock()
        with patch("dbus.service.Object.__init__", return_value=None), \
             patch("recovery.dbus.Interface", side_effect=[radio.adapter, radio.manager]):
            recovery = RecoveryService(Mock(), Mock(), receiver)
        events = []
        radio.adapter.StartDiscovery.side_effect = lambda: events.append("scan")
        radio.adapter.StopDiscovery.side_effect = lambda: events.append("stop scan")

        def register(path, options, reply_handler, error_handler):
            events.append(recovery.payload)
            reply_handler()

        def unregister(path, reply_handler, error_handler):
            events.append("unpublish")
            reply_handler()

        radio.manager.RegisterAdvertisement.side_effect = register
        radio.manager.UnregisterAdvertisement.side_effect = unregister
        recovery.update()
        receiver.code.reply = b"abc\x00"
        recovery.update()
        receiver.can_repair.return_value = False
        recovery.update()
        self.assertEqual(events, [recovery.address, "scan", "stop scan", "unpublish",
                                  recovery.address + b"abc\x00", "scan", "stop scan", "unpublish"])

    def test_retry_wait_does_not_delay_classic_connection_cleanup(self):
        receiver = Mock(address="00:11:22:33:44:55", restarting=False)
        receiver.can_repair.return_value = True
        receiver.code.reply = b""
        radio = Mock()
        with patch("dbus.service.Object.__init__", return_value=None), \
             patch("recovery.dbus.Interface", side_effect=[radio.adapter, radio.manager]):
            recovery = RecoveryService(Mock(), Mock(), receiver)
        recovery.update()
        failed = radio.manager.RegisterAdvertisement.call_args.kwargs["error_handler"]
        with patch("recovery.time.monotonic", return_value=10):
            failed("controller busy")
            recovery.update()
            self.assertEqual(radio.manager.RegisterAdvertisement.call_count, 1)
        with patch("recovery.time.monotonic", return_value=15):
            recovery.update()
            failed("controller busy")
            self.assertEqual(recovery.retry_after, 25)
            receiver.can_repair.return_value = False
            recovery.update()
            self.assertEqual(recovery.retry_after, 0)
            radio.adapter.StartDiscovery.assert_not_called()

    def test_live_display_and_other_car_cannot_take_the_pairing_window(self):
        car = "00:11:22:33:44:55"
        receiver = SimpleNamespace(owner=car, link=object(), restarting=False, repair_window=False, transfer=None)
        self.assertFalse(Receiver.can_repair(receiver))
        receiver.link = None
        receiver.transfer = SimpleNamespace(saving=True)
        self.assertFalse(Receiver.can_repair(receiver))
        receiver.transfer.saving = None
        self.assertTrue(Receiver.can_repair(receiver))
        receiver.repair_window = True
        self.assertFalse(Receiver.can_repair(receiver))
        receiver.bluez = ":1.7"
        receiver.bus = SimpleNamespace(get_object=lambda *args: object())
        receiver.open_until = float("inf")
        with patch("bluez.dbus.Interface") as interface:
            interface.return_value.GetAll.return_value = {"Address": "AA:BB:CC:DD:EE:FF"}
            with self.assertRaises(Rejected):
                Receiver.peer(receiver, "/device", receiver.bluez)
            interface.return_value.GetAll.return_value = {"Address": car}
            self.assertEqual(Receiver.peer(receiver, "/device", receiver.bluez)[0], car)

    def test_one_screen_code_per_session_and_explicit_acceptance(self):
        address = bytes.fromhex("001122334455")
        session = b"abc"
        challenge = RepairCode()
        challenge.receive(address, address + session)
        code = challenge.visible
        self.assertRegex(code, r"^[0-9]{6}$")
        self.assertEqual(challenge.reply, session + bytes([0]))
        challenge.receive(address, address + b"xyz")
        self.assertEqual(challenge.visible, code)
        header = session + bytes([1])
        proof = hmac.digest(code.encode("ascii"), address + header, "sha256")[:6]
        self.assertFalse(challenge.receive(address, b"xyz" + header[3:] + proof))
        self.assertTrue(challenge.receive(address, header + proof))
        self.assertEqual(challenge.reply, session + bytes([4]))
        self.assertFalse(challenge.receive(address, header + proof))
        self.assertFalse(challenge.visible)

    def test_repeated_broadcasts_consume_only_one_attempt_and_lock_expires(self):
        address = bytes.fromhex("001122334455")
        session = b"abc"
        challenge = RepairCode()
        with patch("recovery.time.monotonic", return_value=10):
            challenge.receive(address, bytes(6) + session)
            self.assertFalse(challenge.visible)
            challenge.receive(address, address + session)
            for attempt in range(1, 4):
                wrong = session + bytes([attempt]) + bytes(6)
                for _ in range(5):
                    self.assertFalse(challenge.receive(address, wrong))
                self.assertEqual(challenge.reply, session + bytes([attempt]))
            self.assertFalse(challenge.visible)
            challenge.receive(address, address + b"xyz")
            self.assertEqual(challenge.reply, session + bytes([3]))
        with patch("recovery.time.monotonic", return_value=131):
            self.assertFalse(challenge.reply)
            challenge.receive(address, address + b"xyz")
            self.assertTrue(challenge.visible)
            self.assertEqual(challenge.reply, b"xyz" + bytes([0]))


class RepairBootTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        for name in ("REQUEST", "OWNER", "MARKER", "READY"):
            p = patch.object(storage, name, Path(directory.name) / name)
            p.start()
            self.addCleanup(p.stop)

    def test_writable_boot_restores_protection_before_opening_pairing(self):
        storage.MARKER.touch()
        with patch.object(storage, "configured", return_value=False), \
             patch.object(storage.subprocess, "check_output", return_value="ext4"), \
             patch.object(storage, "stage_protection", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                storage.repair()
        self.assertTrue(storage.MARKER.is_file())
        self.assertFalse(storage.READY.exists())
        with patch.object(storage, "configured", return_value=False), \
             patch.object(storage.subprocess, "check_output", return_value="ext4"), \
             patch.object(storage, "stage_protection"), patch.object(storage.os, "sync"):
            storage.repair()
        self.assertTrue(storage.READY.is_file())
        self.assertFalse(storage.MARKER.exists())

    def test_interruption_before_writable_boot_retries_without_erasing_the_bond(self):
        storage.OWNER.write_text("00:11:22:33:44:55")
        storage.REQUEST.touch()
        with patch.object(storage, "configured", side_effect=[False, True, True]), \
             patch.object(storage.subprocess, "run") as run, patch.object(storage.os, "sync"):
            with self.assertRaises(RuntimeError):
                storage.repair()
            run.assert_called_once_with([*storage.RASPI_CONFIG, "disable_overlayfs"], check=True)
        self.assertTrue(storage.MARKER.is_file())
        storage.REQUEST.unlink()  # the volatile request is lost on power failure
        with patch.object(storage, "configured", side_effect=[True, True, False]), \
             patch.object(storage.subprocess, "run") as run, patch.object(storage.os, "sync"):
            storage.repair()
            self.assertEqual(run.call_args.args[0], ["systemctl", "--no-block", "reboot"])
        self.assertTrue(storage.OWNER.is_file())
        self.assertFalse(storage.READY.exists())
