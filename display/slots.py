"""Shared read-only view of the two dashboard slots. No dashboard imports."""
import os
import sys
from pathlib import Path
from typing import NamedTuple

import bundle

DATA = Path("/mnt/ex30")
DEVICE = bundle.APP / "update-device"


def mounted():
    # Never fall through to the RAM overlay if the data volume is missing.
    try:
        return DATA.is_mount() and DATA.stat().st_dev == DEVICE.stat().st_rdev
    except OSError:
        return False


def sync_directory():
    directory = os.open(DATA, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


class Slot(NamedTuple):
    path: Path
    build: int
    data: bytes
    status: str

    @property
    def marker(self):
        return self.path.with_suffix(".status")

    def result(self, status):
        return f"{status} {self.build}".encode()


def read_slot(path):
    build, data = bundle.read_dashboard(path)
    slot = Slot(path, build, data, "new")
    if not build:
        return slot
    # The status may belong to the file replaced just before a power cut.
    try:
        with slot.marker.open("rb") as source:
            marker = source.read(32)
    except FileNotFoundError:
        return slot
    for status in ("good", "failed"):
        if marker == slot.result(status):
            return slot._replace(status=status)
    return slot


def read():
    """Newest first. An empty slot counts, an unreadable slot does not."""
    result = []
    for name in ("a.ex30", "b.ex30"):
        path = DATA / name
        try:
            result.append(read_slot(path))
        except OSError as error:
            # Allow the other dashboard to boot, but don't overwrite an unknown slot.
            print("Unreadable dashboard slot:", error, file=sys.stderr)
    return sorted(result, key=lambda slot: slot.build, reverse=True)


def read_pair():
    choices = read()
    if len(choices) != 2:
        raise OSError("Cannot verify both dashboard slots")
    return choices
