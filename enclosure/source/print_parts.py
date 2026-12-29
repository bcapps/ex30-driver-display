"""Make bench parts from the STEP exports. All build plates are in mm."""

from pathlib import Path
from tempfile import TemporaryDirectory

import cadquery as cq
import numpy as np
import trimesh as tm
from layout import ROOT

out = ROOT / "build/print"


def part(name):
    shape = cq.importers.importStep(str(ROOT / f"build/cad/{name}.step")).val()
    with TemporaryDirectory() as temp:
        path = Path(temp) / "part.stl"
        shape.exportStl(
            str(path), tolerance=0.008, angularTolerance=0.07, relative=False
        )
        mesh = tm.load_mesh(path)
    if name != "Housing":
        turn = np.pi / 2 if name.endswith("_L") else -np.pi / 2
        mesh.apply_transform(tm.transformations.rotation_matrix(turn, [0, 1, 0]))
    mesh.apply_translation(-mesh.bounds[0])
    target = out / f"{name}.stl"
    mesh.export(target)
    result = tm.load_mesh(target)
    print(name, len(result.faces), result.extents.round(4), result.is_volume)
    assert result.is_volume and result.body_count == 1, name
    assert abs(result.volume - shape.Volume()) < 0.001 * shape.Volume(), name
    return result


def pair(kind):
    parts = {}
    for i, side in enumerate("LR"):
        name = f"{kind}_{side}"
        obj = part(name)
        obj.apply_translation([i * 24, 0, 0])
        parts[name] = obj
    path = out / f"{kind}_pair.3mf"
    tm.Scene(parts).export(path)
    saved = tm.load_scene(path)
    assert saved.units == "millimeter" and len(saved.geometry) == 2
    for mesh, ref in zip(saved.to_geometry().split(), parts.values()):
        assert mesh.is_volume and np.allclose(mesh.bounds, ref.bounds, atol=0.0001)


if __name__ == "__main__":
    out.mkdir(parents=True, exist_ok=True)
    part("Housing")
    pair("Shoe")
    pair("Liner")
