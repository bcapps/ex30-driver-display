"""Draw the 1:1 mock-up in the selected scan frame. All coordinates in mm."""

import json
from math import cos, radians, sin

from layout import BACK, HALF_HEIGHT, LOWER_X, LOWER_Z, ROOT, WIDTH
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

PAPER = landscape(letter)
CENTER = PAPER[0] / (2 * mm)
H = HALF_HEIGHT * 2
CARD = 0.6
CO, SI = cos(radians(BACK)), sin(radians(BACK))
INK = "#112A40"
GRAY = "#4A6474"
COOL = "#006D67"
SKY = "#155EA2"
COPPER = "#9A430E"
LIGHT = "#EAF2F4"
MINT = "#D3F0E8"
WHITE = "#FFFFFF"
ANGLE = "#D26813"
SECTIONS = json.loads((ROOT / "viewer/assets/3deg.json").read_text())
# Seen from the windshield side. Left / right names always refer to the driver's seat.
CUTS = [
    ("T", 58, "Corner", "T"),
    ("R", 46.5, "Right foot", "E"),
    ("P", 21.4, "Cable", "P"),
    ("C", 0, "Center", "C"),
    ("L", -46.5, "Left foot", "D"),
]
OUT = ROOT / "EX30-cardboard.pdf"


def label(x, y, text, size=9, bold=False, color=INK, align="left", limit=None):
    font = "Helvetica-Bold" if bold else "Helvetica"
    width = stringWidth(text, font, size) / mm
    if limit:
        assert width <= limit, (text, width, limit)
    left = x - {"left": 0, "center": width / 2, "right": width}[align]
    assert left >= 8 and left + width <= 2 * CENTER - 8, (text, left, width)
    pdf.setFont(font, size / mm)
    pdf.setFillColor(HexColor(color))
    pdf.drawString(left, y, text)


def line(x, y, x2, y2, color=INK, weight=0.22, dotted=False):
    pdf.setStrokeColor(HexColor(color))
    pdf.setLineWidth(weight)
    if dotted:
        pdf.setDash(1.2, 0.8)
    pdf.line(x, y, x2, y2)
    pdf.setDash()


def path(points, stroke=INK, weight=0.26, fill=None, close=False):
    p = pdf.beginPath()
    p.moveTo(*points[0])
    for pt in points[1:]:
        p.lineTo(*pt)
    if close:
        p.close()
    pdf.setLineWidth(weight)
    pdf.setStrokeColor(HexColor(stroke))
    if fill:
        pdf.setFillColor(HexColor(fill))
    pdf.drawPath(p, stroke=1, fill=int(bool(fill)))


def box(x, y, w, h, r=0, fill=None, stroke=INK, weight=0.24):
    pdf.setLineWidth(weight)
    pdf.setStrokeColor(HexColor(stroke))
    if fill:
        pdf.setFillColor(HexColor(fill))
    pdf.roundRect(x, y, w, h, r, stroke=1, fill=int(bool(fill)))


def rotate_label(x, y, rotation, text, **kwargs):
    pdf.saveState()
    pdf.translate(x, y)
    pdf.rotate(rotation)
    # Put the label's local midpoint in the middle of a virtual page.
    pdf.translate(-CENTER, 0)
    label(CENTER, 0, text, align="center", **kwargs)
    pdf.restoreState()


def page(n, title, detail):
    pdf.scale(mm, mm)
    pdf.setLineJoin(1)
    label(14, 197, title, 18, True)
    label(265, 198, f"EX30   /   3° BACK     {n} OF 4", 9, True, COOL, "right")
    label(14, 190, detail, 9.5, False, GRAY, limit=251)
    line(14, 186.7, 265, 186.7, "#BCD0D5")
    for i in range(11):
        x = 14 + i * 10
        line(x, 14, x, 14 + (2.4 if i % 5 == 0 else 1), INK, 0.18)
    line(14, 14, 114, 14)
    label(118, 13.5, "100 mm", 8, True)
    label(
        265,
        13.5,
        "1:1   /   US Letter landscape   /   Actual size, 100%   /   No scaling",
        8.2,
        True,
        GRAY,
        "right",
    )
    line(13, 76, 13, 126)
    for y in range(76, 127, 10):
        line(13, y, 15.2, y)
    rotate_label(11.5, 101, 90, "50 mm", size=7.5, bold=True)


def face():
    page(
        1,
        "Make the face",
        "Check both rulers before cutting. Glue A and B to opposite sides of thin card. Keep both top edges together. Aim for 0.6 mm total thickness.",
    )
    x = CENTER - WIDTH / 2
    for y, name, side in [(107.2, "A", "FRONT"), (25, "B", "BACK")]:
        front = name == "A"
        box(x, y, WIDTH, H, 4, "#1E2F40" if front else "#FAFCFD")
        rotate_label(26, y + H / 2, 90, name + "    /    " + side, size=10, bold=True, color=COOL)
        rotate_label(
            255.5,
            y + H / 2,
            -90,
            "214.47 x 76.24 mm" if front else "Flip left to right",
            size=9,
            bold=True,
            color=GRAY,
        )
        if front:
            pdf.drawImage(
                str(ROOT / "viewer/frames/park.png"),
                CENTER - 95.54,
                y + HALF_HEIGHT - 30.2,
                191.08,
                60.4,
            )
            for edge in (y, y + H - 3):
                line(CENTER, edge, CENTER, edge + 3, WHITE, 0.25)
        else:
            for tag, offset, name, _ in CUTS:
                at = CENTER - offset
                line(at, y, at, y + H, SKY, 0.32)
                for z in (y, y + H):
                    line(at - 1.7, z, at + 1.7, z, SKY, 0.55)
                label(at + 1.5, y + H - 5, tag, 9, True, SKY)
                label(at + 1.5, y + 2, tag, 9, True, SKY)
                rotate_label(at + 3.4, y + H / 2, 90, name, size=8, bold=True, color=SKY)
            label(x + 6, y + H - 8, "TOP", 9, True, COOL)
            label(x + 6, y + H - 14, "Driver's right", 8, False, GRAY)
            label(x + 6, y + 7, "BOTTOM", 8, True, COOL)
            label(x + WIDTH - 6, y + H - 8, "TOP", 9, True, COOL, "right")
            label(x + WIDTH - 6, y + H - 14, "Driver's left", 8, False, GRAY, "right")
            label(x + WIDTH - 6, y + 7, "BOTTOM", 8, True, COOL, "right")
            label(CENTER + 26, y + 48, "BACK", 12, True, INK, "center")
            for j, t in enumerate(
                [
                    "Stand each rib on its line.",
                    "Line up the bottom ticks.",
                    "Tape at a right angle.",
                ]
            ):
                label(CENTER + 26, y + 40 - 5 * j, t, 8, False, GRAY, "center", 38)
            line(CENTER - 46.5, y + 12, CENTER + 46.5, y + 12, COOL, 0.18, True)
            label(CENTER + 26, y + 14, "93 mm between feet", 7.6, True, COOL, "center", 37)
    label(
        CENTER,
        103.1,
        "TOP OF BACK   /   The printed side faces the windshield.",
        7.8,
        True,
        COOL,
        "center",
    )
    label(
        CENTER,
        20,
        "Cut only the rounded outer borders. Leave the light screen in place. The printed screen is about 1 mm closer to you than the real pixels.",
        8,
        False,
        GRAY,
        "center",
    )
    pdf.showPage()


def side(depth, height):
    """Front rim coordinates to side view, with the driver on the left."""
    return (depth * CO + height * SI, height * CO - depth * SI)


def scan(p):
    return LOWER_X - p[0], p[1] - LOWER_Z


def foot(key):
    outline = SECTIONS[key]["Liner_L" if key == "D" else "Liner_R"][0][:-1]
    # Follow the short, bottom arc between the outer corners of the fitted liner.
    a = min(range(len(outline)), key=lambda i: (outline[i][0], outline[i][1]))
    b = min(range(len(outline)), key=lambda i: (-outline[i][0], outline[i][1]))
    path = outline[a:] + outline[:a]
    i = path.index(outline[b])
    return list(
        map(
            scan,
            min(
                [path[: i + 1], [path[0]] + path[: i - 1 : -1]],
                key=lambda p: sum(z for _, z in p) / len(p),
            ),
        )
    )


def rib(key):
    # Closed silhouette over vent holes, screw wells and internal cavities.
    # Coordinates follow the CAD sections to a practical cutting precision.
    curve = [
        (CARD, 0),
        (CARD, H),
        (23.25, 73.44),
        (33.0, 70.0),
        (35.1, 69.0),
        (37.8, 66.1),
        (39.25, 62.5),
        (39.4, 60.7),
        (39.4, 15.53),
        (38.98, 12.65),
        (37.08, 9.12),
        (34.02, 6.65),
    ]
    if key == "T":
        curve = curve[:2] + [
            (22, 73.76),
            (32.06, 70.36),
            (34.55, 68.85),
            (36.43, 66.79),
            (37.63, 64.32),
            (38.08, 61.47),
            (38.08, 14.77),
            (37.03, 10.46),
            (35.11, 7.88),
            (32.36, 6.02),
        ]
    if key in ("D", "E", "T"):
        curve += [
            (23, 2.73),
            (18.4, 2.04),
            (18.4, -11.35),
            (17.95, -11.88),
            (16.50, -11.88),
            (16.50, -13.58),
            (14.98, -16.48),
        ]
        end = [(5.72, -16.48), (3.4, -13.58), (3.4, -11.88), (1.95, -11.88), (1.9, 0)]
        return [side(*p) for p in curve] + foot(key) + [side(*p) for p in end]
    if key == "C":
        curve += [
            (31.8, 5.76),
            (31.8, -2.88),
            (31.26, -3.91),
            (29.45, -4.13),
            (29.45, 0.37),
            (9.10, 0.37),
            (9.1, -4.13),
            (1.8, -4.13),
            (0.87, -3.72),
            (0.55, -2.88),
        ]
    else:
        curve += [
            (29.45, 4.95),
            (24.85, 4.95),
            (24.85, -2.65),
            (23.88, -3.58),
            (23.45, -3.58),
            (22.92, -7.58),
            (21.79, -10.1),
            (19.54, -13.36),
            (18.76, -15.79),
            (19.38, -31.03),
            (15.89, -31.21),
            (15.16, -17.27),
            (15.66, -13.67),
            (16.8, -11.08),
            (19.29, -7.32),
            (19.95, -3.58),
            (19.41, -3.57),
            (18.61, -2.92),
            (18.55, 3.32),
            (16.6, 3.32),
            (16.6, -4.13),
            (1.6, -4.13),
            (0.59, -3.18),
        ]
    return [side(*p) for p in curve]


def draw_rib(x, y, key):
    poly = [(x + a, y + b) for a, b in rib(key)]
    path(poly, INK, 0.29, "#F4F8F9", True)
    if key in ("D", "E", "T"):
        bottom = foot(key)
        path(
            [(x + a, y + b) for a, b in bottom]
            + [
                (x + 4.85, y + bottom[-1][1] + 3),
                (x + 9, y + bottom[-1][1] - 0.5),
                (x + 14.1, y + bottom[0][1] + 2.4),
            ],
            COOL,
            0.14,
            MINT,
            True,
        )
        path([(x + a, y + b) for a, b in bottom], COOL, 0.46)
    if key == "P":
        for piece in ("Straight_plug", "Drop_lead"):
            path(
                [(x + a, y + b) for a, b in map(scan, SECTIONS[key][piece][0])],
                COPPER,
                0.15,
                "#FFDCB6",
                True,
            )
    a, b = poly[:2]
    line(*a, *b, SKY, 0.5)
    line(*a, a[0] + 3.6, a[1], SKY, 0.38)
    line(x + 6.8, y + 58, x + 10.6, y + 58, SKY, 0.25)
    path([(x + 7.9, y + 58.9), (x + 6.8, y + 58), (x + 7.9, y + 57.1)], SKY, 0.25)
    rotate_label(x + 8.5, y + 33, 90, "TAPE TO BACK OF FACE", size=7.4, bold=True, color=SKY)


def ribs():
    page(
        2,
        "Cut the side profiles",
        "Glue this page to thin card. Cut around each outside edge, including the green and orange tips. Keep the colored guide lines intact.",
    )
    for i, (tag, offset, name, key) in enumerate(CUTS):
        x = 22.5 + 49.5 * i
        y = 93
        core = key in ("D", "E", "C")
        draw_rib(x, y, key)
        label(
            x + 21,
            176,
            "REQUIRED" if core else "OPTIONAL",
            8.3,
            True,
            COOL if core else GRAY,
            "center",
        )
        label(x + 24, y + 45, tag, 24, True, INK, "center")
        label(x + 24, y + 38, name, 9.5, True, INK, "center")
        label(
            x + 24,
            y + 32,
            (
                "On center"
                if offset == 0
                else f"{abs(offset):g} mm " + ("left" if offset < 0 else "right")
            ),
            8,
            False,
            GRAY,
            "center",
            24,
        )
        label(x + 24, y + 20, "TOP ABOVE", 7.2, True, GRAY, "center")
        label(x + 18, y + 12, "Bottom tick", 7.0, True, SKY, "center")
        line(x + 11, y + 12.6, x + 8, y + 12.6, SKY, 0.22)
        line(x + 8, y + 12.6, x + 3.5, y, SKY, 0.22)
    label(22, 38, "Build R, C and L first.", 10.5, True)
    label(
        22,
        32,
        "R and L include the 2 mm liners. The small ledge on C checks the camera gap.",
        8.7,
        False,
        GRAY,
        limit=120,
    )
    label(
        22,
        26.5,
        "The long blue edge meets the card. The short blue tick marks the bottom.",
        8.7,
        False,
        GRAY,
        limit=120,
    )
    label(149, 38, "Add T and P for detail.", 10.5, True)
    label(
        149,
        32,
        "T traces the tight right corner. P shows the flexible cable outline.",
        8.7,
        False,
        GRAY,
        limit=116,
    )
    label(
        149,
        26.5,
        "Use low-tack tape on the card only. Leave the real cable out.",
        8.7,
        False,
        GRAY,
        limit=116,
    )
    pdf.showPage()


def traces(x, y, key, span):
    pdf.saveState()
    clip = pdf.beginPath()
    clip.rect(x + span[0], y - 51, span[1] - span[0], 86)
    pdf.clipPath(clip, stroke=0, fill=0)
    for kind in ("dash", "camera"):
        for curve in SECTIONS[key][kind]:
            if kind == "camera" and max(p[1] for p in curve) < 15:
                continue
            path([(x + a, y + b) for a, b in map(scan, curve)], "#617884", 0.4)
    pdf.restoreState()


def overlay(x, y, key):
    traces(x, y, key, (-42, 105))
    line(x, y, x, y + H + 2, GRAY, 0.2, True)
    draw_rib(x, y, key)
    path([(x, y), (x + H * SI, y + H * CO)], INK, 0.23)
    line(x + H * SI, y + H * CO, x + H * SI, y + 82, ANGLE, 0.2)
    line(x, y + 77, x, y + 82, ANGLE, 0.2)
    line(x, y + 81, x + H * SI, y + 81, ANGLE, 0.32)
    label(x + 6, y + 80, "4.0 mm", 8, True, COPPER)
    label(x + 24, y + 39, "R", 16, True, INK, "center")
    label(x + 24, y + 33, "Right foot", 8.4, True, INK, "center")
    label(x + 24, y + 28, "1:1", 8.4, True, GRAY, "center")
    label(x - 24, y + 34, "Driver", 9, True, GRAY, "center")
    label(x + 73, y + 34, "Windshield", 9, True, GRAY, "center")
    label(x - 22, y + 5, "Camera", 8, True, GRAY, "center")
    label(x - 22, y + 0.5, "cover", 8, True, GRAY, "center")
    label(x + 71, y - 10, "Dashboard", 8, True, GRAY, "center")
    line(x + 16, y - 33, x + 45, y - 33, COOL, 0.22)
    line(x + 16, y - 33, x + 9.5, y - 40.5, COOL, 0.22)
    label(x + 47, y - 34, "Liner contact", 8.2, True, COOL)
    line(x + 23.35, y - 15, x + 48, y - 23, GRAY, 0.17, True)
    label(x + 49, y - 24, "Lip height at center", 8, False, GRAY)
    line(x - 8, y, x - 8, y - 15, SKY, 0.18)
    line(x - 10, y, x, y, SKY, 0.18)
    line(x - 10, y - 15, x + 24, y - 15, SKY, 0.18, True)
    label(x - 10, y - 8.4, "15 mm", 7, True, SKY, "right")


def instructions():
    page(
        3,
        "Check the fit",
        "Lay the right rib on the full-size outline before taping it to the face. Align the blue edge and bottom tick. The green tip should meet the gray line.",
    )
    overlay(60.5, 98, "E")
    line(171, 42, 171, 180, "#BCD0D5")
    for j, (title, lines) in enumerate(
        [
            (
                "1   Assemble on a table",
                [
                    "Flip the panel left to right so B faces up. Stand",
                    "each rib on its matching line with the long blue",
                    "edge against B. Align the tick with the bottom,",
                    "then tape square on both sides.",
                ],
            ),
            (
                "2   Check the angle",
                [
                    "Look along the side. The top should sit 4 mm",
                    "closer to the windshield than the lower edge.",
                    "The 3° angle is relative to scan vertical. A sloped",
                    "dashboard or driveway can mislead a level.",
                ],
            ),
            (
                "3   Compare the two gaps",
                [
                    "Align the white ticks with the cover center.",
                    "Look for 3 mm from C to the cover and from T",
                    "to the dash. If a rib rocks or a gap closes,",
                    "record where. Never force the mock-up in.",
                ],
            ),
            (
                "4   Check the view",
                [
                    "With the car parked and off, have a helper hold",
                    "the card clear of the controls and camera lens.",
                    "From your seat, check PARK, the speed and the",
                    "range with each eye. Remove it before driving.",
                ],
            ),
        ]
    ):
        y = 174 - 34.5 * j
        label(178, y, title, 11, True)
        for i, t in enumerate(lines):
            label(178, y - 6 - i * 4.6, t, 9.2, False, GRAY, limit=88)
    label(15, 36, "Bench mock-up only", 10.5, True, COPPER)
    label(
        15,
        30.2,
        "Keep the dashboard clear. Do not attach anything to the vehicle, route wires or move the wheel with the mock-up in place.",
        9,
        False,
        INK,
        limit=248,
    )
    label(
        15,
        25,
        "A visual fit cannot verify retention, steering travel, airbag clearance or driver monitoring. The scan represents one steering position.",
        9,
        False,
        INK,
        limit=248,
    )
    pdf.showPage()


def pointer(x, y):
    a, b = side(CARD, 0)
    top = side(CARD, 19)
    poly = [(a, b), top, (18, top[1]), (18, 0), (LOWER_X, -LOWER_Z), (5, -8), (4.4, b)]
    path([(x + u, y + v) for u, v in poly], COPPER, 0.25, "#FFEDD4", True)
    line(x + a, y + b, x + top[0], y + top[1], SKY, 0.5)
    line(x + a, y + b, x + 4.4, y + b, SKY, 0.45)
    label(x + 10, y + 10, "C", 11, True, COPPER, "center")
    label(x + 10, y + 5, "LIP TIP", 7.4, True, COPPER, "center")
    line(x + 11, y - 2, x + 20, y - 11.6, COPPER, 0.22)
    path([(x + 18.6, y - 11.2), (x + 20, y - 11.6), (x + 19.8, y - 10.2)], COPPER, 0.22)


def registration():
    page(
        4,
        "Locate the lower edge",
        "Optional depth check. This paper pointer shows where the center of the dashboard lip should fall when the feet line up with the scanned cover.",
    )
    x, y = 62, 94
    traces(x, y, "C", (-43, 73))
    path([(x + a, y + b) for a, b in rib("C")], INK, 0.29, "#F4F8F9", True)
    path([(x, y), (x + H * SI, y + H * CO)], INK, 0.26)
    label(x + 22, y + 47, "C", 19, True, INK, "center")
    label(x + 22, y + 40, "Center rib", 9, True, INK, "center")
    label(x + 22, y + 34, "1:1", 8.4, True, GRAY, "center")
    pointer(x, y)
    label(x - 21, y + 31, "Driver", 9, True, GRAY, "center")
    label(x + 57, y + 31, "Windshield", 9, True, GRAY, "center")
    label(x - 23, y + 4, "Camera", 8, True, GRAY, "center")
    label(x - 23, y - 0.8, "cover", 8, True, GRAY, "center")
    label(x + 56, y - 12, "Dash", 8, True, GRAY, "center")
    line(x - 2.66, y - 3.34, x + 0.4, y - 2.9, ANGLE, 0.42)
    line(x - 1.2, y - 3.1, x - 13, y - 11, ANGLE, 0.22)
    label(x - 14, y - 12, "3.1 mm", 8.5, True, COPPER, "right")
    label(x + 47, y - 21, "Center lip", 8.2, True, COPPER)
    line(x + 23.35, y - 15, x + 45, y - 20, COPPER, 0.22)
    line(x, y - 5, x, y - 26, SKY, 0.18, True)
    line(x + LOWER_X, y - 15, x + LOWER_X, y - 26, SKY, 0.18, True)
    line(x, y - 25, x + LOWER_X, y - 25, SKY, 0.24)
    label(x + LOWER_X / 2 + 1.1, y - 30, "23.35 mm", 8, True, SKY, "center")
    line(143, 38, 143, 180, "#BCD0D5")
    label(153, 174, "Cut out the orange pointer", 12, True)
    pointer(157, 144)
    for i, t in enumerate(
        [
            "Use paper so the tip can bend.",
            "Tape it flat to the side of rib C.",
            "Match both blue lines to the edge",
            "and bottom tick as shown on the left.",
        ]
    ):
        label(191, 157 - i * 5.3, t, 9.2, False, GRAY, limit=74)
    label(153, 117, "Sight along the side", 11, True)
    for i, t in enumerate(
        [
            "When the green tips follow the camera cover, the paper point",
            "should line up with the dash lip at the center. The lower rim sits",
            "23.35 mm toward you and 15 mm above that point. Do not push",
            "the pointer into the gap. Remove it after checking.",
        ]
    ):
        label(153, 110 - i * 5.2, t, 9.2, False, GRAY, limit=111)
    label(153, 80, "Compare by eye", 11, True)
    for i, t in enumerate(
        [
            "The narrow end below is 3 mm wide. Cut along its outline and",
            "hold it beside the gaps at C and T. Keep the strip in your hand.",
        ]
    ):
        label(153, 73 - i * 5.2, t, 9.2, False, GRAY, limit=111)
    path(
        [(153, 45), (183, 45), (183, 51), (231, 51), (231, 54), (183, 54), (183, 60), (153, 60)],
        INK,
        0.22,
        LIGHT,
        True,
    )
    label(168, 51.5, "3 mm", 10, True, INK, "center")
    label(15, 32, "If the scan differs", 10.5, True)
    label(
        15,
        25,
        "Record the gap at C, the gap at T, which foot lifts and whether the paper tip is high, low or offset. A square-on side photo with a ruler helps.",
        9,
        False,
        GRAY,
        limit=248,
    )
    pdf.showPage()


def build():
    global pdf
    pdf = canvas.Canvas(str(OUT), pagesize=PAPER, pageCompression=1, invariant=1)
    pdf.setTitle("EX30 driver display | 3 degree cardboard fit test")
    pdf.setAuthor("EX30 Driver Display")
    for draw in (face, ribs, instructions, registration):
        draw()
    pdf.save()
    print(OUT)


if __name__ == "__main__":
    build()
