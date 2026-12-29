"""Two 1:1 sheets with one shared face and three interchangeable sets of ribs."""

import cardboard as c
import cv2
import numpy as np
import shapely as sp
from cardboard import label, line, path, rotate_label
from layout import ROOT
from shapely.affinity import rotate, translate

from ribs import TABS, out, pointer
from ribs import tabbed as form

cuts = [
    ("L", -46.5, "Left foot", "D"),
    ("C", 0, "Center", "C"),
    ("P", 21.4, "Cable", "P"),
    ("T", 32.56, "Dash corner", "T"),
    ("R", 46.5, "Right foot", "E"),
]
ink = "#242424"
W, H = c.PAPER[0] / c.mm, c.PAPER[1] / c.mm


# Trace the actual pixel boundaries. The largest characters stay hollow.
def face():
    x, y = c.CENTER - c.WIDTH / 2, 120.3
    c.box(x, y, c.WIDTH, c.H, 4, stroke=ink, weight=0.19)
    for tag, d, _, _ in cuts:
        for lo, hi in TABS:
            c.box(
                c.CENTER + d - 0.3,
                y + lo - 0.2,
                0.6,
                hi - lo + 0.4,
                stroke=ink,
                weight=0.14,
            )
        for base, sign in [(y, 1), (y + c.H, -1)]:
            label(
                c.CENTER + d,
                base + (3.7 if sign == 1 else -5.6),
                tag,
                7.1,
                True,
                ink,
                "center",
            )
    label(x + 5, y + c.H - 5.5, "EX30", 7.2, True, ink)
    label(
        c.CENTER,
        y - 3.6,
        "Cut 10 narrow slots. Insert matching tabs from the back. Trim tips flush.",
        8,
        False,
        ink,
        "center",
    )
    left, base = c.CENTER - 95.54, y + c.H / 2 - 30.2
    for i in (0, 1):
        for j in (0, 1):
            a, b = left + 191.08 * i, base + 60.4 * j
            line(a, b, a + (1 - 2 * i) * 2, b, ink, 0.14)
            line(a, b, a, b + (1 - 2 * j) * 2, ink, 0.14)
    img = cv2.imread(str(ROOT / "viewer/frames/park.png"), cv2.IMREAD_GRAYSCALE)
    mask = ((img.astype(float) < img[0, 0] - 32) * 255).astype("uint8")
    contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    for cnt in contours:
        if len(cnt) < 3:
            continue
        q = cv2.approxPolyDP(cnt, 0.55, True).reshape(-1, 2)
        if len(q) < 3:
            continue
        pts = [
            (left + (u + 0.5) * 191.08 / 1280, base + (399.5 - v) * 60.4 / 400)
            for u, v in q
        ]
        path(pts, ink, 0.12, None, True)
    return y


variants = {"10": "10°", "10-high": "10° +1 mm", "8": "8°"}
tags = {k: (t, n) for t, _, n, k in cuts}
pdf = c.pdf = c.canvas.Canvas(
    str(out / "EX30-cardboard.pdf"), pagesize=c.PAPER, pageCompression=1, invariant=1
)
pdf.setTitle("EX30  /  10°, 10° +1 mm, 8°  /  Actual size")
pdf.setAuthor("EX30 Driver Display")
left = (W - 236) / 2
base = (H - 172) / 2
pieces = []


def place(option, key, turn, x, y):
    tag, name = tags[key]
    shape = rotate(form(option, key), turn, origin=(0, 0))
    tx, ty = left + x - shape.bounds[0], base + y - shape.bounds[1]
    poly = translate(shape, tx, ty)
    assert poly.is_valid
    pieces.append(poly)
    pdf.saveState()
    pdf.translate(tx, ty)
    pdf.rotate(turn)
    path(list(form(option, key).exterior.coords)[:-1], ink, 0.19, None, True)
    if key == "C":
        a, z = pointer(option)[1]
        line(*a, *z, ink, 0.16, True)
        rotate_label(21.7, 4.3, -turn, "Dash lip", size=6.6, color=ink)
    line(0.6, 0, 5, 0, ink, 0.20)
    rotate_label(8.2, 3.9, 180 if turn in [180, 90] else 0, "Base", size=6.6, color=ink)
    pdf.translate(21, 38.5)
    pdf.rotate(-turn)
    pdf.translate(-c.CENTER, 0)
    label(c.CENTER, 3.9, tag, 16, True, ink, "center")
    label(c.CENTER, -1.1, name, 8.4, False, ink, "center")
    label(c.CENTER, -6.2, variants[option], 8.4, True, ink, "center")
    pdf.restoreState()


def pair(opt, first, second, y):
    place(opt, first, 90, 0, y)
    p = form(opt, second).bounds
    place(opt, second, -90, 194.5 - (p[3] - p[1]), y + 7.1)


def finish():
    b = sp.union_all(pieces).bounds
    distances = [p.distance(q) for i, p in enumerate(pieces) for q in pieces[:i]]
    print(
        "outlines",
        len(pieces),
        "footprint",
        np.round([b[2] - b[0], b[3] - b[1]], 3),
        "minimum space",
        round(min(distances), 2),
    )
    assert min(distances) > 0.9
    assert b[2] - b[0] < 236 and b[3] - b[1] < 172
    pieces.clear()
    pdf.showPage()


for page in (1, 2):
    pdf.scale(c.mm, c.mm)
    pdf.setLineJoin(1)
    if page == 1:
        y = face()
        pieces.append(
            sp.box(c.CENTER - c.WIDTH / 2, y, c.CENTER + c.WIDTH / 2, y + c.H)
        )
        pair("10", "D", "E", 3)
        pair("10", "P", "T", 44.4)
        place("10", "C", 0, 195.55, 4.9)
        line(15, 58, 15, 158, ink, 0.16)
        for h in (58, 158):
            line(13.5, h, 16.5, h, ink, 0.16)
        rotate_label(13.7, 108, 90, "100 mm  /  100%", size=7.2, color=ink)
    else:
        for option, offset in [("10-high", 82.8), ("8", 0)]:
            pair(option, "D", "E", offset)
            pair(option, "P", "T", offset + 41.4)
        place("8", "C", 180, 195.55, 0)
        p = form("10-high", "C").bounds
        place("10-high", "C", 0, 195.55, 171.7 - (p[3] - p[1]))
    finish()
pdf.save()
