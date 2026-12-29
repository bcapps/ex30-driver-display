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
import protect_storage
import save_dashboard
import sign_dashboard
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
        self.package = self.home / bundle.UPDATE
        self.package.parent.mkdir()
        self.patch(bundle, KEY=public)
        self.patch(protect_storage, boot_partition=Mock(return_value=self.home))
        self.patch(dashboard_loader, active=0, saved=0, available=False, start_failed=False)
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

    def checked(self):
        self.send("check")
        self.reply.assert_called_with("info", active=0, saved=0)
        with patch.object(updates, "check", return_value=self.digest):
            self.parts(self.data)
            self.transfer.checking.result(timeout=2)
            self.transfer.tick()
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
            self.transfer.reset()
            self.send("check")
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
            self.send("check")
            self.parts(self.data)
            self.reply.assert_not_called()
        self.send("check")
        self.transfer.reset()
        self.parts(self.data)
        self.assertFalse(self.transfer.data)

    def test_reject_out_of_order_blocks_oversized_malformed_or_old_data(self):
        self.send("check")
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

    def test_save_replaces_one_file_and_rejects_replays(self):
        save_dashboard.save(self.data)
        newer = bundle.pack(self.key, 8)
        save_dashboard.save(newer)
        self.assertEqual(bundle.read_dashboard(self.package), (8, newer))
        self.assertEqual(list(self.package.parent.iterdir()), [self.package])
        for replay in (self.data, newer):
            with self.assertRaises(ValueError):
                save_dashboard.save(replay)
        self.assertEqual(self.mount.call_args_list, [call("rw"), call("ro")] * 2)

    def test_incomplete_writes_are_never_loaded(self):
        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), patch.object(dashboard_loader, "load") as load:
            self.package.with_suffix(".tmp").write_bytes(self.data)
            dashboard_loader.activate()
            self.assertTrue(dashboard_loader.available)
            for data in (self.data[:135], self.data[:-1], self.data + b"x", bytes(bundle.LIMIT + 1)):
                self.package.write_bytes(data)
                dashboard_loader.activate()
                self.assertEqual(dashboard_loader.saved, 0)
            load.assert_not_called()

    def test_early_start_rechecks_the_boot_path_after_mount(self):
        self.package.write_bytes(self.data)
        protect_storage.boot_partition.side_effect = [self.home / "not-mounted", self.home]
        with patch.dict(os.environ, RUNTIME_DIRECTORY=str(self.home)), patch.object(dashboard_loader, "load") as load:
            dashboard_loader.activate()
        load.assert_called_once_with(self.data)
        self.assertEqual(dashboard_loader.active, 7)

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
            call("/", "overlay", "rw"), call("/media/root-ro", "ext4", "ro"), call(self.home, "vfat", "ro")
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
        self.assertFalse(self.package.exists())
        self.assertFalse(self.package.with_suffix(".tmp").exists())
        self.checked()
        future = Future()
        future.set_exception(OSError("I/O"))
        with patch.object(updates.WORKER, "submit", return_value=future):
            self.send("save", digest=self.digest)
            self.transfer.tick()
        self.reply.assert_called_with("rejected")
        self.assertEqual(dashboard_loader.saved, 0)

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

    @unittest.skipIf(os.geteuid() == 0, "Never run received dashboard code as root")
    def test_signed_dashboard_loads_and_draws_in_an_isolated_process(self):
        for name in ("bundle", "dashboard_loader", "bluez", "recovery", "updates"):
            shutil.copy(bundle.APP / f"{name}.py", self.home)
        (self.home / "fonts").symlink_to(bundle.APP / "fonts")
        with patch.object(updates, "APP", self.home):
            self.assertEqual(updates.check(self.data), self.digest)
            with patch.object(bundle, "MODULES", ("stream", "dashboard")):
                invalid = bundle.pack(self.key, 8)
            result = subprocess.run([sys.executable, "-EsB", self.home / "dashboard_loader.py"],
                                    input=invalid, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"Unexpected dashboard files", result.stderr)
