"""Socket-activated SD writer. Never import or run the received dashboard as root."""
import os
import subprocess
import sys
from pathlib import Path

import bundle
import slots
from protect_storage import bond_saved, boot_partition

BOOT = boot_partition()
WRITING = Path("/run/ex30-writing-dashboard")
RUNTIME = Path("/run/ex30-display")


def mount_is(path, fs, option):
    subprocess.run(["findmnt", "-rn", "-M", path, "-t", fs, "-O", option],
                   check=True, stdout=subprocess.DEVNULL)


def protected_slots():
    mount_is("/", "overlay", "rw")
    mount_is("/media/root-ro", "ext4", "ro")
    mount_is(BOOT, "vfat", "ro")
    if not slots.mounted():
        raise RuntimeError("Missing dashboard data volume")
    mount_is(slots.DATA, "ext4", "ro")
    if not bond_saved() or any(path.exists() for path in (
        BOOT / "ex30-repair-pending",
        RUNTIME / "request-repair", Path("/run/ex30-repair-ready"),
    )):
        raise RuntimeError("Display is not in normal paired operation")
    choices = slots.read()
    if len(choices) != 2:
        raise OSError("Cannot safely select a dashboard slot")
    return choices


def remount(mode):
    if not slots.mounted():
        raise RuntimeError("Dashboard data volume changed")
    subprocess.run(["mount", "-o", "remount,nodev,nosuid,noexec,noatime," + mode, slots.DATA], check=True)
    mount_is(slots.DATA, "ext4", mode)


def protect():
    if WRITING.exists():
        remount("ro")
        WRITING.unlink()


def replace(target, data):
    temp = target.with_suffix(".tmp")
    WRITING.touch()
    try:
        remount("rw")
        try:
            temp.unlink(missing_ok=True)
            with temp.open("xb") as stream:
                if stream.write(data) != len(data):
                    raise OSError("Short write")
                # The display user must be able to verify files created under UMask=0077.
                os.fchmod(stream.fileno(), 0o644)
                stream.flush()
                os.fsync(stream.fileno())
            temp.replace(target)
            directory = os.open(slots.DATA, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            temp.unlink(missing_ok=True)
    finally:
        protect()
    if target.read_bytes() != data:
        raise OSError("Dashboard verification failed")


def save(data):
    build = bundle.verify(data)
    newest, other = protected_slots()
    if build <= newest.build:
        raise ValueError("Dashboard build must increase")
    # Only a confirmed dashboard earns a slot change. Keep at most one trial.
    target = other if newest.status == "good" else newest
    replace(target.path, data)


def record(outcome):
    newest = protected_slots()[0]
    # The socket receipt may have been lost after a successful write.
    if newest.build and newest.status != "new" and outcome == newest.result(newest.status):
        return
    allowed = {newest.result("failed")}
    if newest.status == "new":
        allowed.add(newest.result("good"))
    if not newest.build or newest.status == "failed" or outcome not in allowed:
        raise ValueError("Unexpected dashboard result")
    replace(newest.marker, outcome)


if __name__ == "__main__":
    if sys.argv[1:] == ["protect"]:
        protect()
    else:
        request = sys.stdin.buffer.read(bundle.LIMIT + 1)
        if request.startswith((b"good ", b"failed ")):
            record(request)
        else:
            save(request)
        print("saved", flush=True)
