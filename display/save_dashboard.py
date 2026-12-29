"""Socket-activated SD writer. Never import or run the received dashboard as root."""
import os
import subprocess
import sys
from pathlib import Path

import bundle
from protect_storage import bond_saved, boot_partition

BOOT = boot_partition()
WRITING = Path("/run/ex30-writing-dashboard")
RUNTIME = Path("/run/ex30-display")


def mount_is(path, fs, option):
    subprocess.run(["findmnt", "-rn", "-M", path, "-t", fs, "-O", option],
                   check=True, stdout=subprocess.DEVNULL)


def require_protected():
    mount_is("/", "overlay", "rw")
    mount_is("/media/root-ro", "ext4", "ro")
    mount_is(BOOT, "vfat", "ro")
    if not bond_saved() or any(path.exists() for path in (
        BOOT / "ex30-repair-pending",
        RUNTIME / "request-repair", Path("/run/ex30-repair-ready"),
    )):
        raise RuntimeError("Display is not in normal paired operation")


def remount(mode):
    subprocess.run(["mount", "-o", "remount," + mode, BOOT], check=True)
    mount_is(BOOT, "vfat", mode)


def protect():
    if WRITING.exists():
        remount("ro")
        WRITING.unlink()


def save(data):
    build = bundle.verify(data)
    require_protected()
    target = BOOT / bundle.UPDATE
    if build <= bundle.read_dashboard(target)[0]:
        raise ValueError("Dashboard build must increase")
    temp = target.with_suffix(".tmp")
    WRITING.touch()
    try:
        remount("rw")
        try:
            with temp.open("wb") as stream:
                if stream.write(data) != len(data):
                    raise OSError("Short write")
                stream.flush()
                os.fsync(stream.fileno())
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
    finally:
        protect()
    if bundle.read_dashboard(target) != (build, data):
        raise OSError("Dashboard verification failed")


if __name__ == "__main__":
    if sys.argv[1:] == ["protect"]:
        protect()
    else:
        save(sys.stdin.buffer.read(bundle.LIMIT + 1))
        print("saved", flush=True)
