"""Feet and power envelope for the selected display position. Dimensions in millimeters.
shroud.json stores independent degree-six Chebyshev fits to the two contact patches.
"""

import json
import math
from functools import lru_cache
from pathlib import Path

import cadquery as cq
import numpy as np
from design import POWER_X, POWER_Y, POWER_Z
from layout import ACTIVE, HALF_HEIGHT, POSITIONS
from numpy.polynomial.chebyshev import chebder, chebval2d
from OCP.gp import gp_Trsf

source = Path(__file__).resolve().parent
coefficients = json.loads((source / "shroud.json").read_text())


def model(hand):
    return np.asarray(coefficients[str(hand)])


BACK, LOWER_X, LOWER_Z = POSITIONS[ACTIVE]
angle = math.radians(BACK)
co, si = math.cos(angle), math.sin(angle)
R = np.array([[0, -si, -co], [-1, 0, 0], [0, co, -si]])
u = np.array([LOWER_X, 0, LOWER_Z]) + R @ [0, HALF_HEIGHT, 1]


def placement(origin=(0, 0, 0)):
    """Move a display-coordinate solid into the local or full scan frame."""
    transform = gp_Trsf()
    transform.SetValues(*np.column_stack([R, u + origin]).ravel())
    return cq.Location(transform)


def tocase(q):
    return (np.asarray(q) - u) @ R


def tocar(q):
    return np.asarray(q) @ R.T + u


def xyz(x, y, z):
    return np.stack(np.broadcast_arrays(x, y, z), axis=-1)


def profile(hand, x, y, offset=0):
    a, b = (x - 14) / 8, (y - 46) / 18
    c = model(hand)
    z = chebval2d(a, b, c)
    dx = chebval2d(a, b, chebder(c, axis=0)) / 8
    dy = chebval2d(a, b, chebder(c, axis=1)) / 18
    k = offset / np.sqrt(dx * dx + dy * dy + 1)
    return xyz(x - k * dx, hand * (y - k * dy), z + k)


def contour(hand, gap):
    x, y = np.meshgrid(np.linspace(6, 22, 16), np.linspace(28, 64, 18), indexing="ij")
    q = tocase(profile(hand, x, y, gap))
    return cq.Face.makeSplineApprox(
        [[cq.Vector(*p) for p in row] for row in q], tol=0.002, minDeg=2, maxDeg=6
    )


def box(x0, x1, y0, y1, z0, z1, r=0):
    w = cq.Workplane().box(x1 - x0, y1 - y0, z1 - z0)
    if r:
        w = w.edges("|Y").fillet(r)
    return w.val().translate(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))


def wire(y, start, end, low, high, rad=1.7):
    s = box(start, end, y, y + 1, low, high, rad)
    return min(s.Faces(), key=lambda f: f.Center().y).outerWire()


def depth(x, y):
    return (x - u[0] - R[0, 1] * y) / R[0, 2]


@lru_cache(None)
def build_blank(extended):
    tenon = cq.importers.importStep(str(source / "Socket_key.step")).val()
    top = wire(-51.7, 32.5, 60.5, 2.40, 15.50)

    def shaft(y, lo=9.25, hi=18.5):
        return wire(y, 32.5, 60.5, depth(hi, y), depth(lo, y))

    sections = [top, shaft(-54.6)]
    if extended:
        # Flare below the socket, keeping the tenon and clamping face unchanged.
        sections.extend([shaft(-56.5), shaft(-61.5, 7.5, 20), shaft(-95, 7.5, 20)])
    else:
        sections.append(shaft(-95))
    solid = cq.Solid.makeLoft(sections, ruled=True)
    return tenon.fuse(solid).clean()


LINER = 2.0
FILM = 0.2


def foot(hand, extended=False):
    """Return the shoe, complete liner envelope and optional tape-ready insert."""
    blank = build_blank(extended)
    if hand == 1:
        blank = blank.mirror("YZ")

    def split(part, offset):
        halves = part.split(contour(hand, offset)).Solids()
        assert len(halves) == 2
        return sorted(halves, key=lambda s: s.Center().y)

    bottom, shoe = split(blank, LINER)
    _, liner = split(bottom, 0)
    # The two films replace material on both curved faces, preserving height.
    inner, _ = split(liner, LINER - FILM)
    _, insert = split(inner, FILM)
    return shoe, liner, insert


# All dimensions are design limits in mm. No fitted cable part number is assumed.
inlet = (POWER_X, POWER_Y, POWER_Z)
mold = 14.0
width = 12.2
thickness = 6.3
lead_d = 3.5
shift = 5.5
straight = 0.5
finish = -17.0


def boot():
    length = mold
    x, y, z = inlet
    return (
        cq.Workplane()
        .box(width, length, thickness)
        .edges("|Y")
        .fillet(1.55)
        .edges("<Y")
        .fillet(1.0)
        .val()
        .translate((x, y - length / 2, z))
    )


def cable():
    r, offset, length = 10.0, shift, mold
    x, y, z = inlet
    y -= length
    top = cq.Vector(x, y, z)
    tilt = angle
    # Route from the port axis into two mutually tangent arcs ending plumb.
    y -= straight
    beta = math.acos(
        (math.cos(tilt) + 1 - (offset - straight * math.sin(tilt)) / r) / 2
    )

    def first(t):
        return cq.Vector(x, y - r * math.sin(t), z - r * (1 - math.cos(t)))

    a = beta - tilt
    start, mid = first(0), first(a)

    def second(t):
        return mid + cq.Vector(
            0, r * (math.sin(a - t) - math.sin(a)), r * (math.cos(a) - math.cos(a - t))
        )

    stop = second(beta)
    end = stop + cq.Vector(0, -math.cos(tilt), math.sin(tilt)) * (
        tocar(stop.toTuple())[2] - finish
    )
    assert stop.y > end.y
    wire = cq.Wire.assembleEdges(
        [
            cq.Edge.makeLine(top, start),
            cq.Edge.makeThreePointArc(start, first(a / 2), mid),
            cq.Edge.makeThreePointArc(mid, second(beta / 2), stop),
            cq.Edge.makeLine(stop, end),
        ]
    )
    return cq.Workplane("XZ", origin=top).circle(lead_d / 2).sweep(wire).val()
