"""One actual-size sheet with a face and the four matching sections."""

import cv2
import numpy as np
import shapely as sp
from layout import DEFAULT, HALF_HEIGHT, ROOT, WIDTH
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from ribs import CARD, RIBS, TABS, out, pose, tabbed
from shapely.affinity import rotate, translate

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


def line(x, y, x2, y2, weight):
    pdf.setLineWidth(weight)
    pdf.line(x, y, x2, y2)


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
    x, y = CENTER - WIDTH / 2, base + 95
    box(x, y, WIDTH, HEIGHT, 4, weight=0.19)
    for tag, (station, _) in RIBS.items():
        d = pose["stations"][station]
        for lo, hi in TABS:
            box(
                CENTER + d - CARD / 2,
                y + lo - 0.2,
                CARD,
                hi - lo + 0.4,
            )
        for edge, sign in [(y, 1), (y + HEIGHT, -1)]:
            label(
                CENTER + d,
                edge + (3.7 if sign == 1 else -5.6),
                tag,
                7.1,
                True,
                "center",
            )
    label(x + 5, y + HEIGHT - 5.5, f"EX30   {DEFAULT}°", 7.2, True)
    left, bottom = CENTER - 95.54, y + HEIGHT / 2 - 30.2
    for i in (0, 1):
        for j in (0, 1):
            a, b = left + 191.08 * i, bottom + 60.4 * j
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
            (left + (u + 0.5) * 191.08 / 1280, bottom + (399.5 - v) * 60.4 / 400)
            for u, v in q
        ]
        path(pts, 0.12)
    return y


pdf = canvas.Canvas(
    str(out / "EX30-cardboard.pdf"), pagesize=PAPER, pageCompression=1, invariant=1
)
pdf.setTitle(f"EX30  /  {DEFAULT}°  /  Actual size")
pdf.setAuthor("EX30 Driver Display")
left = (W - 236) / 2
base = (H - 172) / 2
pieces = []


def place(tag, x, y):
    shape = rotate(tabbed(tag), 90, origin=(0, 0))
    tx, ty = left + x - shape.bounds[0], base + y - shape.bounds[1]
    poly = translate(shape, tx, ty)
    assert poly.is_valid
    pieces.append(poly)
    pdf.saveState()
    pdf.translate(tx, ty)
    pdf.rotate(90)
    path(list(tabbed(tag).exterior.coords)[:-1], 0.19)
    line(CARD, 0, 5, 0, 0.20)
    rotate_label(8.2, 6.8, -90, "Base", size=6.6)
    pdf.restoreState()
    label(tx - 38, ty + 21, tag, 16, True, "center")
    label(tx - 38, ty + 15.5, RIBS[tag][1], 8.4, False, "center")


pdf.scale(mm, mm)
pdf.setLineJoin(1)
pdf.setFillGray(36 / 255)
pdf.setStrokeGray(36 / 255)
y = face()
pieces.append(sp.box(CENTER - WIDTH / 2, y, CENTER + WIDTH / 2, y + HEIGHT))
place("L", 3, 47)
place("C", 131, 47)
place("R", 3, 0)
place("P", 131, 0)
line(15, 58, 15, 158, 0.16)
for h in (58, 158):
    line(13.5, h, 16.5, h, 0.16)
rotate_label(13.7, 108, 90, "100 mm  /  100%", size=7.2)

bounds = sp.union_all(pieces).bounds
spacing = min(p.distance(q) for i, p in enumerate(pieces) for q in pieces[:i])
assert spacing > 1
assert bounds[2] - bounds[0] < 236 and bounds[3] - bounds[1] < 172
print(
    "Footprint in mm",
    np.round(np.subtract(bounds[2:], bounds[:2]), 3),
    "minimum space",
    round(spacing, 2),
)
pdf.save()
