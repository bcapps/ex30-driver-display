import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import repair_storage as storage

try:
    from bluez import Receiver, Rejected
    from recovery import RepairCode
except ModuleNotFoundError as error:
    if error.name != "dbus":
        raise
    RepairCode = None


@unittest.skipIf(RepairCode is None, "BlueZ tests run on Linux with python3-dbus")
class RepairCodeTests(unittest.TestCase):
    def test_live_display_and_other_car_cannot_take_the_pairing_window(self):
        car = "00:11:22:33:44:55"
        receiver = SimpleNamespace(owner=car, link=object(), restarting=False, repair_window=False)
        self.assertFalse(Receiver.can_repair(receiver))
        receiver.link = None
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

    def test_only_the_requesting_peer_can_use_the_on_screen_code_once(self):
        challenge = RepairCode()
        self.assertTrue(challenge.show("car"))
        digits = challenge.visible
        self.assertEqual(len(digits), 6)
        self.assertFalse(challenge.show("other"))
        self.assertFalse(challenge.accept("other", digits.encode()))
        self.assertTrue(challenge.show("car"))
        self.assertEqual(challenge.visible, digits)
        self.assertTrue(challenge.accept("car", digits.encode()))
        self.assertFalse(challenge.accept("car", digits.encode()))
        self.assertFalse(challenge.visible)

    def test_expiry_and_attempt_budget_survive_repeated_reads(self):
        challenge = RepairCode()
        with patch("recovery.time.monotonic", return_value=10):
            self.assertTrue(challenge.show("car"))
            for _ in range(3):
                self.assertFalse(challenge.accept("car", b"invalid"))
            self.assertFalse(challenge.visible)
            self.assertFalse(challenge.show("car"))
            self.assertFalse(challenge.show("other"))
        with patch("recovery.time.monotonic", return_value=131):
            self.assertTrue(challenge.show("other"))
            digits = challenge.visible
        with patch("recovery.time.monotonic", return_value=252):
            self.assertFalse(challenge.accept("other", digits.encode()))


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
