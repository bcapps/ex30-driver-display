"""Draw the selected cardboard sections from the back and in profile."""

from html import escape
from math import cos, radians, sin

from layout import DEFAULT, HALF_HEIGHT, WIDTH
from ribs import RIBS, TABS, geometry, out, pose
from shapely.affinity import rotate

W, H = 1160, 660
doc = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><title>EX30 display | Cardboard assembly</title><rect width="1160" height="660" fill="#f5f7f8"/>'
]
ink, sub, green = "#102e40", "#405968", "#006b62"


def label(x, y, value, size=16, color=ink, bold=False, align="start"):
    doc.append(
        f'<text x="{x}" y="{y}" font-family="Helvetica,Arial,sans-serif" font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}" text-anchor="{align}">{escape(value)}</text>'
    )


def rect(x, y, w, h, r=0, fill="none", edge="#ccd8dc", weight=1.25):
    doc.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{edge}" stroke-width="{weight}"/>'
    )


def line(pts, stroke=ink, w=1.4, fill="none", closed=False):
    ls = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in pts) + ("Z" if closed else "")
    doc.append(
        f'<path d="{ls}" stroke="{stroke}" stroke-width="{w}" fill="{fill}" stroke-linejoin="round" stroke-linecap="round"/>'
    )


label(34, 43, "EX30    /    CARDBOARD", 14, green, True)
label(34, 81, "One face, four ribs", 31, ink, True)
label(1126, 78, f"{DEFAULT}° toward the windshield", 16, sub, False, "end")
rect(30, 111, 684, 491, 17, "white")
rect(734, 111, 396, 491, 17, "white")
label(57, 151, "1   Cut the slots", 21, ink, True)
label(57, 184, "Cut the eight narrow rectangles on the printed face.", 16, sub)
label(
    57, 208, "Flip the face left to right. The blank side now looks like this.", 16, sub
)
f = 2.84
w, h = WIDTH * f, 2 * HALF_HEIGHT * f
cx = 372
top = 273
rect(cx - w / 2, top, w, h, 12, "#f5f8f9", "#334b5e", 2)
for t, (station, _) in RIBS.items():
    d = pose["stations"][station]
    x = cx - d * f
    label(x, top - 12, t, 18, green, True, "middle")
    label(x, top + h + 25, t, 18, green, True, "middle")
    for lo, hi in TABS:
        line([(x, top + h - lo * f), (x, top + h - hi * f)], green, 3)
label(90, 305, "Driver’s right", 14, sub)
label(651, 305, "Driver’s left", 14, sub, False, "end")
label(90, 469, "Bottom", 14, sub)
label(569, 380, "BACK", 17, "#6c8190", True, "middle")
label(57, 557, "Push each rib’s tabs through its two slots from the back.", 16, sub)
label(
    57,
    580,
    "Keep the ribs square to the face. Trim the tips flush on the front.",
    16,
    sub,
)
label(760, 151, "2   Align the base marks", 21, ink, True)
label(760, 184, "Line up each short Base tick with the", 16, sub)
label(760, 208, "bottom of the face. Tape if loose.", 16, sub)
x0, y0, s = 866, 420, 2.43


def point(p):
    return (x0 + p[0] * s, y0 - p[1] * s)


def outline(g):
    return [
        point(p) for p in rotate(g, -pose["back_deg"], origin=(0, 0)).exterior.coords
    ]


line(outline(geometry("R")), green, 1.5, fill="#bce5dc", closed=True)
line(outline(geometry("C")), ink, 1.8, fill="#edf3f5", closed=True)
angle = radians(pose["back_deg"])
line(
    [(x0, y0), point((2 * HALF_HEIGHT * sin(angle), 2 * HALF_HEIGHT * cos(angle)))],
    green,
    5,
)
line([(x0 - 14, y0), (x0 + 21, y0)], ink, 1.9)
label(919, 341, "C", 23, ink, True, "middle")
label(757, 307, "Face", 15, green, True)
line([(799, 302), (x0 + (y0 - 302) * sin(angle), 302)], green)
label(757, 426, "Base", 15, ink, True)
line([(800, y0), (844, y0)], ink)
label(757, 500, "Foot", 15, green, True)
line([(799, 495), (888, 495)], green)
label(760, 557, "Both feet include the 2 mm liner.", 16, sub)
label(760, 580, "Count any adhesive within that thickness.", 16, sub)
label(
    34,
    636,
    "Hold the model by hand while parked. Remove it before adjusting the wheel or driving.",
    15,
    sub,
)
doc.append("</svg>")
(out / "Assembly.svg").write_text("\n".join(doc))
