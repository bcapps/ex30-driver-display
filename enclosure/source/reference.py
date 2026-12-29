"""Simplified reference hardware for space and assembly checks.
Externally visible details are simplified. Threads are smooth cylinders.
"""

from math import sqrt

import cadquery as cq
from design import (
    FOOT_Z,
    LAND,
    LOCK_Y,
    NUT_CENTER,
    PI_TOP,
    POST_X,
    POST_Y,
    POST_Z,
    POWER_X,
    POWER_Y,
    along_x,
    box,
    cleaned,
    cyl,
    fillet,
)


def combined(items):
    return cq.Compound.makeCompound(list(items))


def tube(r, ri, h, x, y, z):
    return cyl(r, h, x, y, z).cut(cyl(ri, h + 1, x, y, z - 0.5))


def hex_z(x, y, z, af, h):
    return cq.Workplane("XY", origin=(x, y, z)).polygon(6, af * 2 / sqrt(3)).extrude(h).val()


def hex_x(x, y, z, af, h):
    return cq.Workplane("YZ", origin=(x, y, z)).polygon(6, af * 2 / sqrt(3)).extrude(h).val()


def screw(x, y, z, depth=6, dia=2.5, head_d=4.5, head_h=2.5):
    head = cyl(head_d / 2, head_h, x, y, z)
    head = fillet(head, 0.23, lambda p, e: p.z > z + head_h - 0.01)
    top = hex_z(x, y, z + 0.92, 2.0, head_h)
    return cleaned(head.fuse(cyl(dia / 2, depth + 0.05, x, y, z - depth)).cut(top))


def lock_bolt():
    shaft = along_x(1.5, 48.5, 60.6)
    disk = along_x(3.45, 60.5, 61.2)
    head = along_x(2.78, 61.18, 62.15)
    head = fillet(head, 0.87, lambda v, e: v.x > 62.14)
    cavity = hex_x(61.05, LOCK_Y, FOOT_Z, 2.0, 2.0)
    return cleaned(shaft.fuse(disk, head).cut(cavity))


def lock_nut():
    hexagon = hex_x(NUT_CENTER - 1.0, LOCK_Y, FOOT_Z, 5.5, 3.0)
    ring = along_x(2.54, NUT_CENTER - 2.0, NUT_CENTER - 0.95)
    return cleaned(hexagon.fuse(ring).cut(along_x(1.51, 49, 56)))


def chip(x, y, w, d, h, base):
    return box(x - w / 2, x + w / 2, y - d / 2, y + d / 2, base, base + h, 0.38)


def sink(x, y, w, d, h, n, floor):
    fins = [chip(x, y, w, d, 1, floor)]
    for j in range(n):
        xx = x - w / 2 + 0.5 + (w - 1) * j / (n - 1)
        fins.append(box(xx - 0.45, xx + 0.45, y - d / 2, y + d / 2, floor + 0.98, floor + h))
    return fins[0].fuse(*fins[1:]).clean()


# Approximate footprints registered to the four Pi screw centres in the photo.
# X, Y, width, height, package thickness, fins, sink thickness
SINKS = [
    (-4.6, 8.0, 16.0, 16.0, 1.90, 7, 6.0),
    (12.5, 6.5, 10.0, 14.0, 1.90, 5, 6.0),
    (28.0, -2.5, 6.5, 8.0, 1.65, 4, 5.0),
]


def display():
    # Body and rear control board with the unused mounting bosses.
    pi_posts = [(-29.1, 26.5), (28.9, 26.5), (-29.1, -22.7), (29.1, -22.7)]
    points = [(x, y) for x in POST_X for y in POST_Y]
    pi = PI_TOP
    pins = [(x - 24.22, 26.4 + y) for x in [i * 2.54 for i in range(20)] for y in [-1.27, 1.27]]
    jack = box(16.75, 23.25, -26.4, -13.4, pi, pi + 5.8, 0.42)
    jack = jack.fuse(cyl(2.85, 2.0, 20, -28.2, pi + 2.9, (0, 1, 0))).cut(
        cyl(1.76, 8, 20, -29, pi + 2.9, (0, 1, 0))
    )
    spacers = [
        hex_z(x, y, 14.0, 4.65, pi - 1.6 - 14.0).cut(cyl(1.25, 8, x, y, 13)) for x, y in pi_posts
    ]
    cap = [screw(x, y, pi, 3.0, 2.45, 4.0, 1.5) for x, y in pi_posts]
    board = box(-32.6, 52.4, -26.2, 29.8, pi - 1.6, pi, 3.0).cut(
        *[cyl(1.4, 3, x, y, pi - 2) for x, y in pi_posts]
    )
    outs = [box(34.0, 55.4, 11.65, 27.35, pi, pi + 13.5, 0.5, "X")]
    for yy in [0.8, -17.2]:
        outs.append(box(38.2, 55.4, yy - 6.5, yy + 6.5, pi, pi + 16.0, 0.4, "X"))
    boxes = [box(55.405, 55.44, 12.9, 26.2, pi + 1.0, pi + 11.0, 0.55, "X")]
    for yy in [0.8, -17.2]:
        for z in (pi + 1.7, pi + 9.3):
            boxes.append(box(55.404, 55.445, yy - 5.7, yy + 5.7, z, z + 4.9, 0.4, "X"))
    ports = [box(POWER_X - 4.6, POWER_X + 4.6, POWER_Y, -20, pi, pi + 3.4, 1.45, "Y")]
    for x in [-6.6, 6.9]:
        ports.append(box(x - 3.6, x + 3.6, -27.7, -21.0, pi, pi + 3.1, 0.42, "Y"))
    plates = [
        box(-8.1, 5.9, -27.7, -16.7, 10, 16, 0.3),
        box(-24.9, -18.3, -25.89, -20.89, 10, 12.5, 0.38),
        box(51.29, 56.29, 17.1, 23.7, 10, 12.5, 0.4),
    ]
    chips = [chip(x, y, w, h, d, pi) for x, y, w, h, d, n, z in SINKS]
    sinks = [sink(x, y, w, h, z, n, pi + d) for x, y, w, h, d, n, z in SINKS]
    chips.extend(
        [
            chip(28.0, 16.0, 6.0, 6.0, 1.6, pi),
            chip(-24, 12, 13, 10, 1.8, pi),
            chip(8, -11, 8, 6, 1.8, pi),
            jack,
        ]
    )
    chips.extend(
        [
            box(-31.2, -28.8, -6, 17, pi, pi + 5.6, 0.3),
            box(11.8, 14.4, -25.0, -3.0, pi, pi + 5.6, 0.3),
        ]
    )
    return {
        "Lens": box(-104, 104, -34.9, 34.9, 0.0, 1.2),
        "Pixels": box(-95.54, 95.54, -30.2, 30.2, -0.012, 0.0),
        "Frame": box(-103, 102.683, -34.0, 34.0, 1.2, 7.8, 0.55),
        "LCD_board": box(-48.9, 72.8, -33.5, 33.5, 7.8, 10, 0.8),
        "Flex": combined(
            [
                box(-103.0, -48.9, -6.0, 21.0, 7.8, 10, 0.4),
                box(-103.0, -86.5, -27.0, -14.0, 7.8, 10, 0.6),
            ]
        ),
        "Backplate": combined(
            plates
            + [
                box(36.2, 41.2, -32.8, -27.8, 10.0, 11.5, 0.6),
                box(50.7, 55.7, -32.8, -27.8, 10.0, 11.5, 0.6),
            ]
        ),
        "Bushings": combined([tube(2.75, 1.28, 4, x, y, 10) for x, y in points + pi_posts]),
        "Standoffs": combined(spacers),
        "Pi4B": board,
        "Pi_caps": combined(cap),
        "Pi_ports": combined(ports + outs),
        "Sockets": combined(boxes),
        "Components": combined(chips),
        "MicroSD": box(-35.4, -21, -4.6, 6.4, pi - 4.0, pi - 1.65, 0.55),
        "Heatsinks": combined(sinks),
        "Head_strip": box(-25.5, 25.5, 23.9, 28.9, pi, pi + 2.55, 0.25),
        "Header": combined(
            [box(x - 0.305, x + 0.305, y - 0.305, y + 0.305, pi + 2.55, pi + 8.75) for x, y in pins]
        ),
        "HDMI_C": box(-13.5, 7.4, -37.75, -36.1, 10.6, 25.1, 0.55, "Y"),
        "HDMI_plugs": combined(
            [
                box(-8.3, 6.1, -36.1, -27.7, 10.35, 16.55, 0.42, "Y"),
                box(-10.3, -2.9, -36.1, -27.7, pi - 0.18, pi + 3.5, 0.32, "Y"),
            ]
        ),
        "USB_C": box(61.5, 63.1, -6.3, 25.2, 10.4, 29.4, 1.0, "X"),
        "USB_plugs": combined(
            [
                box(55.45, 61.5, -5.32, 6.92, pi + 1.25, pi + 6.95, 0.45, "X"),
                box(56.29, 61.5, 16.3, 24.5, 10.0, 13.0, 0.35, "X"),
            ]
        ),
    }


def case_fixings():
    p = [(x, y) for x in POST_X for y in POST_Y]
    bearing = POST_Z + LAND
    return {
        "M25_screws": combined([screw(x, y, bearing + 0.5) for x, y in p]),
        "Washers": combined([tube(3.0, 1.35, 0.5, x, y, bearing) for x, y in p]),
    }
