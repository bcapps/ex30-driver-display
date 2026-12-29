"""Fixed-size signed dashboards on the Pi's firmware volume."""
import hashlib
import os
import sys
from pathlib import Path
from typing import NamedTuple

import bundle
from protect_storage import boot_partition

# Keep the launch receipt out of the pages containing the signed dashboard.
RECEIPT = 512
SIZE = bundle.LIMIT + RECEIPT


def paths(boot):
    # Separate FAT directories keep the two files' directory entries apart.
    return [boot / "ex30-display" / name / "slot.bin" for name in ("a", "b")]


def mounted():
    # The early HDMI launcher can run before systemd mounts the boot volume.
    boot = boot_partition()
    return boot.is_mount() and (boot / "config.txt").is_file()


def prepare(boot):
    """Allocate once at installation. Never truncate an existing slot."""
    for path in paths(boot):
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            with path.open("xb") as file:
                file.write(bytes(SIZE))
                file.flush()
                os.fsync(file.fileno())
        if not path.is_file() or path.stat().st_size != SIZE:
            raise OSError(f"Unexpected dashboard slot at {path}")


class Slot(NamedTuple):
    path: Path
    build: int
    data: bytes
    status: str

    def result(self, status):
        return f"{status} {self.build}".encode()

    def receipt(self, outcome):
        # A torn receipt or one left by an older package grants no approval.
        return hashlib.sha256(self.data + outcome).digest().ljust(RECEIPT, b"\0")

    def sync(self):
        with self.path.open("rb") as file:
            os.fsync(file.fileno())


def read_slot(path):
    with path.open("rb") as file:
        raw = file.read(SIZE + 1)
    if len(raw) != SIZE:
        raise OSError(f"Wrong dashboard slot size at {path}")
    try:
        _, size = bundle.header(raw)
        data = raw[:size]
        build = bundle.verify(data)
    except ValueError:
        # Empty or interrupted write. The other slot stays eligible.
        return Slot(path, 0, b"", "new")
    slot = Slot(path, build, data, "new")
    for status in ("good", "failed"):
        if raw[bundle.LIMIT:] == slot.receipt(slot.result(status)):
            return slot._replace(status=status)
    return slot


def read():
    """Newest first. An empty slot counts, an unreadable slot does not."""
    result = []
    for path in paths(boot_partition()):
        try:
            result.append(read_slot(path))
        except OSError as error:
            print("Unreadable dashboard slot:", error, file=sys.stderr)
    return sorted(result, key=lambda slot: slot.build, reverse=True)


def read_pair():
    choices = read()
    if len(choices) != 2:
        raise OSError("Cannot verify both dashboard slots")
    return choices


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
