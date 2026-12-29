"""Socket-activated SD writer. Never import or run the received dashboard as root."""
import os
import subprocess
import sys
from pathlib import Path

import bundle
import slots
from protect_storage import bond_saved, boot_lock, boot_partition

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
        raise RuntimeError("Missing firmware volume")
    if not bond_saved() or any(path.exists() for path in (
        BOOT / "ex30-repair-pending",
        RUNTIME / "request-repair", Path("/run/ex30-repair-ready"),
    )):
        raise RuntimeError("Display is not in normal paired operation")
    return slots.read_pair()


def remount(mode):
    # Cleanup must still try to protect the volume after a failed read.
    if mode == "rw" and (not slots.mounted() or BOOT != boot_partition()):
        raise RuntimeError("Firmware volume changed")
    subprocess.run(["mount", "-o", "remount," + mode, BOOT], check=True)
    mount_is(BOOT, "vfat", mode)


def protect():
    if WRITING.exists():
        remount("ro")
        WRITING.unlink()


def write_slot(slot, data, offset):
    # Never allocate, rename, truncate or unlink files on FAT during an update.
    WRITING.touch()
    try:
        remount("rw")
        with slot.path.open("r+b", buffering=0) as file:
            info = os.fstat(file.fileno())
            if info.st_dev != BOOT.stat().st_dev or info.st_size != slots.SIZE or offset + len(data) > slots.SIZE:
                raise OSError("Dashboard slot changed")
            file.seek(offset)
            if file.write(data) != len(data):
                raise OSError("Short dashboard write")
            os.fsync(file.fileno())
    finally:
        protect()
    with slot.path.open("rb") as file:
        file.seek(offset)
        if file.read(len(data)) != data:
            raise OSError("Dashboard verification failed")


def save(data):
    build = bundle.verify(data)
    newest, other = protected_slots()
    if build <= newest.build:
        raise ValueError("Dashboard build must increase")
    # Only a confirmed dashboard earns a slot change. Keep at most one trial.
    target = other if newest.status == "good" else newest
    write_slot(target, data.ljust(bundle.LIMIT, b"\0"), 0)


def record(outcome):
    newest = protected_slots()[0]
    # Retry a possibly interrupted sync without rewriting a matching result.
    if newest.build and newest.status != "new" and outcome == newest.result(newest.status):
        newest.sync()
        return
    allowed = {newest.result("failed")}
    if newest.status == "new":
        allowed.add(newest.result("good"))
    if not newest.build or newest.status == "failed" or outcome not in allowed:
        raise ValueError("Unexpected dashboard result")
    write_slot(newest, newest.receipt(outcome), bundle.LIMIT)


if __name__ == "__main__":
    if sys.argv[1:] == ["protect"]:
        with boot_lock():
            protect()
    else:
        request = sys.stdin.buffer.read(bundle.LIMIT + 1)
        with boot_lock():
            protect()
            if request.startswith((b"good ", b"failed ")):
                record(request)
            else:
                save(request)
        print("saved", flush=True)
