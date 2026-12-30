"""Measure a fit variant in the original EX30 scan. Distances in mm."""

import csv
import json
import sys
from pathlib import Path

from layout import DEFAULT, POSITIONS, ROOT
from two_feet import key, out

# Load the transforms after selecting the layout.
from verify import measure, meshes, read_scan

if __name__ == "__main__":
    scan = read_scan(Path(sys.argv[2]))
    values, rows, edges = measure(scan, meshes(out / f"EX30-{key}.step"))
    path = out / "source/visibility.json"
    masks = json.loads(path.read_text()) if path.exists() else {}
    masks[key] = edges
    path.write_text(
        json.dumps(
            {k: masks[k] for k in POSITIONS if k in masks}, separators=(",", ":")
        )
        + "\n"
    )
    (out / f"check-{key}.json").write_text(json.dumps(values, indent=2) + "\n")
    if key == DEFAULT:
        with (ROOT / "checks/hidden_pixels.csv").open("w") as fp:
            csv.writer(fp, lineterminator="\n").writerows(rows)
        with (ROOT / "checks/clearance_mm.csv").open("w") as fp:
            writer = csv.writer(fp, lineterminator="\n")
            writer.writerow(["piece", "scan", "separation_mm"])
            for name, gaps in values["gaps"].items():
                for layer, distance in gaps.items():
                    writer.writerow([name, layer, round(distance, 6)])
