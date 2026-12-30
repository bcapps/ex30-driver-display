"""Loft three open reference surfaces from cross-section measurements in mm.

Only the upper rim, the camera cover and the dash lip enter the public viewer.
Use the original scan in check_fit.py for clearances and visibility.
"""

import sys
from pathlib import Path

import numpy as np
import trimesh as tm
from layout import ROOT
from trimesh.ray.ray_pyembree import RayMeshIntersector
from vehicle import mesh, read_scan, write_scene


def measure(body, origin, direction):
    rays = RayMeshIntersector(body)
    points = origin.reshape(-1, 3)
    hits, index, _ = rays.intersects_location(
        points, direction.reshape(-1, 3), multiple_hits=False
    )
    distance = np.full(len(points), np.nan)
    distance[index] = np.linalg.norm(hits - points[index], axis=1)
    return distance.reshape(origin.shape[:2]).round(2)


def loft(grid):
    rows, cols, _ = grid.shape
    assert np.isfinite(grid).all()
    start = np.arange(rows * cols).reshape(rows, cols)[:-1, :-1].ravel()
    faces = start[:, None] + [0, cols, cols + 1, 0, cols + 1, 1]
    return tm.Trimesh(grid.reshape(-1, 3), faces.reshape(-1, 3))


def radial(body, stations, x, z, angles):
    y, theta = np.meshgrid(stations, np.deg2rad(angles), indexing="ij")
    origin = np.stack(np.broadcast_arrays(x[:, None], y, z[:, None]), axis=-1)
    direction = np.stack([np.cos(theta), np.zeros_like(y), np.sin(theta)], axis=-1)
    radius = measure(body, origin, direction)
    return origin + radius[:, :, None] * direction


def rim(body):
    y = np.arange(-126, 127, 1)
    stations = [0, 50, 85, 110, 126]
    x = np.interp(abs(y), stations, [154.5, 156, 159, 164, 170])
    z = np.interp(abs(y), stations, [156, 154, 146, 132, 117])
    return loft(radial(body, y, x, z, np.arange(0, 361, 4)))


def flank(body, edge, hand):
    # Turn the sampling direction sideways at the end of the camera crown.
    # Follow the lower return as far as the measured seam, leaving the base open.
    outline = edge[:103, [0, 2]]
    base = np.array(
        [
            outline[-1],
            [39, -17.2],
            [42, -18.5],
            [46, -20.2],
            [49.5, -18.75],
            [53.3, -14.6],
            [56.8, -11.1],
            [59, -9],
            [60, -5],
            outline[0],
        ]
    )
    lower = np.linspace(base[:-1], base[1:], 7, endpoint=False, axis=1).reshape(-1, 2)
    ring = np.vstack([outline[:-1], lower, outline[0]])
    x, z = np.linspace(ring, [47, -3], 42, axis=1).transpose(2, 0, 1)
    origin = np.stack(np.broadcast_arrays(x, 100 * hand, z), axis=-1)
    direction = np.broadcast_to([0, -hand, 0], origin.shape)
    side = origin + measure(body, origin, direction)[:, :, None] * direction
    side[: len(outline), 0] = edge[: len(outline)]
    side[-1, 0] = edge[0]
    assert (side[:, :, 1] * hand > 65).all()
    return loft(side)


def cover(body):
    y = np.arange(-70, 71, 2)
    z = 11 - 11 * (y / 83) ** 4
    crown = radial(body, y, np.full_like(y, 46), z, np.arange(-9, 136, 2))
    # The support ledge curves away from the crown. Measure from above the
    # feet along the final 135° section line to include both contact patches.
    end = -24 + np.maximum(abs(y) - 60, 0) * 0.65
    u = np.linspace(46 + z, end, 65, axis=1)[:, 1:]
    origin = np.stack(np.broadcast_arrays(u - 70, y[:, None], 70), axis=-1)
    direction = np.broadcast_to([1, 0, -1], origin.shape) / np.sqrt(2)
    ledge = origin + measure(body, origin, direction)[:, :, None] * direction
    top = np.concatenate([crown, ledge], axis=1)
    result = tm.util.concatenate(
        [loft(top), flank(body, top[0], -1), flank(body, top[-1], 1)]
    )
    result.process(validate=True)
    assert result.edges_unique_length.max() < 6, "Sampling crossed an open edge"
    return result


def lip(body):
    # Look down and toward the windshield to catch the rounded edge.
    y, u = np.meshgrid(
        np.arange(-165, 166, 3), np.r_[-185:-38:3, -38:54:0.5], indexing="ij"
    )
    origin = np.stack([u + 80, y, np.full_like(u, 100)], axis=-1)
    direction = np.broadcast_to([-0.8, 0, -1], origin.shape)
    direction = direction / np.linalg.norm(direction[0, 0])
    depth = measure(body, origin, direction)
    samples = origin + depth[:, :, None] * direction
    # End each section at the column opening. Sample more closely near the lip.
    sections = []
    for row in samples:
        jumps = np.linalg.norm(np.diff(row, axis=0), axis=1)
        end = np.count_nonzero(np.logical_and.accumulate(jumps < 5)) + 1
        x, y, z = row[:end].T
        arc = np.r_[0, jumps[: end - 1].cumsum()]
        offset = arc[-1] * np.linspace(0, 1, 76) ** 2
        sections.append(
            np.stack([np.interp(arc[-1] - offset, arc, v) for v in (x, y, z)], axis=-1)
        )
    return loft(np.array(sections))


if __name__ == "__main__":
    scan = read_scan(Path(sys.argv[1]))
    surfaces = {"dash": lip, "wheel": rim, "sensor": cover}
    write_scene(
        {name: build(mesh(*scan, name)) for name, build in surfaces.items()},
        ROOT / "build/fit-surfaces.glb",
    )
