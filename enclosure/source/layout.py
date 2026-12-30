"""Millimeters in the scan frame. X points toward the driver, Y right, Z up."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = (802.2726261, -365.5, 818.03067891)
# Back tilt, rim distance toward the driver, rim height above the dash lip.
DEFAULT = "3"
POSITIONS = {
    "3": (3, 25.10, 13.50),
    "0": (0, 25.20, 13.50),
    "6": (6, 24.90, 13.50),
    "10": (10, 24.55, 13.50),
}
ACTIVE = DEFAULT
HALF_HEIGHT = 38.121
WIDTH = 214.4706

MOUNTS = ("original", "extended", "contoured")


def model_key(angle, mount):
    return angle if mount == "original" else f"{angle}-{mount}"
