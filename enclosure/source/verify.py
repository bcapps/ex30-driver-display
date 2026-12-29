"""Check the exported STEP directly against EX30.stl and repeat the angle study."""

import csv
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import cadquery as cq
import fcl
import numpy as np
import trimesh as tm
from layout import BACK, LOWER_X, LOWER_Z, ORIGIN, ROOT
from PIL import Image
from supports import tocar
from trimesh.ray.ray_pyembree import RayMeshIntersector
from vehicle import GROUPS, mesh, read_scan


def solid(m):
    model = fcl.BVHModel()
    model.beginModel(len(m.faces), len(m.vertices))
    model.addSubModel(
        np.ascontiguousarray(m.vertices, dtype=np.float64),
        np.ascontiguousarray(m.faces, dtype=np.int32),
    )
    model.endModel()
    return fcl.CollisionObject(model)


def gap(a, b):
    return max(0.0, fcl.distance(a, b, fcl.DistanceRequest(), fcl.DistanceResult()))


def parts(path):
    assembly = cq.Assembly.load(str(path))
    groups = {}
    body = []
    with TemporaryDirectory() as d:
        file = str(Path(d) / "piece.stl")
        for child in assembly.children:
            shape = child.obj.located(child.loc)
            shape.exportStl(file, tolerance=0.008, angularTolerance=0.07, relative=False)
            part = tm.load_mesh(file)
            part.vertices -= ORIGIN
            if child.name.startswith(("Straight", "Drop", "Liner", "Shoe")):
                groups[child.name] = solid(part)
            else:
                body.append(part)
            if child.name == "Lens":
                groups["Lens"] = solid(part)
    groups["Body"] = solid(tm.util.concatenate(body))
    return groups


def screen(scan):
    points, faces, _ = scan
    # Only triangles intersecting the eye-to-screen bounding box can block a ray.
    triangles = points[faces]
    selected = faces[
        ((triangles.max(1) >= [0, -110, 0]) & (triangles.min(1) <= [800, 110, 450])).all(1)
    ]
    used, idx = np.unique(selected.ravel(), return_inverse=True)
    rays = RayMeshIntersector(tm.Trimesh(points[used], idx.reshape(-1, 3), process=False))
    masks = {}
    for path in sorted((ROOT / "viewer/frames").glob("*.png")):
        data = np.asarray(Image.open(path).convert("RGB"), dtype=int)
        masks[path.stem] = np.abs(data - data[0, 0]).max(axis=-1) > 8
    active = np.logical_or.reduce(list(masks.values()))
    y, x = np.nonzero(active)
    pixels = np.column_stack(
        ((0.5 - (x + 0.5) / 1280) * 191.08, (0.5 - (y + 0.5) / 400) * 60.4, np.full(len(x), -0.012))
    )
    return rays, tocar(pixels), {k: v[active] for k, v in masks.items()}


def hidden(rays, targets, y, height=0):
    eyes = np.tile([650, y, 340.6 + height], (len(targets), 1))
    hits, idx, _ = rays.intersects_location(eyes, targets - eyes, multiple_hits=False)
    covered = np.zeros(len(eyes), bool)
    covered[idx] = (
        np.linalg.norm(hits - eyes[idx], axis=1)
        < np.linalg.norm(targets[idx] - eyes[idx], axis=1) - 0.03
    )
    return covered


def check(vehicle, assembly):
    scan = read_scan(vehicle)
    scene = {k: solid(mesh(*scan, k)) for k in GROUPS}
    items = parts(assembly)
    row_names = {
        "USB": "Straight_plug",
        "Cable": "Drop_lead",
        "D": "Shoe_L",
        "E": "Shoe_R",
        "D_liner": "Liner_L",
        "E_liner": "Liner_R",
    }
    with (ROOT / "checks/clearance_mm.csv").open() as fp:
        for row in csv.DictReader(fp):
            part = row_names.get(row["piece"], row["piece"])
            ob = scene["sensor" if row["scan"] == "shroud" else row["scan"]]
            actual = gap(items[part], ob)
            assert abs(actual - float(row["separation_mm"])) < 0.01, (part, row, actual)
    print("Verified case, cable, feet and liner clearances")
    rays, pixels, masks = screen(scan)
    with (ROOT / "checks/hidden_pixels.csv").open() as fp:
        for row in csv.DictReader(fp):
            if float(row["top_away_deg"]) != BACK:
                continue
            cut = hidden(
                rays, pixels, float(row["eye_rightward_mm"]), float(row["relative_eye_height_mm"])
            )
            for k, m in masks.items():
                count = int((m & cut).sum())
                assert count == int(row[k]), (k, row, count)
    print("Verified 11 screens at 30 eye positions")
    # Pivot only the rigid display about its bottom edge. The feet and lead
    # would need to be refitted for any variation from the selected pose.
    pivot = np.array([LOWER_X, 0, LOWER_Z])
    body, glass = items["Body"], items["Lens"]
    with (ROOT / "checks/angle_study.csv").open() as fp:
        for row in csv.DictReader(fp):
            theta = np.radians(float(row["back_deg"]) - BACK)
            c, s = np.cos(theta), np.sin(theta)
            rotation = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
            shift = pivot - rotation @ pivot + [float(row["move_toward_driver_mm"]), 0, 0]
            for part in (body, glass):
                part.setTransform(fcl.Transform(rotation, shift))
            for name, obj, target in [
                ("body_to_shroud_mm", body, "sensor"),
                ("body_to_dash_mm", body, "dash"),
                ("glass_to_shroud_mm", glass, "sensor"),
                ("body_to_wheel_mm", body, "wheel"),
            ]:
                actual = gap(obj, scene[target])
                assert abs(actual - float(row[name])) < 0.01, (name, row, actual)
            targets = pixels @ rotation.T + shift
            for label, y in (("center", 0), ("left", -32), ("right", 32)):
                mask = hidden(rays, targets, y)
                assert mask.sum() == int(row[label + "_hidden_content_union_pixels"]), row
                assert (mask & masks["park"]).sum() == int(row[label + "_hidden_park_pixels"]), row
    print("Verified 20 pose comparisons at three eye positions")


if __name__ == "__main__":
    if len(sys.argv) not in [2, 3]:
        sys.exit("Supply EX30.stl and optionally a replacement assembly STEP")
    check(
        Path(sys.argv[1]),
        Path(sys.argv[2]) if len(sys.argv) == 3 else ROOT / "cad/Display_in_EX30.step",
    )
