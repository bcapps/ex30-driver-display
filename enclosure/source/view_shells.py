"""Finish the visible boundaries of the registered EX30 scan, in millimeters.

Only the detailed viewer uses these surfaces. Keep the trim panels separate
so the cutaways, fit checks and manufacturing files never rely on them.
"""

import networkx as nx
import numpy as np
import trimesh as tm
from scipy.ndimage import gaussian_filter1d


def trim(body, normals, offsets):
    # Cut the triangles at the edges of the display area, then drop loose scraps.
    planes = np.array(normals)
    part = tm.intersections.slice_mesh_plane(
        body, planes, planes * np.array(offsets)[:, None]
    )
    part.merge_vertices()
    return max(
        part.split(only_watertight=False, repair=False), key=lambda piece: piece.area
    )


def boundary(part):
    return part.edges_unique[np.bincount(part.edges_unique_inverse.ravel()) == 1]


def column_panels(cover):
    edges = nx.Graph(boundary(cover).tolist())
    assert all(degree == 2 for _, degree in edges.degree())
    panels = []
    for loop in nx.cycle_basis(edges):
        points = cover.vertices[loop].copy()
        x, y, z = points.T.copy()
        # Soften the stalks and underside, leaving the mount and cable area alone.
        free = (z < -39) | (x > 59) | (abs(y) > 97)
        points[free] = gaussian_filter1d(points, 6, axis=0, mode="wrap")[free]
        points[np.isclose(x, 4), 0] = 4
        points[np.isclose(z, -94), 2] = -94
        cover.vertices[loop] = points

        # Recess the two large openings beneath the shroud and camera.
        center = points.mean(axis=0)
        if z.min() < -93:
            center = [28, 0, -94]
        elif x.max() < 69 and np.ptp(y) > 145:
            center = [48, 0, -26]
        ring = np.arange(len(loop))
        faces = np.column_stack((ring, np.roll(ring, 1), np.full(len(loop), len(loop))))
        panels.append(tm.Trimesh(np.vstack((points, center)), faces, process=False))
    return tm.util.concatenate(panels)


def dash_panels(dash):
    # Cap the cut ends and join them below the steering column.
    rim = boundary(dash)
    _, y, z = dash.vertices[rim].mean(axis=1).T
    lower = rim[np.isclose(z, -70)]
    base = [[x, side, -118] for x in (-124, -44) for side in (-190, 190)]
    n = len(dash.vertices)
    tips, faces = [], []
    for i, side in enumerate((-190, 190)):
        end = rim[np.isclose(y, side)]
        (tip,) = np.intersect1d(end, lower)
        tips.append(tip)
        faces.extend([a, b, n + i] for a, b in end)
        faces.append([tip, n + i, n + 2 + i])

    left, right = tips
    faces.extend([[left, n + 2, n + 3], [left, n + 3, right]])
    # The end caps and sill remain visible from either side of the opening.
    faces += [face[::-1] for face in faces]

    # Only the driver-facing side fills the gap behind the column. Its upper
    # edge meets the scanned surface along a section inside the dash.
    section = tm.intersections.mesh_plane(dash, [1, 0, 0], [-12, 0, 0])
    top = np.unique(section.reshape(-1, 3).round(6), axis=0)
    vertices = np.vstack((dash.vertices, base, top[np.argsort(top[:, 1])]))
    last = len(vertices) - 1
    faces.extend([left, j + 1, j] for j in range(n + len(base), last))
    faces.append([left, right, last])
    panel = tm.Trimesh(vertices, faces, process=False)
    panel.remove_unreferenced_vertices()
    return panel


def finish(bodies):
    # Leave the back open for viewing the feet from below the dash.
    dash = trim(
        bodies["dash"],
        [[1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, -1], [0, 0, 1]],
        [-124, -190, -190, -54, -70],
    )
    cover = trim(bodies["sensor"], [[0, 0, 1], [1, 0, 0]], [-94, 4])
    return {
        "dash": dash,
        "sensor": cover,
        "wheel": bodies["wheel"],
        "dash_infill": dash_panels(dash),
        "sensor_infill": column_panels(cover),
    }
