"""A bounded transfer on the existing bonded stream. Only the GLib thread touches the link."""
import base64
import hashlib
import os
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import dashboard_loader
import slots
from bundle import APP, LIMIT, header, verify

SOCKET = Path("/run/ex30-update.sock")
WORKER = ThreadPoolExecutor(max_workers=1)


def check(data):
    verify(data)
    # Until a launch result is durable, the writer could pick the running fallback.
    record()
    if dashboard_loader.outcome is not None:
        raise ValueError("Dashboard startup has not been recorded")
    subprocess.run([sys.executable, "-EsB", APP / "dashboard_loader.py"],
                   input=data, check=True, timeout=8)
    return hashlib.sha256(data).hexdigest()


def write(data):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as writer:
        writer.settimeout(30)
        writer.connect(str(SOCKET))
        writer.sendall(data)
        writer.shutdown(socket.SHUT_WR)
        with writer.makefile("rb") as reply:
            if reply.readline(16) != b"saved\n":
                raise OSError("SD writer did not confirm the update")


def save(data):
    build, _ = header(data)
    # A service restart mid-drive must never start a just-delivered dashboard.
    dashboard_loader.pending(build).touch()
    write(data)
    return build


def recheck(digest):
    # An interrupted acknowledgement may follow a complete write.
    if not slots.mounted() or not (os.statvfs(slots.boot_partition()).f_flag & os.ST_RDONLY):
        raise OSError("Dashboard storage is not protected")
    newest = slots.read_pair()[0]
    newest.sync()
    # Replacing an untried build can leave only the running fallback intact.
    if (newest.build not in (dashboard_loader.saved, dashboard_loader.active)
            and hashlib.sha256(newest.data).hexdigest() != digest):
        raise OSError("Unexpected dashboard after save")
    return newest.build


def presented():
    # Confirm a trial only after a live frame, never on import or a waiting screen.
    dashboard_loader.has_presented = True
    if dashboard_loader.outcome is not None:
        WORKER.submit(record)


def record():
    # Serialized with check and save. A new check can retry even without a reconnect.
    if dashboard_loader.outcome is None or not dashboard_loader.has_presented:
        return
    try:
        write(dashboard_loader.outcome)
        dashboard_loader.outcome = None
    except OSError as error:
        print("Could not record dashboard result:", error, flush=True)


class Transfer:
    def __init__(self, reply):
        self.reply = reply
        self.saving = None
        self.unconfirmed_digest = None
        self.checking = None
        self.reset()

    def reset(self):
        # A save authorized in Park and its unconfirmed digest survive disconnects.
        self.attached = False
        self.cancel()

    def cancel(self):
        self.data = bytearray()
        if self.checking:
            self.checking.cancel()
            self.checking = None
        self.digest = None
        self.deadline = 0

    def reject(self):
        self.cancel()
        if self.attached:
            self.reply("rejected")

    def frame(self, fields):
        action = fields.get("update")
        if action == "slots":
            self.reset()
            self.attached = SOCKET.exists()
            if not self.attached or self.saving:
                return
            if self.unconfirmed_digest:
                self.saving = WORKER.submit(recheck, self.unconfirmed_digest)
            else:
                self.info()
            return
        if not self.attached or self.unconfirmed_digest or (action is None and not self.data):
            return
        if action == "cancel":
            self.cancel()
            return
        speed = fields.get("speed_display_aaos")
        if fields.get("gear_selected") != "P" or type(speed) not in (int, float) or speed != 0:
            self.reject()
            return
        if self.data and time.monotonic() >= self.deadline:
            self.reject()
            return
        if action is None:
            return
        if action == "save" and self.digest and fields.get("digest") == self.digest:
            self.unconfirmed_digest = self.digest
            self.saving = WORKER.submit(save, bytes(self.data))
            self.data.clear()
            return
        try:
            if (action != "part" or self.checking or self.digest or
                    type(fields.get("offset")) is not int or fields["offset"] != len(self.data)):
                raise ValueError("Unexpected update frame")
            block = base64.b64decode(fields["data"], validate=True)
            if not 0 < len(block) <= 1536 or len(self.data) + len(block) > LIMIT:
                raise ValueError("Invalid block")
            self.data.extend(block)
            build, size = header(self.data)
            if build <= dashboard_loader.saved or len(self.data) > size:
                raise ValueError("Invalid build or length")
            self.deadline = time.monotonic() + 12
            if len(self.data) == size:
                self.checking = WORKER.submit(check, bytes(self.data))
            else:
                self.reply("next", offset=len(self.data))
        except (TypeError, KeyError, ValueError):
            self.reject()

    def info(self):
        self.reply("start_failed" if dashboard_loader.start_failed else "info",
                   active=dashboard_loader.active, saved=dashboard_loader.saved)

    def tick(self):
        try:
            if self.saving and self.saving.done():
                result, self.saving = self.saving, None
                saved = result.result()
                self.unconfirmed_digest = None
                if saved != dashboard_loader.saved:
                    dashboard_loader.saved = saved
                    dashboard_loader.start_failed = False
                if self.attached:
                    self.info()
                self.cancel()
            elif self.data and time.monotonic() >= self.deadline:
                self.reject()
            elif self.checking and self.checking.done():
                result, self.checking = self.checking, None
                self.digest = result.result()
                self.deadline = time.monotonic() + 5
                self.reply("ready", digest=self.digest)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print("Dashboard update declined:", error, flush=True)
            self.reject()
