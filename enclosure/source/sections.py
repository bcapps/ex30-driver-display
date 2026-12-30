"""Cut the display and scan at the feet, center, lead and closest case corner."""

import json
import sys
from pathlib import Path

import ezdxf
import numpy as np
import shapely as sh
import trimesh as tm
from layout import DEFAULT, ROOT
from vehicle import read_scan
from verify import meshes

COLORS = {
    "dash": 8,
    "camera": 5,
    "Liner": 3,
    "Shoe": 4,
    "Housing": 7,
    "Lens": 2,
    "LCD": 3,
    "Drop": 30,
    "Straight": 32,
}


def vehicle_cut(scan, y):
    points, faces, labels = scan
    result = {}
    for name, label in (("dash", 1), ("camera", 72)):
        body = tm.Trimesh(points, faces[labels == label], process=False)
        segments = tm.intersections.mesh_plane(body, [0, 1, 0], [0, y, 0])
        lines = sh.line_merge(sh.multilinestrings(segments[:, :, [0, 2]].round(7)))
        section = lines.intersection(sh.box(-82, -41, 79, 101))
        result[name] = [
            np.asarray(line.simplify(0.009).coords).round(3).tolist()
            for line in sh.get_parts(section)
            if line.length > 0.02
        ]
    return result


def model_cut(models, y):
    layers = {}
    for name, part in models.items():
        if not part.bounds[0, 1] < y < part.bounds[1, 1]:
            continue
        plane = part.section([0, 1, 0], [0, y, 0])
        if plane is None:
            continue
        lines = [sh.LineString(p[:, [0, 2]]) for p in plane.discrete]
        paths = [
            np.asarray(line.simplify(0.016).coords).round(3).tolist()
            for line in lines
            if line.length > 0.04
        ]
        if paths:
            layers[name] = paths
    return layers


def section(models, scan, y):
    return vehicle_cut(scan, y) | model_cut(models, y)


def dxf(layers, path):
    drawing = ezdxf.new("R2010", units=ezdxf.units.MM)
    for name, paths in layers.items():
        drawing.layers.add(name, color=COLORS.get(name.split("_")[0], 9))
        for loop in paths:
            closed = loop[0] == loop[-1]
            drawing.modelspace().add_lwpolyline(
                loop[:-1] if closed else loop, close=closed, dxfattribs={"layer": name}
            )
    drawing.set_modelspace_vport(height=155, center=(0, 30))
    drawing.saveas(path)
    saved = ezdxf.readfile(path)
    assert saved.units == ezdxf.units.MM and not saved.audit().errors
    assert len(saved.modelspace()) == sum(map(len, layers.values()))


if __name__ == "__main__":
    scan = read_scan(Path(sys.argv[1]))
    key = sys.argv[2] if len(sys.argv) > 2 else DEFAULT
    kit = ROOT / "two-feet"
    active = key == DEFAULT
    models = meshes(
        ROOT / "cad/Display_in_EX30.step" if active else kit / f"EX30-{key}.step"
    )
    cuts = {}
    stations = json.loads((kit / f"check-{key}.json").read_text())["stations"]
    if active:
        # The first contact straight down is inboard of the closest corner at rest.
        stations["V"] = 32.56
    for code, y in stations.items():
        layers = section(models, scan, y)
        if active:
            dxf(layers, ROOT / f"cad/Section_{code}.dxf")
        cuts[code] = layers
        print(code, y, "mm", len(layers), "layers")
    (kit / f"source/cuts{key}.json").write_text(json.dumps(cuts, separators=(",", ":")))
