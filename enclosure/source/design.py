"""EX30 housing. Millimeters from glass center, +X left from the driver's
seat, +Y up the screen, +Z into the case.
"""

from math import hypot

import cadquery as cq
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet

# Vendor STEP measurements. Port end of the Pi is on the right in rear view.
GLASS = (208.0, 69.8)
POST_X = (-45.1, 68.9)
POST_Y = (-29.2, 29.9)
POST_Z = 14.0
RIM_GAP = 1.1
LENS_GAP = 1.2
LENS_DEPTH = 2.0
LENS_R = 1.65
WALL = 2.2
X = GLASS[0] / 2 + RIM_GAP + WALL
Y = GLASS[1] / 2 + RIM_GAP + WALL
FRONT = -1.0
CROWN = 38.4
ROOF = 2.0
SHOULDER = 57.3
KNEE = 29.7
TIP_R = 11.8
SIDE = 0.095
UP = 0.115
UP_IN = 0.09
SIDE_IN = 0.041
UP_R = 12.0
UP_IR = 10.0
UP_CROWN = 10.0
UP_ICROWN = 9.5
REAR_R = 37.0
INNER_REAR = 18.0
INNER_TIP = 9.75
CORNER_R = 9.0
DRAFT_X = 0.523
DRAFT_Y = 2.87
BOSS_R = 5.85
WELL_R = 3.75
BORE_R = 1.75
LAND = 3.0
VENT_DEPTH = 5.5
VENT_ROWS = (-20.5, -14.25, -8.0, 8.0, 14.25, 20.5)
PI_TOP = 19.0  # 35 mm assembled height less the nominal 16 mm USB stack
POWER_Z = PI_TOP + 1.7
POWER_X = -21.4
POWER_Y = -27.7
FOOT_Z = 9.15
BASE_Y = -50.0
LOCK_Y = -44.35
KEY_START = 36.0
KEY_END = 57.0
PLAY = 0.4
NUT_CENTER = 52.5


def box(x0, x1, y0, y1, z0, z1, r=0, axis="Z"):
    part = cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0)
    if r:
        part = part.edges("|" + axis).fillet(r)
    return part.val().translate(((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5))


def cyl(r, L, x, y, z, axis=(0, 0, 1)):
    return cq.Solid.makeCylinder(r, L, (x, y, z), axis)


def along_x(r, x0, x1, y=LOCK_Y, z=FOOT_Z):
    return cyl(r, x1 - x0, x0, y, z, (1, 0, 0))


def pair(s):
    return [s, s.mirror("YZ")]


def cleaned(s):
    result = s.clean()
    assert result.isValid() and len(result.Solids()) == 1, (
        result.isValid(),
        len(result.Solids()),
    )
    return result.Solids()[0]


def fillet(s, r, test):
    edges = [e for e in s.Edges() if test(e.Center(), e)]
    if not edges:
        raise ValueError("Missing blend edge")
    return s.Solids()[0].fillet(r, edges)


def panel_section(inner=False):
    # Four planes slope away from the crown. Offset each plane along its
    # normal. Tighter inside radii keep the Pi clear at the two shoulders.
    d = WALL if inner else 0.0
    x, y = X - d, Y - d
    z0 = FRONT - (1 if inner else 0)
    z = CROWN - (ROOF if inner else 0.0)
    vx = SIDE_IN if inner else SIDE
    vy = UP_IN if inner else UP

    def clipped(plane, lim, start, slope, v):
        h = CROWN + start * slope - d * hypot(1, slope)
        w = (h - z) / slope
        e = (h - (lim + FRONT * v) * slope) / (1 - v * slope)
        u = lim - (e - FRONT) * v
        m = lim - (z0 - FRONT) * v
        return (
            cq.Workplane(plane)
            .polyline([(-m, z0), (-u, e), (-w, z), (w, z), (u, e), (m, z0)])
            .close()
            .extrude(120, both=True)
            .val()
            .Solids()[0]
        )

    a = clipped("XZ", x, SHOULDER, DRAFT_X, vx)
    b = clipped("YZ", y, KNEE, DRAFT_Y, vy)
    body = a.intersect(b).clean().Solids()[0]
    fil = BRepFilletAPI_MakeFillet(body.wrapped)
    for edge in body.Edges():
        p = edge.Center()
        if abs(p.z - z0) < 0.001:
            continue
        if abs(abs(p.y) + (p.z - FRONT) * vy - y) < 0.001:
            r = (UP_IR if inner else UP_R) if abs(p.x) < 0.001 else (3.76 if inner else 4.0)
        elif abs(abs(p.x) + (p.z - FRONT) * vx - x) < 0.001:
            r = INNER_TIP if inner else TIP_R
        elif abs(p.z - z) < 0.001:
            r = (
                (UP_ICROWN if inner else UP_CROWN)
                if abs(p.x) < 0.001
                else (INNER_REAR if inner else REAR_R)
            )
        else:
            r = CORNER_R
        fil.Add(r - d, edge.wrapped)
    fil.Build()
    assert fil.IsDone()
    return cleaned(cq.Shape.cast(fil.Shape()))


def lens_pocket():
    # Straight walls at the glass, independent of the steeper taper behind it.
    a, b = (u / 2 + LENS_GAP for u in GLASS)
    return box(-a, a, -b, b, FRONT - 1.5, LENS_DEPTH, LENS_R)


def basic():
    out = panel_section()
    inside = panel_section(True)
    # The rear screw towers land on metal. Never draw glass into a lip.
    posts = [(x, y) for x in POST_X for y in POST_Y]
    # Keep the upper right tower clear of the offset USB board.
    towers = [cyl(5.35 if x > 0 and y > 0 else BOSS_R, CROWN, x, y, POST_Z) for x, y in posts]
    void = inside.cut(*towers)
    body = out.cut(void, lens_pocket())
    body = fillet(body, 0.65, lambda p, e: abs(p.z - FRONT) < 1e-4)
    holes = [cyl(BORE_R, LAND + 2, x, y, POST_Z - 1) for x, y in posts]
    holes.extend(cyl(WELL_R, CROWN, x, y, POST_Z + LAND) for x, y in posts)
    return cleaned(body.cut(*holes))


def vents(s):
    # Thicken only the inside of each bank. The upper return follows the
    # rounded shoulder without changing the outer profile.
    skin = panel_section()
    returns = [
        box(-32.5, 32.5, low, high, CROWN - VENT_DEPTH, 37.0, 1.75).intersect(skin)
        for low, high in ((-23.0, 1.3), (4.9, 29.05))
    ]
    body = s.fuse(*returns).clean()

    # Each 30 x 3 mm passage slopes down 45 degrees toward the exterior.
    # The paired slots leave a continuous 2 mm web along the centerline.
    cutters = []
    for y in VENT_ROWS:
        for x in (-16.0, 16.0):
            plane = cq.Plane(origin=(x, y, CROWN), xDir=(1, 0, 0), normal=(0, -1, 1))
            cutters.append(cq.Workplane(plane).slot2D(30, 3).extrude(14, both=True).val())
    return cleaned(body.cut(*cutters))


def keyway(top):
    # The outer face is the clamping datum. Put the entire X allowance on
    # the opposite face so fastening never pulls a foot across the shelf.
    return box(
        KEY_START - 2 * PLAY,
        KEY_END,
        BASE_Y - 1,
        top,
        FOOT_Z - 5.5 - PLAY,
        FOOT_Z + 5.5 + PLAY,
        1.8,
        "Y",
    )


def ease_entry(part):
    return fillet(
        part,
        0.70,
        lambda v, e: abs(v.y - BASE_Y) < 0.001 and 35.0 < abs(v.x) < 58.0 and 3.0 < v.z < 15.3,
    )


def feet_socket():
    outside = box(32.4, 60.5, BASE_Y, -35.1, FOOT_Z - 8.25, FOOT_Z + 8.25, 2.9, "Y")
    outside = fillet(outside, 0.55, lambda p, e: abs(p.y - BASE_Y) < 0.01)

    # Follow the raked lower wall so the entire socket supports the load.
    # End within the wall at all Z depths, clear of the lens and panel.
    def end(z):
        return -Y + UP * (z - FRONT) + 0.55

    trim = (
        cq.Workplane("YZ")
        .polyline([(end(-1), -1), (end(20), 20), (-32, 20), (-32, -1)])
        .close()
        .extrude(64)
        .val()
    )
    outside = outside.cut(trim)
    cavity = keyway(-38.18)
    # The small keeper closes the nut trap once both parts are seated.
    keeper = box(
        NUT_CENTER - 1.55,
        NUT_CENTER + 1.55,
        -40.55,
        -37.9,
        FOOT_Z - 2.2,
        FOOT_Z + 2.2,
        0.65,
        "Y",
    )
    return cleaned(ease_entry(outside.cut(cavity)).fuse(keeper).cut(along_x(1.88, 55, 64)))


def sockets_and_ports(s):
    # Overlap the sloped shell all the way to the back edge of the apron.
    apron = box(-35.65, 35.65, -42.25, -31.55, -0.45, 30.8, 3.2, "Y")
    apron = fillet(apron, 1.25, lambda p, e: abs(p.y + 42.25) < 0.001)
    apron = apron.cut(box(-40.0, 40.0, -36.55, -30.0, -2.0, 12.3))
    apron = apron.cut(box(-40.0, 40.0, -33.5, -30.0, 12.0, 25.5))
    # Taper under the bridge, leaving room for the curved dash.
    ramp = (
        cq.Workplane("YZ")
        .polyline(
            [
                (-42.25, 10.0),
                (-42.25, 18.3),
                (-40.2, 25.35),
                (-38.0, 30.0),
                (-38, 38),
                (-56, 38),
                (-56, 10.0),
            ]
        )
        .close()
        .extrude(39, both=True)
        .edges("|X")
        .fillet(2.0)
        .val()
    )
    apron = cleaned(apron.cut(ramp))
    assembly = s.fuse(apron, *pair(feet_socket()))
    # Tip the preconnected HDMI bridge into the blind pocket through the front.
    mouth = box(-14.55, 9.1, -36.45, -30.0, 2.0, 10.0)
    hdmi = box(-14.55, 9.1, -38.50, -30.0, 7.8, 25.85, 0.95, "X")
    # Only the USB-C overmold needs a straight path through the floor.
    entry = box(POWER_X - 8.25, POWER_X + 7.85, -55.0, -30.0, 15.60, 26.05, 1.6, "Y")
    return cleaned(assembly.cut(hdmi, entry, mouth))


def shades(s):
    # Leave room for the Pi ports and pin header to swing past the upper shade.
    ledges = [
        box(-38.0, 31.6, 31.9, 34.95, 19.4, 21.1, 0.75, "Y"),
        box(-38.0, -31.35, -35.65, -31.9, 12.9, 14.6, 0.75, "Y"),
        box(11.4, 62.0, -35.65, -31.9, 12.9, 14.6, 0.75, "Y"),
    ]
    return cleaned(s.fuse(*ledges))


def housing():
    return vents(shades(sockets_and_ports(basic())))
