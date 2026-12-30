"""Two-piece cradle in local scan coordinates, returned in the shared display frame.

flanks.json holds independently fitted lateral distances for the left and right
contact patches. Samples are 1 mm apart starting at X=33, Z=-22. The outline
turns in at the bottom and stops above the unmeasured seam.
"""

import json
from functools import lru_cache
from pathlib import Path

import cadquery as cq
import numpy as np
import reference as ref
from design import cleaned
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
from OCP.GeomAPI import GeomAPI_PointsToBSplineSurface
from OCP.TColStd import TColStd_Array2OfReal
from scipy.ndimage import gaussian_filter
from supports import placement, wire

RIM = [
    (35.35, 2),
    (36.8, 5.85),
    (41.65, 8.8),
    (46.2, 9.4),
    (49.55, 7.7),
    (52.55, 3),
    (56.38, -3.7),
    (57.35, -8.7),
    (56.24, -11.51),
    (53.1, -14.68),
    (49.4, -17.92),
    (46.2, -19.76),
    (43.2, -18.1),
    (40.7, -13.55),
    (36.8, -6.1),
]
FLANKS = json.loads(Path(__file__).with_name("flanks.json").read_text())


def surface(y):
    # Interpolate on a fixed X/Z grid so that the inside and outside faces
    # share the same parameterization even on the tight lower return.
    heights = TColStd_Array2OfReal(1, len(y), 1, y.shape[1])
    for (i, j), v in np.ndenumerate(y):
        heights.SetValue(i + 1, j + 1, -v)
    builder = GeomAPI_PointsToBSplineSurface()
    builder.Interpolate(heights, 33, 1, -22, 1)
    face = cq.Face(BRepBuilderAPI_MakeFace(builder.Surface(), 1e-7).Face())
    return face.rotate((0, 0, 0), (1, 0, 0), 90)


def layer(inside, outside, scale=1):
    points = [
        cq.Vector(46 + (x - 46) * scale, 62, -5 + (z + 5) * scale) for x, z in RIM
    ]
    rim = cq.Wire.assembleEdges([cq.Edge.makeSpline(points, periodic=True)])
    blank = cq.Solid.extrudeLinear(rim, [], (0, 33, 0))
    halves = blank.split(inside).Solids()
    assert len(halves) == 2
    halves = max(halves, key=lambda s: s.Center().y).split(outside).Solids()
    assert len(halves) == 2
    return min(halves, key=lambda s: s.Center().y)


@lru_cache(None)
def beam():
    # Loft rounded sections normal to the diagonal from the shoe to the cheek.
    # Each row gives X, Y, Z, half width and half height.

    data = [
        (13, 55, -7.5, 4, 4.8),
        (16.5, 57.2, -7.5, 3.7, 4.55),
        (21.8, 59.8, -6.85, 3.15, 4.35),
        (24.5, 65, -3.6, 3.15, 4.4),
        (26.5, 69, -0.9, 3.05, 4.7),
        (30.7, 74.2, 0.05, 3.1, 5.15),
        (35.7, 78.3, -0.3, 2.75, 6.0),
        (39.8, 81.8, -0.45, 2.0, 6.55),
    ]
    a = 0.64
    b = np.sqrt(1 - a * a)

    def section(x, y, z, rv, rz):
        u = a * x + b * y
        v = b * x - a * y
        return wire(u, v - rv, v + rv, z - rz, z + rz, 1.89)

    body = cq.Solid.makeLoft([section(*p) for p in data])
    return body.rotate((0, 0, 0), (0, 0, 1), -np.degrees(np.arcsin(a)))


def block(length, width, height, p, fillet):
    return cq.Workplane().box(length, width, height).edges().fillet(fillet).translate(p)


cx, top, bottom, split = 13.85, 0.15, -11.97, -3.25
seat = -6.65


def fastener(body, x, z):
    return (
        body.translate((-x, -ref.LOCK_Y, -ref.FOOT_Z))
        .rotate((0, 0, 0), (0, 1, 0), -90)
        .rotate((0, 0, 0), (0, 0, 1), 90)
        .translate((cx, 0, z))
    )


def hardware():
    screw = fastener(ref.lock_bolt(), 60.5, top)
    nut = fastener(ref.lock_nut(), ref.NUT_CENTER + 2, seat).rotate(
        (cx, 0, 0), (cx, 0, 1), 90
    )
    local = placement().inverse
    return {"Bolt_center": screw.moved(local), "Nut_center": nut.moved(local)}


def link(h):
    # Shouldered, keyed lap. Side rails limit twisting around the fastener.
    y0 = -6.25 if h > 0 else -11
    y1 = 11 if h > 0 else 6.25
    core = block(
        11.8, y1 - y0, top - bottom, (cx, (y0 + y1) / 2, (top + bottom) / 2), 0.75
    )
    bar = block(5.6, 26.15, 8, (16, h * 22.42, -7), 0.85)
    body = core.union(bar)
    if h < 0:
        # Nut is inserted from the open end. The other shoulder closes this
        # opening when the halves meet and the floor holds it during assembly.
        cavity = ref.hex_z(cx, 0, seat - 4.22, 5.85, 4.22).rotate(
            (cx, 0, 0), (cx, 0, 1), 90
        )
        tunnel = cq.Workplane().box(5.85, 8, 4.22).translate((cx, 4, seat - 2.11))
        slot = cq.Workplane().box(8.45, 16, 10).translate((cx, 1.35, split + 5))
        relief = cq.Workplane().box(18, 16, 10).translate((cx, 1.35, split + 6.55))
        body = body.cut(slot).cut(relief).cut(cavity).cut(tunnel)
    else:
        body = body.cut(
            cq.Workplane().box(20, 16, 12).translate((cx, -1.35, split - 6))
        )
        for sign in (-1, 1):
            body = body.cut(
                cq.Workplane()
                .box(5, 16, 15)
                .translate((cx + sign * 6.52, -1.35, split))
            )
    body = body.cut(ref.cyl(1.70, 16, cx, 0, -13))
    return body.val()


def half(hand, shoe):
    profile = np.asarray(FLANKS["L" if hand < 0 else "R"])
    x = 33 + np.arange(len(profile))[:, None]
    gap = 1.12 + 0.92 * np.clip((47 - x) / 7, 0, 1) ** 2
    offset = gaussian_filter(profile, 0.8) + gap
    contact = surface(offset)
    cheek = layer(contact, surface(offset + 3.85))
    edge = max(cheek.Edges(), key=lambda e: e.Center().y)
    cheek = cheek.fillet(0.68, [edge])
    pad = layer(surface(profile + 0.21), surface(offset - 0.05), 0.955)
    sections = beam().split(contact).Solids()
    assert len(sections) == 2
    arm = cleaned(cheek.fuse(max(sections, key=lambda s: s.Volume())))
    if hand < 0:
        arm, pad = arm.mirror("XZ"), pad.mirror("XZ")
    local = placement().inverse
    body = cleaned(shoe.fuse(arm.moved(local), link(hand).moved(local)))
    return body, pad.moved(local)
