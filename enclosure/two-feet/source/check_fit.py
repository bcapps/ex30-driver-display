"""Measure a fit variant in the original EX30 scan. Distances in mm."""

import json
import sys
from pathlib import Path

from two_feet import key, out

# Load the transforms after selecting the layout.
from verify import measure, meshes, read_scan

if __name__ == "__main__":
    scan = read_scan(Path(sys.argv[2]))
    values, _ = measure(scan, meshes(out / f"EX30-{key}.step"))
    (out / f"check-{key}.json").write_text(json.dumps(values, indent=2) + "\n")
