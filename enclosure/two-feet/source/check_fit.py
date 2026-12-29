"""Check a STEP variant against the supplied EX30.stl. Distances in mm."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import cadquery as cq
import fcl
import numpy as np
import trimesh as tm
from vehicle import GROUPS, mesh, read_scan

from two_feet import frame, key, layout, out

# Load the sightline transform after choosing the support frame.
# isort: split
from verify import gap, hidden, screen, solid


def recover():
    assembly = cq.Assembly.load(str(out / f"EX30-{key}.step"))
    parts = {}
    body = []
    with TemporaryDirectory() as d:
        path = Path(d) / "part.stl"
        for child in assembly.children:
            shape = child.obj.located(child.loc)
            shape.exportStl(
                str(path), tolerance=0.008, angularTolerance=0.07, relative=False
            )
            m = tm.load_mesh(path)
            m.vertices -= layout.ORIGIN
            name = child.name
            if name == "Lens" or name.startswith(("Liner", "Shoe", "Drop", "Straight")):
                parts[name] = m
            if not name.startswith(("Liner", "Shoe", "Drop", "Straight")):
                body.append(m)
        parts["Rigid"] = tm.util.concatenate(body)
    assert len(assembly.children) == 34
    return parts


def travel(ob, target, direction, stop=25):
    # Translate the whole assembly against the fixed dash. Use the shortest distance
    # as a lower bound on every step to avoid skipping thin surfaces.
    distance = 0.0
    while distance <= stop:
        ob.setTransform(fcl.Transform(np.eye(3), np.array(direction) * distance))
        delta = gap(ob, target)
        if delta < 0.0002:
            return distance
        distance += delta / np.linalg.norm(direction)
    return None


def main():
    scan = read_scan(Path(sys.argv[2]))
    parts = recover()
    scene = {name: solid(mesh(*scan, name)) for name in GROUPS}
    result = {}
    for name, part in parts.items():
        obj = solid(part)
        result[name] = {key: gap(obj, ob) for key, ob in scene.items()}
        print(name, {k: round(v, 3) for k, v in result[name].items()})
    assert result["Rigid"]["sensor"] > 1
    assert min(part["dash"] for part in result.values()) > 3
    assert all(result[f"Liner_{side}"]["sensor"] < 0.1 for side in ("L", "R"))
    full = solid(tm.util.concatenate([m for k, m in parts.items() if k != "Lens"]))
    shifts = {
        name: travel(full, scene["dash"], vec)
        for name, vec in [
            ("diagonal", [-1.0, 0.0, -1.0]),
            ("down", [0.0, 0.0, -1.0]),
            ("toward_windshield", [-1.0, 0.0, 0.0]),
        ]
    }
    print("Translation until first contact", shifts)
    rays, pixels, masks = screen(scan)
    assert len(masks) == 11
    sight = []
    for dz in (-10, 0, 2, 5, 10):
        cover = hidden(rays, pixels, 0, dz)
        sight.append(
            {
                "height": dz,
                "union_hidden": int(cover.sum()),
                "park_hidden": int((cover & masks["park"]).sum()),
            }
        )
        if dz == 0:
            assert not cover.any()
    print(sight)
    lens = frame.tocase(parts["Lens"].vertices)
    np.testing.assert_allclose(lens.min(0), [-104, -34.9, 0], atol=0.002)
    np.testing.assert_allclose(lens.max(0), [104, 34.9, 1.2], atol=0.002)
    values = {
        "back_deg": layout.BACK,
        "rim_x": layout.LOWER_X,
        "rim_z": layout.LOWER_Z,
        "gaps": result,
        "travel": shifts,
        "sightlines": sight,
    }
    (out / f"check-{key}.json").write_text(json.dumps(values, indent=2) + "\n")


if __name__ == "__main__":
    main()
