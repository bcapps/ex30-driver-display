"""Millimeters in the scan frame. X points toward the driver, Y right, Z up."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = (802.2726261, -365.5, 818.03067891)
# Back tilt, rim distance toward the driver, rim height above the dash lip.
DEFAULT = "10-high"
POSITIONS = {
    "10-high": (10, 24.55, 14.50),
    "10": (10, 24.55, 13.50),
    "8": (8, 24.90, 13.75),
}
ACTIVE = DEFAULT
HALF_HEIGHT = 38.121
WIDTH = 214.4706
