"""Give the saved car one writable pairing boot on Raspberry Pi OS."""
import os
import subprocess
from pathlib import Path

from protect_storage import OWNER, RASPI_CONFIG, configured, stage_protection

BOOT = Path("/boot/firmware") if Path("/boot/firmware/config.txt").is_file() else Path("/boot")
MARKER = BOOT / "ex30-repair-pending"
REQUEST = Path("/run/ex30-display/request-repair")
READY = Path("/run/ex30-repair-ready")


def set_marker(present):
    readonly = configured("get_bootro_now")
    if readonly:
        subprocess.run(["mount", "-o", "remount,rw", BOOT], check=True)
    try:
        if present:
            MARKER.touch()
        else:
            MARKER.unlink(missing_ok=True)
        os.sync()
    finally:
        if readonly:
            subprocess.run(["mount", "-o", "remount,ro", BOOT], check=True)


def repair():
    requested = REQUEST.exists()
    if requested:
        if not OWNER.is_file():
            REQUEST.unlink()
            return
        set_marker(True)
    elif not MARKER.exists():
        return

    if requested or configured("get_overlay_now"):
        if configured("get_overlay_conf"):
            subprocess.run([*RASPI_CONFIG, "disable_overlayfs"], check=True)
            if configured("get_overlay_conf"):
                raise RuntimeError("Could not schedule a writable pairing boot")
        os.sync()
        # Leave the request in place until the reboot is queued, so failures retry.
        subprocess.run(["systemctl", "--no-block", "reboot"], check=True)
        REQUEST.unlink(missing_ok=True)
        return

    if subprocess.check_output(["findmnt", "-no", "FSTYPE", "/"], text=True).strip() == "overlay":
        raise RuntimeError("Re-pairing requires a writable Raspberry Pi OS root")
    # Restore protection first, even if the driver never completes the new pairing.
    stage_protection()
    READY.touch()
    set_marker(False)


if __name__ == "__main__":
    repair()
