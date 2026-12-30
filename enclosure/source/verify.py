"""Check the exported STEP directly against EX30.stl and the saved fit measurements."""

import csv
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import cadquery as cq
import fcl
import numpy as np
import trimesh as tm
from design import CROWN, GLASS, VENT_DEPTH, VENT_ROWS
from layout import DEFAULT, ORIGIN, ROOT
from PIL import Image
from supports import BACK, LOWER_X, LOWER_Z, tocar, tocase
from trimesh.ray.ray_pyembree import RayMeshIntersector
from vehicle import GROUPS, mesh, read_scan

COMMON = ("Rigid", "Lens", "Straight_plug", "Drop_lead")
SEPARATE = (
    "Straight",
    "Drop",
    "Liner",
    "Shoe",
    "Extended",
    "Cradle",
    "Side_pad",
    "Bolt_center",
    "Nut_center",
)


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


def meshes(path):
    """Read the exported parts in the same local coordinate system as the scan."""
    assembly = cq.Assembly.load(str(path))
    count = 38 if "Bolt_center" in assembly.objects else 34
    assert len(assembly.children) == count
    result = {}
    with TemporaryDirectory() as d:
        file = str(Path(d) / "piece.stl")
        for child in assembly.children:
            shape = child.obj.located(child.loc)
            shape.exportStl(
                file, tolerance=0.008, angularTolerance=0.07, relative=False
            )
            m = tm.load_mesh(file)
            m.update_faces(m.nondegenerate_faces() & m.unique_faces())
            m.remove_unreferenced_vertices()
            m.vertices -= ORIGIN
            result[child.name] = m
    return result


def parts(models):
    result = {k: m for k, m in models.items() if k.startswith(SEPARATE)}
    body = [m for k, m in models.items() if k not in result]
    return {"Lens": models["Lens"], **result, "Rigid": tm.util.concatenate(body)}


def check_insertion(models):
    """Test the preassembled display and the separate power plug in case coordinates."""

    def local(m):
        return solid(tm.Trimesh(tocase(m.vertices), m.faces, process=False))

    case = local(models["Housing"])
    outside = SEPARATE + ("Housing", "M25_screws", "Washers", "Bolt_", "Nut_")
    display = local(
        tm.util.concatenate([m for k, m in models.items() if not k.startswith(outside)])
    )
    pivot = [0, -GLASS[1] / 2, 0]

    def check(degrees, offset):
        pose = tm.transformations.rotation_matrix(
            -np.deg2rad(degrees), [1, 0, 0], pivot
        )
        pose[2, 3] += offset
        display.setTransform(fcl.Transform(pose[:3, :3], pose[:3, 3]))
        assert not fcl.collide(
            display, case, fcl.CollisionRequest(), fcl.CollisionResult()
        ), (degrees, offset)

    # Lower edge first. At zero the bushings intentionally seat against the posts.
    for z in np.arange(-42, 0, 0.25):
        check(15, z)
    for angle in range(150, 0, -1):
        check(angle / 10, 0)

    # Sweep the full plug profile from below the housing to the power jack.
    plug = tocase(models["Straight_plug"].vertices)
    swept = tm.convex.convex_hull(np.vstack([plug, plug - [0, 24, 0]]))
    assert gap(solid(swept), case) > 1.7, "USB-C plug clearance"


def screen(scan):
    points, faces, _ = scan
    # Only triangles intersecting the eye-to-screen bounding box can block a ray.
    triangles = points[faces]
    selected = faces[
        (
            (triangles.max(1) >= [0, -110, 0]) & (triangles.min(1) <= [800, 110, 450])
        ).all(1)
    ]
    used, idx = np.unique(selected.ravel(), return_inverse=True)
    rays = RayMeshIntersector(
        tm.Trimesh(points[used], idx.reshape(-1, 3), process=False)
    )
    masks = {}
    for path in sorted((ROOT / "viewer/frames").glob("*.png")):
        data = np.asarray(Image.open(path).convert("RGB"), dtype=int)
        masks[path.stem] = np.abs(data - data[0, 0]).max(axis=-1) > 8
    active = np.logical_or.reduce(list(masks.values()))
    y, x = np.nonzero(active)
    pixels = np.column_stack(
        (
            (0.5 - (x + 0.5) / 1280) * 191.08,
            (0.5 - (y + 0.5) / 400) * 60.4,
            np.full(len(x), -0.012),
        )
    )
    return rays, tocar(pixels), {k: v[active] for k, v in masks.items()}


def hidden(rays, targets, height=0):
    eyes = np.tile([650, 0, 340.6 + height], (len(targets), 1))
    hits, idx, _ = rays.intersects_location(eyes, targets - eyes, multiple_hits=False)
    covered = np.zeros(len(eyes), bool)
    covered[idx] = (
        np.linalg.norm(hits - eyes[idx], axis=1)
        < np.linalg.norm(targets[idx] - eyes[idx], axis=1) - 0.03
    )
    return covered


def profiles(rays):
    """Sample the visible top and bottom pixel rows for the 2D viewer."""
    x = np.linspace(-95.54, 95.54, 193)
    result = {}
    for height in range(-20, 36):
        inner = np.zeros((2, len(x)))
        outer = np.broadcast_to([[30.2], [-30.2]], inner.shape)
        for _ in range(10):
            mid = (inner + outer) / 2
            face = np.column_stack(
                (-np.tile(x, 2), mid.ravel(), np.full(mid.size, -0.012))
            )
            mask = hidden(rays, tocar(face), height).reshape(mid.shape)
            outer = np.where(mask, mid, outer)
            inner = np.where(mask, inner, mid)
        result[height] = np.rint(200 - inner * 400 / 60.4).astype(int).tolist()
    return result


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


def check_vents(housing):
    """Probe the exported rear wall in screen coordinates."""
    assert len(VENT_ROWS) == 6
    rays = RayMeshIntersector(
        tm.Trimesh(tocase(housing.vertices), housing.faces, process=False)
    )

    def blocked(x, y, slope):
        origins = np.column_stack((x, y - slope, np.full(x.size, CROWN + 1)))
        directions = np.tile([0, slope, -1], (len(origins), 1))
        hits, _, _ = rays.intersects_location(origins, directions, multiple_hits=False)
        return np.count_nonzero(hits[:, 2] >= CROWN - VENT_DEPTH - 0.01)

    # Sample the width of every passage along its 45-degree axis.
    x, y = np.meshgrid([-30, -16, -2, 2, 16, 30], VENT_ROWS)
    assert blocked(x.ravel(), y.ravel(), 1) == 0, "Obstructed louver"
    # The two banks must hide the board when viewed straight through the back.
    x, y = np.mgrid[-31:31:0.25, -23:23:0.25]
    assert blocked(x.ravel(), y.ravel(), 0) == x.size, "Direct view through grille"


def clearances(scan, models):
    items = parts(models)
    scene = {name: solid(mesh(*scan, name)) for name in GROUPS}
    result = {}
    points = {}
    for name, part in items.items():
        obj = solid(part)
        result[name] = {key: gap(obj, ob) for key, ob in scene.items()}
        if name in ("Rigid", "Drop_lead"):
            nearest = fcl.DistanceResult()
            fcl.distance(
                obj,
                scene["dash"],
                fcl.DistanceRequest(enable_nearest_points=True),
                nearest,
            )
            points[name] = np.array(nearest.nearest_points).round(4).tolist()
        print(name, {k: round(v, 3) for k, v in result[name].items()})
    assert result["Rigid"]["sensor"] > 1
    assert min(part["dash"] for part in result.values()) > 3
    liners = [k for k in result if k.startswith("Liner_")]
    assert len(liners) == 2 and all(result[k]["sensor"] < 0.1 for k in liners)
    assert all(
        g["wheel"] > 0 and (k in liners or g["sensor"] > 0) for k, g in result.items()
    )
    full = solid(tm.util.concatenate([m for k, m in items.items() if k != "Lens"]))
    shifts = {
        name: travel(full, scene["dash"], vec)
        for name, vec in [
            ("diagonal", [-1.0, 0.0, -1.0]),
            ("down", [0.0, 0.0, -1.0]),
            ("toward_windshield", [-1.0, 0.0, 0.0]),
        ]
    }
    print("Translation until first contact", shifts)
    return result, points, shifts


def measure(scan, models):
    check_vents(models["Housing"])
    check_insertion(models)
    result, points, shifts = clearances(scan, models)
    rays, pixels, masks = screen(scan)
    assert len(masks) == 11
    sight = []
    counts = []
    for dz in (-10, 0, 5, 10, 15, 20, 25):
        cover = hidden(rays, pixels, dz)
        counts.append([dz, *(int((m & cover).sum()) for m in masks.values())])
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
    lens = tocase(models["Lens"].vertices)
    np.testing.assert_allclose(lens.min(0), [-104, -34.9, 0], atol=0.002)
    np.testing.assert_allclose(lens.max(0), [104, 34.9, 1.2], atol=0.002)
    values = {
        "back_deg": BACK,
        "rim_x": LOWER_X,
        "rim_z": LOWER_Z,
        "gaps": result,
        "points": points,
        "stations": {
            "D": -46.5,
            "C": 0,
            "P": 21.4,
            "T": round(points["Rigid"][0][1], 2),
            "E": 46.5,
        },
        "travel": shifts,
        "sightlines": sight,
    }
    return values, [["relative_eye_height_mm", *masks], *counts], profiles(rays)


def check(vehicle, assembly):
    values, rows, edges = measure(read_scan(vehicle), meshes(assembly))
    saved = json.loads((ROOT / f"two-feet/check-{DEFAULT}.json").read_text())
    masks = json.loads((ROOT / "two-feet/source/visibility.json").read_text())[DEFAULT]
    for height, outline in edges.items():
        np.testing.assert_allclose(outline, masks[str(height)], atol=1)
    for name in ("back_deg", "rim_x", "rim_z", "sightlines", "stations"):
        assert values[name] == saved[name], name
    for name, pair in saved["points"].items():
        np.testing.assert_allclose(values["points"][name], pair, atol=0.01)
    gaps = values["gaps"]
    if "Shoe_L" not in gaps:
        mount = "contoured" if "Cradle_L" in gaps else "extended"
        variant = saved["mounts"][mount]
        saved["gaps"] = {k: saved["gaps"][k] for k in COMMON} | variant["gaps"]
        saved["travel"] = variant["travel"]
    assert gaps.keys() == saved["gaps"].keys()
    for name, distances in saved["gaps"].items():
        for layer, expected in distances.items():
            assert abs(values["gaps"][name][layer] - expected) < 0.01, (name, layer)
    for axis, expected in saved["travel"].items():
        assert abs(values["travel"][axis] - expected) < 0.01, axis
    with (ROOT / "checks/hidden_pixels.csv").open() as fp:
        assert list(csv.reader(fp)) == [list(map(str, row)) for row in rows]
    print(
        f"Verified {len(gaps) * len(GROUPS)} distances, 3 directions of motion and 11 screens at {len(rows) - 1} centered heights"
    )


if __name__ == "__main__":
    if len(sys.argv) not in [2, 3]:
        sys.exit("Supply EX30.stl and optionally a replacement assembly STEP")
    check(
        Path(sys.argv[1]),
        Path(sys.argv[2]) if len(sys.argv) == 3 else ROOT / "cad/Display_in_EX30.step",
    )
