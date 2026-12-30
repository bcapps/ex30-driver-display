"""Make bench parts from the STEP exports. All build plates are in mm."""

from pathlib import Path
from tempfile import TemporaryDirectory

import cadquery as cq
import numpy as np
import trimesh as tm
from layout import ROOT
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from supports import BACK

out = ROOT / "build/print"
PAIRS = (
    "Shoe",
    "Extended",
    "Cradle",
    "Side_pad",
    "Liner",
    "Liner_extended",
    "Insert",
    "Insert_extended",
)


def part(name):
    shape = cq.importers.importStep(str(ROOT / f"build/cad/{name}.step")).val()
    assert shape.isValid() and len(shape.Solids()) == 1, name
    with TemporaryDirectory() as temp:
        path = Path(temp) / "part.stl"
        shape.exportStl(
            str(path), tolerance=0.008, angularTolerance=0.07, relative=False
        )
        mesh = tm.load_mesh(path)
    # STL coordinates can collapse adjacent spline vertices to one point.
    mesh.update_faces(mesh.nondegenerate_faces() & mesh.unique_faces())
    mesh.remove_unreferenced_vertices()
    if name.startswith("Cradle_"):
        # Set the flat ends of the keys on the bed, keeping the arms low.
        mesh.apply_transform(tm.transformations.rotation_matrix(-np.pi / 2, [1, 0, 0]))
    elif name.startswith(("Insert_", "Liner_")):
        mesh.apply_transform(
            tm.transformations.rotation_matrix(np.deg2rad(BACK), [1, 0, 0])
        )
    elif name != "Housing":
        turn = np.pi / 2 if name.endswith("_L") else -np.pi / 2
        mesh.apply_transform(tm.transformations.rotation_matrix(turn, [0, 1, 0]))
    mesh.apply_translation(-mesh.bounds[0])
    target = out / f"{name}.stl"
    mesh.export(target)
    result = tm.load_mesh(target)
    print(name, len(result.faces), result.extents.round(4), result.is_volume)
    assert result.is_volume and result.body_count == 1, name
    # Integrate across individual spline spans on the curved cheeks and pads.
    props = GProp_GProps()
    error = BRepGProp.VolumePropertiesGK_s(shape.wrapped, props, 1e-6, True, True)
    assert 0 <= error < 0.001, (name, error)
    assert abs(result.volume - props.Mass()) < 0.001 * props.Mass(), name
    return result


def pair(kind):
    parts = {}
    offset = 0
    for side in "LR":
        name = f"{kind}_{side}"
        obj = part(name)
        obj.apply_translation([0, offset, 0] if kind == "Cradle" else [offset, 0, 0])
        offset += obj.extents[1 if kind == "Cradle" else 0] + 5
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
    for kind in PAIRS:
        pair(kind)
