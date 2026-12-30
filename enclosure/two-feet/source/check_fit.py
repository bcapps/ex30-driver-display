"""Measure a fit variant in the original EX30 scan. Distances in mm."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from layout import DEFAULT, MOUNTS, POSITIONS, ROOT, model_key
from two_feet import key, out

# Load the transforms after selecting the layout.
from verify import COMMON, clearances, measure, meshes, read_scan


def check_mounts(scan, values):
    from sections import model_cut

    # Keep the cardboard and DXF sections specific to the original feet.
    # Only the interchangeable parts need extra sections in the viewer.
    overlays = {}
    values["mounts"] = {}
    for mount in MOUNTS[1:]:
        path = out / f"EX30-{model_key(key, mount)}.step"
        parts = meshes(path)
        gaps, points, shifts = clearances(scan, parts)
        for name in COMMON:
            for layer, distance in gaps.pop(name).items():
                np.testing.assert_allclose(
                    distance, values["gaps"][name][layer], atol=0.01
                )
        for name, pair in points.items():
            np.testing.assert_allclose(pair, values["points"][name], atol=0.01)
        values["mounts"][mount] = {"gaps": gaps, "travel": shifts}
        extra = {k: parts[k] for k in gaps if k not in values["gaps"]}
        for station, y in values["stations"].items():
            overlays.setdefault(station, {}).update(model_cut(extra, y))
    (out / f"source/mounts{key}.json").write_text(
        json.dumps(overlays, separators=(",", ":"))
    )


if __name__ == "__main__":
    scan = read_scan(Path(sys.argv[2]))
    values, rows, edges = measure(scan, meshes(out / f"EX30-{key}.step"))
    check_mounts(scan, values)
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
