import base64
import hashlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import Future
from pathlib import Path
from unittest.mock import Mock, call, patch

import bundle
import dashboard_loader
import save_dashboard
import sign_dashboard
import slots
import updates
from stream import Stream

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    BestAvailableEncryption, Encoding, NoEncryption, PrivateFormat, PublicFormat,
)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.key = Ed25519PrivateKey.generate()
        public = self.home / "update.pub"
        public.write_bytes(self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
        self.package, self.second = slots.paths(self.home)
        slots.prepare(self.home)
        self.patch(slots, boot_partition=Mock(return_value=self.home), mounted=Mock(return_value=True))
        self.patch(bundle, KEY=public)
        self.patch(dashboard_loader, active=0, saved=0, available=False, start_failed=False,
                   has_presented=False, outcome=None)
        self.mount = Mock()
        self.patch(save_dashboard, WRITING=self.home / "writing", RUNTIME=self.home,
                   BOOT=self.home, remount=self.mount, mount_is=Mock(), bond_saved=Mock(return_value=True))
        self.patch(updates, SOCKET=public)
        self.reply = Mock()
        self.transfer = updates.Transfer(self.reply)
        self.data = bundle.pack(self.key, 7)
        self.digest = hashlib.sha256(self.data).hexdigest()

    def patch(self, target, **attributes):
        context = patch.multiple(target, **attributes)
        context.start()
        self.addCleanup(context.stop)

    def send(self, action, **fields):
        self.transfer.frame(dict(gear_selected="P", speed_display_aaos=0, update=action) | fields)

    def parts(self, data):
        for offset in range(0, len(data), 1536):
            block = data[offset:offset+1536]
            self.send("part", offset=offset, data=base64.b64encode(block).decode())

    def finish_work(self):
        updates.WORKER.submit(lambda: None).result(timeout=3)
        self.transfer.tick()

    def probe(self, expected, **fields):
        self.reply.reset_mock()
        self.send("slots")
        self.finish_work()
        self.reply.assert_called_once_with(expected, **fields)

    def checked(self):
        self.probe("info", active=0, saved=0)
        with patch.object(updates, "check", return_value=self.digest):
            self.parts(self.data)
            self.finish_work()
        self.reply.assert_called_with("ready", digest=self.digest)

    def test_publisher_signs_with_the_encrypted_key_matching_the_bundled_public_key(self):
        private = self.home / "publisher.key"
        private.write_bytes(self.key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, BestAvailableEncryption(b"test")))
        private.chmod(0o600)
        asset = self.home / "dashboard.ex30"
        self.patch(sign_dashboard, KEY=bundle.KEY, ASSET=asset, getpass=Mock(return_value="test"))
        with patch.object(sys, "argv", ["sign_dashboard.py", "7", "--key", str(private)]):
            sign_dashboard.main()
        self.assertEqual(bundle.verify(asset.read_bytes()), 7)
        self.assertEqual(asset.read_bytes(), self.data)
        sign_dashboard.getpass.return_value = "wrong"
        with self.assertRaises(ValueError):
            sign_dashboard.signing_key(sign_dashboard.read_file(private))
        sign_dashboard.getpass.return_value = "test"
        bundle.KEY.write_bytes(Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
        with self.assertRaisesRegex(ValueError, "does not match"):
            sign_dashboard.signing_key(sign_dashboard.read_file(private))
        if os.name == "posix":
            private.chmod(0o644)
            with self.assertRaisesRegex(ValueError, "chmod 600"):
                sign_dashboard.read_file(private)

    def test_independent_publisher_can_pin_check_and_sign_using_1password(self):
        key = Ed25519PrivateKey.generate()
        pem = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
        asset = self.home / "assets/dashboard.ex30"
        self.patch(sign_dashboard, KEY=bundle.KEY, ASSET=asset)
        options = ["--account", "example", "--vault", "Private"]
        command = ["op", "document", "get", "EX30 Dashboard Signing", *options]
        with patch.object(sign_dashboard.subprocess, "run") as op:
            op.return_value.stdout = pem
            with self.assertRaisesRegex(ValueError, "does not match"):
                sign_dashboard.signing_key(pem)
            for action in ("--set-publisher", "--check", "1"):
                with patch.object(sys, "argv", ["sign_dashboard.py", *options, action]):
                    sign_dashboard.main()
                op.assert_called_with(command, check=True, capture_output=True)
                if action != "1":
                    self.assertFalse(asset.exists())
        self.assertEqual(bundle.KEY.read_bytes(), key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
        self.assertEqual(bundle.verify(asset.read_bytes()), 1)
        with self.assertRaisesRegex(ValueError, "signature"):
            bundle.verify(self.data)

    def test_denied_vault_access_stops_signing_without_exposing_cli_output(self):
        self.patch(sign_dashboard, ASSET=self.home / "assets/dashboard.ex30")
        error = subprocess.CalledProcessError(1, ["op"], output=b"private output", stderr=b"private error")
        with patch.object(sys, "argv", ["sign_dashboard.py", "--check", "--document", "test-id"]), \
                patch.object(sign_dashboard.subprocess, "run", side_effect=error) as op, \
                patch("sys.stderr", new_callable=io.StringIO) as stderr, self.assertRaises(SystemExit):
            sign_dashboard.main()
        op.assert_called_once_with(["op", "document", "get", "test-id"], check=True, capture_output=True)
        self.assertIn("1Password CLI", stderr.getvalue())
        self.assertNotIn("private", stderr.getvalue())
        self.assertFalse(sign_dashboard.ASSET.exists())

    def test_only_a_second_parked_confirmation_can_save(self):
        self.checked()
        future = Future()
        with patch.object(updates.WORKER, "submit", return_value=future) as work:
            self.send("save", digest=self.digest)
            self.send("cancel", gear_selected="D", speed_display_aaos=19)
            self.transfer.reset()
            self.send("slots")
            self.send("save", digest=self.digest)
            work.assert_called_once_with(updates.save, self.data)
            self.assertEqual(dashboard_loader.saved, 0)
            future.set_result(7)
            self.transfer.tick()
            self.reply.assert_called_with("info", active=0, saved=7)

    def test_disconnect_late_confirmation_and_wrong_digest_are_inert(self):
        for event in ("disconnect", "timeout", "wrong", "cancel"):
            with self.subTest(event=event):
                self.checked()
                with patch.object(updates.WORKER, "submit") as work:
                    if event == "disconnect":
                        self.transfer.reset()
                    if event == "timeout":
                        self.transfer.deadline = 1
                    if event == "cancel":
                        self.send("cancel")
                    self.send("save", digest="unknown" if event == "wrong" else self.digest)
                    work.assert_not_called()
                    self.assertFalse(self.transfer.data)

    def test_canceled_verification_cannot_authorize_another_transfer(self):
        self.send("slots")
        checking = Future()
        checking.set_running_or_notify_cancel()
        with patch.object(updates.WORKER, "submit", return_value=checking):
            self.parts(self.data)
        self.send("cancel")
        self.parts(self.data[:1536])
        checking.set_result(self.digest)
        self.transfer.tick()
        self.reply.assert_called_with("next", offset=1536)
        self.assertIsNone(self.transfer.digest)

    def test_every_intermediate_frame_must_be_in_park_with_zero_speed(self):
        for state in ({"gear_selected": "D"}, {"gear_selected": "N"}, {"speed_display_aaos": -0.1}, {}):
            with self.subTest(state=state):
                self.checked()
                fields = {"speed_unit": "mph", "distance_unit": "mi"}
                commit = dict(fields, gear_selected="P", speed_display_aaos=0, update="save", digest=self.digest)
                wire = b"".join(json.dumps(item).encode() + b"\n" for item in (fields | state, commit))
                with patch.object(updates.WORKER, "submit") as work:
                    stream = Stream()
                    stream.feed(wire[:9], self.transfer.frame)
                    stream.feed(wire[9:], self.transfer.frame)
                    work.assert_not_called()
                    self.assertTrue(stream.live)
                    self.assertEqual(stream.fields["gear_selected"], "P")
                    self.assertNotIn("update", stream.fields)
                    self.assertNotIn("digest", stream.fields)

    def test_parts_are_ignored_without_an_enabled_receiver_on_this_link(self):
        self.parts(self.data)
        self.reply.assert_not_called()
        self.assertFalse(self.transfer.data)
        with patch.object(updates, "SOCKET", self.home / "missing"):
            self.send("slots")
            self.parts(self.data)
            self.reply.assert_not_called()
        self.send("slots")
        self.transfer.reset()
        self.parts(self.data)
        self.assertFalse(self.transfer.data)

    def test_reject_out_of_order_blocks_oversized_malformed_or_old_data(self):
        self.send("slots")
        block = base64.b64encode(self.data[:100]).decode()
        for offset, data in ((123, block), (False, block), (0, None), (0, "!?"), (0, "YQ=="),
                             (0, base64.b64encode(self.data[:1600]).decode())):
            self.send("part", offset=offset, data=data)
            self.reply.assert_called_with("rejected")
            self.assertFalse(self.transfer.data)
        self.send("part", offset=0, data=block)
        self.reply.assert_called_with("next", offset=100)
        self.send("part", offset=0, data=block)
        self.reply.assert_called_with("rejected")
        dashboard_loader.saved = 7
        self.send("part", offset=0, data=block)
        self.reply.assert_called_with("rejected")

    def test_invalid_signatures_cannot_run_or_open_storage(self):
        for data in (self.data[:-1], self.data + b"x", self.data[:30] + b"!" + self.data[31:],
                     self.data[:7] + b"\x08" + self.data[8:], bundle.pack(Ed25519PrivateKey.generate(), 8)):
            with patch.object(updates.subprocess, "run") as run:
                with self.assertRaises(ValueError):
                    updates.check(data)
                run.assert_not_called()
                with self.assertRaises(ValueError):
                    save_dashboard.save(data)
        self.mount.assert_not_called()

    def test_repeated_deliveries_keep_the_last_good_build_and_reject_replays(self):
        save_dashboard.save(self.data)
        save_dashboard.record(b"good 7")
        newer = bundle.pack(self.key, 8)
        save_dashboard.save(newer)
        latest = bundle.pack(self.key, 9)
        save_dashboard.save(latest)
        self.assertEqual([(s.build, s.status) for s in slots.read()], [(9, "new"), (7, "good")])
        for replay in (self.data, newer, latest):
            with self.assertRaises(ValueError):
                save_dashboard.save(replay)
        for result in (b"good 8", b"failed 7", b"good 9\n", b"unknown 9"):
            with self.assertRaises(ValueError):
                save_dashboard.record(result)
        self.assertEqual(self.mount.call_args_list, [call("rw"), call("ro")] * 4)
        save_dashboard.record(b"good 9")
        save_dashboard.save(bundle.pack(self.key, 10))
        self.assertEqual([(s.build, s.status) for s in slots.read()], [(10, "new"), (9, "good")])

    def test_setup_allocates_once_and_never_truncates_existing_files(self):
        self.assertEqual(self.package.read_bytes(), bytes(slots.SIZE))
        self.assertEqual(self.second.read_bytes(), bytes(slots.SIZE))
        self.assertNotEqual(self.package.parent, self.second.parent)
        inode = self.package.stat().st_ino
        save_dashboard.save(self.data)
        save_dashboard.record(b"good 7")
        slots.prepare(self.home)
        self.assertEqual(self.package.stat().st_ino, inode)
        self.assertEqual(slots.read()[0].status, "good")
        self.second.write_bytes(b"unexpected")
        with self.assertRaises(OSError):
            slots.prepare(self.home)
        self.assertEqual(self.second.read_bytes(), b"unexpected")

    def test_slot_size_change_during_remount_blocks_the_write(self):
        def remount(mode):
            if mode == "rw":
                self.package.write_bytes(b"unexpected")

        self.mount.side_effect = remount
        with self.assertRaisesRegex(OSError, "slot changed"):
            save_dashboard.save(self.data)
        self.assertEqual(self.package.read_bytes(), b"unexpected")
        self.assertEqual(self.mount.call_args_list, [call("rw"), call("ro")])

    def test_interrupted_overwrite_cannot_inherit_an_old_approval(self):
        save_dashboard.save(self.data)
        save_dashboard.record(b"good 7")
        save_dashboard.save(bundle.pack(self.key, 8))
        save_dashboard.record(b"good 8")
        backup = self.second.read_bytes()
        old = self.package.read_bytes()
        new = bundle.pack(self.key, 9)
        for cut in (0, 6, 512, 4096, len(new) - 32, len(new)):
            with self.subTest(cut=cut):
                self.package.write_bytes(new[:cut] + old[cut:])
                builds = [(s.build, s.status) for s in slots.read()]
                self.assertIn((8, "good"), builds)
                self.assertNotIn((9, "good"), builds)
                if cut == len(new):
                    self.assertIn((9, "new"), builds)
                elif cut >= 512:
                    self.assertIn((0, "new"), builds)
                self.assertEqual(self.second.read_bytes(), backup)

    def test_torn_confirmation_leaves_the_trial_and_its_backup(self):
        save_dashboard.save(self.data)
        save_dashboard.record(b"good 7")
        save_dashboard.save(bundle.pack(self.key, 8))
        with self.second.open("r+b") as file:
            file.seek(bundle.LIMIT)
            file.write(slots.read()[0].receipt(b"good 8")[:12])
        self.assertEqual([(s.build, s.status) for s in slots.read()], [(8, "new"), (7, "good")])
        save_dashboard.record(b"good 8")
        self.assertEqual(slots.read()[0].status, "good")

    def test_retry_and_reconnect_confirm_a_write_only_after_sync(self):
        self.checked()
        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), \
                patch.object(updates, "write", side_effect=save_dashboard.save) as write, \
                patch.object(os, "statvfs", return_value=Mock(f_flag=os.ST_RDONLY)), \
                patch.object(os, "fsync", side_effect=[OSError("sync"), OSError("sync"), None]):
            self.send("save", digest=self.digest)
            self.finish_work()
            self.reply.assert_called_with("rejected")
            self.assertEqual(slots.read()[0].build, 7)
            self.assertTrue(dashboard_loader.pending(7).exists())
            self.probe("rejected")
            self.assertEqual(dashboard_loader.saved, 0)
            self.transfer.reset()
            self.probe("info", active=0, saved=7)
            self.probe("info", active=0, saved=7)
            write.assert_called_once_with(self.data)

    def test_partial_overwrite_of_a_pending_build_can_retry_from_the_running_fallback(self):
        save_dashboard.save(self.data)
        save_dashboard.record(b"good 7")
        save_dashboard.save(bundle.pack(self.key, 8))
        dashboard_loader.active = 7
        dashboard_loader.saved = 8
        newer = bundle.pack(self.key, 9)
        self.transfer.unconfirmed_digest = hashlib.sha256(newer).hexdigest()
        with self.second.open("r+b") as file:
            file.write(newer[:512])
        with patch.object(os, "statvfs", return_value=Mock(f_flag=os.ST_RDONLY)):
            self.probe("info", active=7, saved=7)
        self.parts(newer[:1536])
        self.reply.assert_called_with("next", offset=1536)
        self.assertEqual(slots.read()[0].status, "good")

    def test_failed_write_allows_resending_only_after_verifying_the_protected_slots(self):
        self.checked()
        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), \
                patch.object(updates, "write", side_effect=OSError("writer unavailable")):
            self.send("save", digest=self.digest)
            self.transfer.reset()
            self.finish_work()
        with patch.object(os, "statvfs", return_value=Mock(f_flag=0)) as volume:
            self.probe("rejected")
            volume.return_value.f_flag = os.ST_RDONLY
            self.package.unlink()
            self.probe("rejected")
            slots.prepare(self.home)
            self.probe("info", active=0, saved=0)
            self.parts(self.data[:1536])
            self.reply.assert_called_with("next", offset=1536)

    def test_failed_health_receipt_retries_on_the_same_link_only_after_a_live_frame(self):
        save_dashboard.save(self.data)
        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), patch.object(dashboard_loader, "load"):
            dashboard_loader.activate()
            dashboard_loader.activate()  # The trial crashed. The built-in fallback must draw first.
        newer = bundle.pack(self.key, 8)
        with patch.object(updates, "write", side_effect=save_dashboard.record) as write, \
                patch.object(os, "fsync", side_effect=[OSError("sync"), OSError("sync"), None]), \
                patch.object(updates.subprocess, "run"):
            with self.assertRaisesRegex(ValueError, "startup"):
                updates.check(newer)
            write.assert_not_called()
            updates.presented()
            self.finish_work()
            self.mount.reset_mock()
            self.probe("start_failed", active=0, saved=7)
            self.parts(newer)
            self.finish_work()
            self.reply.assert_called_with("rejected")
            self.assertEqual(dashboard_loader.outcome, b"failed 7")
            self.probe("start_failed", active=0, saved=7)
            self.parts(newer)
            self.finish_work()
            self.reply.assert_called_with("ready", digest=hashlib.sha256(newer).hexdigest())
            self.assertEqual(write.call_args_list, [call(b"failed 7")] * 3)
        self.mount.assert_not_called()
        self.assertIsNone(dashboard_loader.outcome)

    def test_unreadable_slot_allows_fallback_but_prevents_writes(self):
        self.package.write_bytes(self.data.ljust(slots.SIZE, b"\0"))
        self.second.unlink()
        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), patch.object(dashboard_loader, "load"):
            dashboard_loader.activate()
            self.assertEqual(dashboard_loader.active, 7)
            self.assertFalse(dashboard_loader.available)
        with self.assertRaises(OSError):
            save_dashboard.save(bundle.pack(self.key, 8))
        self.mount.assert_not_called()

    def test_corrupt_packages_fall_back_in_order_even_with_good_markers(self):
        save_dashboard.save(self.data)
        save_dashboard.record(b"good 7")
        save_dashboard.save(bundle.pack(self.key, 8))
        save_dashboard.record(b"good 8")
        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), patch.object(dashboard_loader, "load") as load:
            slots.read()[0].path.write_bytes(b"corrupt".ljust(slots.SIZE, b"\0"))
            dashboard_loader.activate()
            self.assertEqual(dashboard_loader.active, 7)
            self.package.write_bytes(b"corrupt".ljust(slots.SIZE, b"\0"))
            dashboard_loader.activate()
            self.assertEqual(dashboard_loader.active, 0)
            load.assert_called_once_with(self.data)

    def test_repairing_a_corrupt_slot_leaves_the_writer_reply_channel_clean(self):
        self.package.write_bytes(b"incomplete".ljust(slots.SIZE, b"\0"))
        with patch("sys.stdout", new_callable=io.StringIO) as reply:
            save_dashboard.save(self.data)
        self.assertEqual(reply.getvalue(), "")
        self.assertEqual(slots.read_slot(self.package).data, self.data)

    def test_incomplete_writes_are_never_loaded(self):
        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), patch.object(dashboard_loader, "load") as load:
            for data in (self.data[:135], self.data[:-2], bytes(slots.SIZE + 1)):
                self.package.write_bytes(data.ljust(slots.SIZE, b"\0"))
                dashboard_loader.activate()
                self.assertEqual(dashboard_loader.saved, 0)
            load.assert_not_called()

    def test_early_start_waits_for_the_firmware_mount(self):
        self.package.write_bytes(self.data.ljust(slots.SIZE, b"\0"))
        slots.mounted.side_effect = [False, True]
        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), patch.object(dashboard_loader, "load") as load:
            with patch.object(dashboard_loader.time, "monotonic", side_effect=[0, 4]):
                dashboard_loader.activate()
        load.assert_called_once_with(self.data)
        self.assertEqual(dashboard_loader.active, 7)

    def test_missing_volume_never_writes_or_loads_from_overlay(self):
        slots.mounted.return_value = False
        self.package.write_bytes(self.data.ljust(slots.SIZE, b"\0"))
        with patch.object(dashboard_loader.time, "monotonic", side_effect=[0, 7]):
            dashboard_loader.activate()
        self.assertFalse(dashboard_loader.available)
        self.assertEqual(dashboard_loader.active, 0)
        with self.assertRaises(RuntimeError):
            save_dashboard.save(self.data)
        self.mount.assert_not_called()

    def test_socket_write_stays_pending_across_a_service_restart_until_next_boot(self):
        def write_one():
            client, _ = server.accept()
            with client, client.makefile("rb") as payload:
                save_dashboard.save(payload.read(bundle.LIMIT + 1))
                client.sendall(b"saved\n")

        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), patch.object(dashboard_loader, "load"):
            self.patch(updates, SOCKET=self.home / "push")
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
                server.settimeout(3)
                server.bind(str(updates.SOCKET))
                server.listen()
                task = updates.WORKER.submit(write_one)
                self.assertEqual(updates.save(bundle.pack(self.key, 8)), 8)
                task.result(timeout=3)
            dashboard_loader.activate()
            self.assertEqual((dashboard_loader.active, dashboard_loader.saved), (0, 8))
            self.assertFalse(dashboard_loader.start_failed)
            os.environ["RUNTIME_DIRECTORY"] = str(self.home / "new-boot")
            Path(os.environ["RUNTIME_DIRECTORY"]).mkdir()
            dashboard_loader.activate()
            self.assertEqual(dashboard_loader.active, 8)

    def test_unprotected_unpaired_or_repairing_pi_never_remounts(self):
        save_dashboard.mount_is.side_effect = subprocess.CalledProcessError(1, "findmnt")
        with self.assertRaises(subprocess.CalledProcessError):
            save_dashboard.save(self.data)
        save_dashboard.mount_is.side_effect = None
        save_dashboard.bond_saved.return_value = False
        with self.assertRaises(RuntimeError):
            save_dashboard.save(self.data)
        save_dashboard.mount_is.assert_has_calls([
            call("/", "overlay", "rw"), call("/media/root-ro", "ext4", "ro"),
            call(self.home, "vfat", "ro")
        ])
        save_dashboard.bond_saved.return_value = True
        (self.home / "request-repair").touch()
        with self.assertRaises(RuntimeError):
            save_dashboard.save(self.data)
        self.mount.assert_not_called()

    def test_storage_failure_restores_protection_and_never_confirms(self):
        with patch.object(save_dashboard.os, "fsync", side_effect=OSError("I/O")):
            with self.assertRaises(OSError):
                save_dashboard.save(self.data)
        self.assertEqual(self.mount.call_args_list, [call("rw"), call("ro")])
        self.assertFalse(save_dashboard.WRITING.exists())
        self.assertEqual(self.package.stat().st_size, slots.SIZE)
        self.checked()
        future = Future()
        future.set_exception(OSError("I/O"))
        with patch.object(updates.WORKER, "submit", return_value=future):
            self.send("save", digest=self.digest)
            self.transfer.tick()
        self.reply.assert_called_with("rejected")
        self.assertEqual(dashboard_loader.saved, 0)

    def test_cleanup_can_retry_a_failed_read_only_remount(self):
        self.mount.side_effect = [None, OSError("busy"), None]
        with self.assertRaises(OSError):
            save_dashboard.save(self.data)
        self.assertTrue(save_dashboard.WRITING.exists())
        save_dashboard.protect()
        self.assertEqual(self.mount.call_args_list, [call("rw"), call("ro"), call("ro")])
        self.assertFalse(save_dashboard.WRITING.exists())

    def test_failed_start_is_reported_without_a_crash_loop(self):
        save_dashboard.save(self.data)
        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), patch.object(dashboard_loader, "load") as load:
            dashboard_loader.activate()
            self.assertEqual(dashboard_loader.active, 7)
            self.assertFalse(dashboard_loader.start_failed)
            dashboard_loader.activate()
            load.assert_called_once_with(self.data)
            self.transfer.info()
            self.reply.assert_called_with("start_failed", active=0, saved=7)

    def test_installed_dashboard_without_a_live_callback_falls_back(self):
        save_dashboard.save(self.data)
        incompatible = Mock(frame_painter=lambda redraw, stop, *, stream: Mock())
        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), patch.object(dashboard_loader, "load"):
            with patch.dict(sys.modules, dashboard=incompatible), self.assertRaises(TypeError):
                with dashboard_loader.session(Mock(), Mock()):
                    self.fail("Incompatible dashboard started")
            dashboard_loader.activate()
            self.assertEqual(dashboard_loader.active, 0)
            self.show_live_frame()
            self.assertEqual(slots.read()[0].status, "failed")

    def show_live_frame(self):
        with patch.object(updates, "write", side_effect=save_dashboard.record) as write:
            updates.presented()
            updates.presented()
            self.finish_work()
            write.assert_called_once()

    def test_a_crashing_trial_is_quarantined_until_a_newer_build_arrives(self):
        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), patch.object(dashboard_loader, "load"):
            save_dashboard.save(self.data)
            dashboard_loader.activate()
            self.assertEqual(slots.read()[0].status, "new")
            self.show_live_frame()
            self.assertEqual(slots.read()[0].status, "good")
            dashboard_loader.stopped()

            newer = bundle.pack(self.key, 8)
            with patch.object(updates, "write", side_effect=save_dashboard.save):
                updates.save(newer)
            dashboard_loader.activate()
            self.assertEqual((dashboard_loader.active, dashboard_loader.saved), (7, 8))
            self.assertIsNone(dashboard_loader.outcome)

            for boot in ("trial", "recovery"):
                runtime = self.home / boot
                runtime.mkdir()
                os.environ["RUNTIME_DIRECTORY"] = str(runtime)
                dashboard_loader.activate()
                if boot == "trial":
                    self.assertEqual(dashboard_loader.active, 8)
                    # Process dies before rendering. systemd starts another in the same boot.
                    dashboard_loader.activate()
                    self.show_live_frame()
                self.assertEqual(dashboard_loader.active, 7)
                self.assertTrue(dashboard_loader.start_failed)
                self.assertIsNone(dashboard_loader.outcome)
                self.assertEqual(slots.read()[0].status, "failed")
            save_dashboard.save(bundle.pack(self.key, 9))
            self.assertEqual([(s.build, s.status) for s in slots.read()], [(9, "new"), (7, "good")])

    def test_a_crash_after_the_first_live_frame_also_protects_the_fallback(self):
        save_dashboard.save(self.data)
        save_dashboard.record(b"good 7")
        save_dashboard.save(bundle.pack(self.key, 8))
        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), patch.object(dashboard_loader, "load"):
            dashboard_loader.activate()
            self.show_live_frame()
            self.assertEqual(slots.read()[0].status, "good")
            dashboard_loader.activate()
            self.assertEqual(dashboard_loader.active, 7)
            self.show_live_frame()
            save_dashboard.save(bundle.pack(self.key, 9))
            self.assertEqual([(s.build, s.status) for s in slots.read()], [(9, "new"), (7, "good")])

    @unittest.skipIf(os.geteuid() == 0, "Never run received dashboard code as root")
    def test_signed_dashboard_loads_and_draws_in_an_isolated_process(self):
        for name in ("bundle", "dashboard_loader", "bluez", "recovery", "updates", "slots", "protect_storage"):
            shutil.copy(bundle.APP / f"{name}.py", self.home)
        (self.home / "fonts").symlink_to(bundle.APP / "fonts")

        def assert_rejected(data, reason):
            result = subprocess.run([sys.executable, "-EsB", self.home / "dashboard_loader.py"],
                                    input=data, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(reason, result.stderr)

        with patch.object(updates, "APP", self.home):
            self.assertEqual(updates.check(self.data), self.digest)
        with patch.object(bundle, "MODULES", ("stream", "dashboard")):
            assert_rejected(bundle.pack(self.key, 8), b"Unexpected dashboard files")

        for name in ("stream", "cluster"):
            shutil.copy(bundle.APP / f"{name}.py", self.home)
        with patch.object(bundle, "APP", self.home):
            painter = self.home / "dashboard.py"
            painter.write_text("def frame_painter(*args, **kwargs):\n    return lambda *args: None\n")
            assert_rejected(bundle.pack(self.key, 9), b"did not confirm a live frame")
            painter.write_text("def frame_painter(*args, on_live, **kwargs):\n    return lambda *args: on_live()\n")
            assert_rejected(bundle.pack(self.key, 10), b"confirmed before a live frame")


class RemountTests(unittest.TestCase):
    @patch.object(slots, "mounted", return_value=True)
    @patch.object(save_dashboard.subprocess, "run")
    def test_only_the_firmware_mount_changes_mode(self, run, mounted):
        for mode in ("rw", "ro"):
            save_dashboard.remount(mode)
            self.assertEqual(run.call_args_list[-2].args[0],
                             ["mount", "-o", "remount," + mode, save_dashboard.BOOT])
            self.assertEqual(run.call_args.args[0], ["findmnt", "-rn", "-M", save_dashboard.BOOT, "-t", "vfat", "-O", mode])
        mounted.return_value = False
        with self.assertRaises(RuntimeError):
            save_dashboard.remount("rw")
        self.assertEqual(run.call_count, 4)
        save_dashboard.remount("ro")
        self.assertEqual(run.call_args_list[-2].args[0], ["mount", "-o", "remount,ro", save_dashboard.BOOT])
