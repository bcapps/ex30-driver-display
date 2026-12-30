"""Read the 2024 Ultra scan and export viewer layers in the shared coordinate frame."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import trimesh as tm
from layout import ORIGIN, ROOT
from scipy.sparse import coo_matrix, csgraph
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkIOGeometry import vtkSTLReader

# Component labels are specific to this mesh and VTK's vertex merge order.
GROUPS = {
    "dash": ([1, 29, 32, 33, 34, 35, 38, 57], "89939b"),
    "wheel": (range(79, 87), "484f58"),
    "sensor": ([72, 76, 78], "39434c"),
}


def read_scan(path):
    reference = json.loads((ROOT / "checks/verification.json").read_text())
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != reference["sha256"]:
            raise ValueError(
                "Scan differs from the registered EX30.stl. Check scale and alignment before use."
            )
    reader = vtkSTLReader()
    reader.SetFileName(str(path))
    reader.MergingOn()
    reader.Update()
    data = reader.GetOutput()
    points = vtk_to_numpy(data.GetPoints().GetData()).copy()
    faces = (
        vtk_to_numpy(data.GetPolys().GetConnectivityArray())
        .astype(np.int32)
        .reshape(-1, 3)
    )
    assert len(faces) == reference["triangles"]
    edges = coo_matrix(
        (np.ones(faces.size, np.uint8), (faces.ravel(), faces[:, [1, 2, 0]].ravel())),
        shape=(len(points), len(points)),
    ).tocsr()
    count, groups = csgraph.connected_components(edges, directed=False)
    assert count == 90
    return points - ORIGIN, faces, groups[faces[:, 0]]


def mesh(points, faces, labels, name):
    indices = faces[np.isin(labels, list(GROUPS[name][0]))]
    if name == "dash":
        triangles = points[indices]
        indices = indices[
            (
                (triangles.max(1) > [-305, -307, -157])
                & (triangles.min(1) < [148, 313, 200])
            ).all(1)
        ]
    used, local = np.unique(indices.ravel(), return_inverse=True)
    return tm.Trimesh(points[used], local.reshape(-1, 3), process=False)


def write_scene(bodies, out):
    scene = tm.Scene()
    for name, body in bodies.items():
        layer = name.removesuffix("_infill")
        color = GROUPS[layer][1]
        # glTF is in meters, with Y up and +Z toward the driver's seat.
        body.vertices = body.vertices[:, [1, 2, 0]] * 0.001
        values = np.array(list(bytes.fromhex(color))) / 255
        linear = np.where(
            values < 0.04045, values / 12.92, ((values + 0.055) / 1.055) ** 2.4
        )
        mat = tm.visual.material.PBRMaterial(
            name=name,
            baseColorFactor=[*linear, 1.0],
            metallicFactor=0.02,
            roughnessFactor=0.82,
            doubleSided=True,
        )
        body.visual = tm.visual.TextureVisuals(material=mat)
        scene.add_geometry(
            body,
            node_name=name,
            geom_name=name,
            metadata={"group": layer},
            parent_node_name=layer if name != layer else None,
        )
        print(name, len(body.faces))
    out.parent.mkdir(exist_ok=True)
    scene.export(out, include_normals=True)
    print(out)


def export(path):
    from view_shells import finish

    scan = read_scan(path)
    bodies = {name: mesh(*scan, name) for name in GROUPS}
    write_scene(finish(bodies), ROOT / "build/vehicle.glb")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Supply the path to the original EX30.stl")
    export(Path(sys.argv[1]))
