import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import protect_storage as storage


class StorageProtectionTests(unittest.TestCase):
    def test_boot_partition_follows_the_firmware_config(self):
        with patch.object(Path, "is_file", autospec=True) as exists:
            exists.return_value = True
            self.assertEqual(storage.boot_partition(), Path("/boot/firmware"))
            exists.assert_called_once_with(Path("/boot/firmware/config.txt"))
            exists.return_value = False
            self.assertEqual(storage.boot_partition(), Path("/boot"))

    def test_requires_the_saved_cars_classic_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            owner = root / "car"
            owner.write_text("00:11:22:33:44:55\n")
            adapter = root / "adapter"
            other = adapter / "AA:BB:CC:DD:EE:FF" / "info"
            other.parent.mkdir(parents=True)
            key = "12" * 16
            other.write_text(f"[LinkKey]\nKey={key}\n")
            peer = adapter / "00:11:22:33:44:55" / "info"
            peer.parent.mkdir()
            with patch.object(storage, "OWNER", owner), patch.object(storage, "BLUEZ", root):
                peer.write_text(f"[LongTermKey]\nKey={key}\n")
                with patch.object(storage, "configured") as query:
                    with self.assertRaises(SystemExit):
                        storage.protect()
                    query.assert_not_called()
                peer.write_text("[LinkKey]\nKey=truncated\n")
                self.assertFalse(storage.bond_saved())
                peer.write_text(f"[LinkKey]\nKey={key}\n")
                self.assertTrue(storage.bond_saved())

    def test_failed_boot_protection_leaves_the_overlay_off(self):
        with patch.object(storage, "bond_saved", return_value=True), \
             patch.object(storage, "configured", side_effect=[False, False]), \
             patch.object(storage.subprocess, "run") as run:
            with self.assertRaisesRegex(SystemExit, "enable_bootro"):
                storage.protect()
            run.assert_called_once_with([*storage.RASPI_CONFIG, "enable_bootro"], check=True)

    def test_retry_finishes_a_partially_configured_card(self):
        with patch.object(storage, "bond_saved", return_value=True), \
             patch.object(storage, "configured", side_effect=[True, False, True]), \
             patch.object(storage.subprocess, "run") as run, patch.object(storage.os, "sync"):
            storage.protect()
            run.assert_called_once_with([*storage.RASPI_CONFIG, "enable_overlayfs"], check=True)
