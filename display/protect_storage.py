"""Prepare a paired Raspberry Pi OS display for power loss on future boots."""
import fcntl
import os
import re
import subprocess
from configparser import ConfigParser, Error
from pathlib import Path

OWNER = Path("/var/lib/ex30-display/car")
BLUEZ = Path("/var/lib/bluetooth")
RASPI_CONFIG = ["/usr/bin/raspi-config", "nonint"]


def boot_partition():
    return Path("/boot/firmware") if Path("/boot/firmware/config.txt").is_file() else Path("/boot")


def boot_lock():
    # Pairing repair and the socket writer both change the firmware mount.
    lock = Path("/run/ex30-boot.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    return lock


def bond_saved():
    with OWNER.open(encoding="ascii") as owner:
        address = owner.readline(19).strip().upper()
    for info in BLUEZ.glob("*/*/info"):
        if info.parent.name.upper() == address:
            settings = ConfigParser(interpolation=None)
            try:
                settings.read(info, encoding="utf-8")
            except (Error, UnicodeError):
                continue
            if re.fullmatch(r"[0-9a-fA-F]{32}", settings.get("LinkKey", "Key", fallback="")):
                return True
    return False


def configured(query):
    # raspi-config prints 0 for enabled. Its process exit status only reports errors.
    return subprocess.check_output([*RASPI_CONFIG, query], text=True).strip() == "0"


def protect():
    if not bond_saved():
        raise SystemExit("Waiting for the saved car's Bluetooth Classic bond")
    stage_protection()


def stage_protection():
    # Make the bond and boot partition setting durable before enabling the RAM overlay.
    for query, action in (
        ("get_bootro_conf", "enable_bootro"),
        ("get_overlay_conf", "enable_overlayfs"),
    ):
        if not configured(query):
            subprocess.run([*RASPI_CONFIG, action], check=True)
            if not configured(query):
                raise SystemExit(f"raspi-config did not apply {action}")
        os.sync()
    print("SD card protection is configured for the next boot")


if __name__ == "__main__":
    protect()
