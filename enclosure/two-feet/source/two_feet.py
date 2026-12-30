"""Build a study STEP with the same housing and hardware as the main assembly."""

import sys
from pathlib import Path
from shutil import copyfile

import layout

key = sys.argv[1] if len(sys.argv) > 1 else layout.DEFAULT
out = Path(__file__).resolve().parents[1]
# Select the frame before importing the parts that use it.
layout.ACTIVE = key

if __name__ == "__main__":
    from build import build

    for model, path in build().items():
        copyfile(path, out / f"EX30-{model}.step")
