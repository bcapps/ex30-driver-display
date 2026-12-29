"""Two 1:1 sheets with one shared face and three interchangeable sets of ribs."""

import cv2
import numpy as np
import shapely as sp
from layout import DEFAULT, HALF_HEIGHT, ROOT, WIDTH
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from ribs import TABS, out, pointer
from ribs import tabbed as form
from shapely.affinity import rotate, translate

cuts = [
    ("L", -46.5, "Left foot", "D"),
    ("C", 0, "Center", "C"),
    ("P", 21.4, "Cable", "P"),
    ("T", 32.56, "Dash corner", "T"),
    ("R", 46.5, "Right foot", "E"),
]
PAPER = landscape(letter)
CENTER = PAPER[0] / (2 * mm)
HEIGHT = 2 * HALF_HEIGHT
W, H = PAPER[0] / mm, PAPER[1] / mm


def label(x, y, text, size, bold=False, align="left"):
    font = "Helvetica-Bold" if bold else "Helvetica"
    width = stringWidth(text, font, size) / mm
    left = x - width / 2 if align == "center" else x
    assert left >= 8 and left + width <= 2 * CENTER - 8, (text, left, width)
    pdf.setFont(font, size / mm)
    pdf.drawString(left, y, text)


def rotate_label(x, y, rotation, text, size):
    pdf.saveState()
    pdf.translate(x, y)
    pdf.rotate(rotation)
    pdf.translate(-CENTER, 0)
    label(CENTER, 0, text, size, align="center")
    pdf.restoreState()


def line(x, y, x2, y2, weight, dotted=False):
    pdf.setLineWidth(weight)
    if dotted:
        pdf.setDash(1.2, 0.8)
    pdf.line(x, y, x2, y2)
    pdf.setDash()


def path(points, weight):
    p = pdf.beginPath()
    p.moveTo(*points[0])
    for pt in points[1:]:
        p.lineTo(*pt)
    p.close()
    pdf.setLineWidth(weight)
    pdf.drawPath(p)


def box(x, y, w, h, r=0, weight=0.14):
    pdf.setLineWidth(weight)
    pdf.roundRect(x, y, w, h, r)


# Trace the actual pixel boundaries. The largest characters stay hollow.
def face():
    x, y = CENTER - WIDTH / 2, 120.3
    box(x, y, WIDTH, HEIGHT, 4, weight=0.19)
    for tag, d, _, _ in cuts:
        for lo, hi in TABS:
            box(
                CENTER + d - 0.3,
                y + lo - 0.2,
                0.6,
                hi - lo + 0.4,
            )
        for base, sign in [(y, 1), (y + HEIGHT, -1)]:
            label(
                CENTER + d,
                base + (3.7 if sign == 1 else -5.6),
                tag,
                7.1,
                True,
                "center",
            )
    label(x + 5, y + HEIGHT - 5.5, "EX30", 7.2, True)
    label(
        CENTER,
        y - 3.6,
        "Cut 10 narrow slots. Insert matching tabs from the back. Trim tips flush.",
        8,
        False,
        "center",
    )
    left, base = CENTER - 95.54, y + HEIGHT / 2 - 30.2
    for i in (0, 1):
        for j in (0, 1):
            a, b = left + 191.08 * i, base + 60.4 * j
            line(a, b, a + (1 - 2 * i) * 2, b, 0.14)
            line(a, b, a, b + (1 - 2 * j) * 2, 0.14)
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
        path(pts, 0.12)
    return y


variants = {"10": "10°", "10-high": "10° +1 mm", "8": "8°"}
tags = {k: (t, n) for t, _, n, k in cuts}
pdf = canvas.Canvas(
    str(out / "EX30-cardboard.pdf"), pagesize=PAPER, pageCompression=1, invariant=1
)
pdf.setTitle("EX30  /  10° +1 mm, 10°, 8°  /  Actual size")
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
    path(list(form(option, key).exterior.coords)[:-1], 0.19)
    if key == "C":
        a, z = pointer(option)[1]
        line(*a, *z, 0.16, True)
        rotate_label(21.7, 4.3, -turn, "Dash lip", size=6.6)
    line(0.6, 0, 5, 0, 0.20)
    rotate_label(8.2, 3.9, 180 if turn in [180, 90] else 0, "Base", size=6.6)
    pdf.translate(21, 38.5)
    pdf.rotate(-turn)
    pdf.translate(-CENTER, 0)
    label(CENTER, 3.9, tag, 16, True, "center")
    label(CENTER, -1.1, name, 8.4, False, "center")
    label(CENTER, -6.2, variants[option], 8.4, True, "center")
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
    pdf.scale(mm, mm)
    pdf.setLineJoin(1)
    pdf.setFillGray(36 / 255)
    pdf.setStrokeGray(36 / 255)
    if page == 1:
        y = face()
        pieces.append(sp.box(CENTER - WIDTH / 2, y, CENTER + WIDTH / 2, y + HEIGHT))
        pair(DEFAULT, "D", "E", 3)
        pair(DEFAULT, "P", "T", 44.4)
        place(DEFAULT, "C", 0, 195.55, 4.9)
        line(15, 58, 15, 158, 0.16)
        for h in (58, 158):
            line(13.5, h, 16.5, h, 0.16)
        rotate_label(13.7, 108, 90, "100 mm  /  100%", size=7.2)
    else:
        for option, offset in [("10", 82.8), ("8", 0)]:
            pair(option, "D", "E", offset)
            pair(option, "P", "T", offset + 41.4)
        place("8", "C", 180, 195.55, 0)
        p = form("10", "C").bounds
        place("10", "C", 0, 195.55, 171.7 - (p[3] - p[1]))
    finish()
pdf.save()
