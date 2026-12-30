"""Read the final PDF back and check the outlines and slot locations in mm."""

import pymupdf
from layout import HALF_HEIGHT, WIDTH
from ribs import CARD, RIBS, TAB_LENGTH, TABS, out, pose, tabbed
from shapely import Polygon
from shapely.affinity import rotate, translate

mm = 25.4 / 72


def zero(g):
    return translate(g, -g.bounds[0], -g.bounds[1])


with pymupdf.open(out / "EX30-cardboard.pdf") as pdf:
    assert len(pdf) == 1
    page = pdf[0]
    assert page.rect.width == 792 and page.rect.height == 612
    drawings = page.get_drawings()
    (face,) = [p["rect"] for p in drawings if abs(p["rect"].width * mm - WIDTH) < 0.001]
    assert abs(face.height * mm - 2 * HALF_HEIGHT) < 0.001
    slots, found = [], []
    for path in drawings:
        rect = path["rect"]
        if abs(rect.width * mm - CARD) < 0.002 and abs(rect.height * mm - 8.4) < 0.002:
            slots.append(
                (
                    round((rect.x0 + rect.x1 - face.x0 - face.x1) * mm / 2, 2),
                    round((face.y1 - rect.y1) * mm, 2),
                )
            )
        if not (rect.width * mm > 75 and 40 < rect.height * mm < 50):
            continue
        (tag,) = [w[4] for w in page.get_text("words", clip=rect) if w[4] in RIBS]
        cut = zero(
            Polygon(
                [
                    (line[1].x * mm, -line[1].y * mm)
                    for line in path["items"]
                    if line[0] == "l"
                ]
            )
        )
        expected = zero(rotate(tabbed(tag), 90, origin=(0, 0)))
        assert cut.hausdorff_distance(expected) < 0.001, tag
        assert abs(tabbed(tag).bounds[0] - (CARD - TAB_LENGTH)) < 0.001
        found.append(tag)
    assert sorted(found) == sorted(RIBS)
    expected = sorted(
        (pose["stations"][k], lo - 0.2) for k, _ in RIBS.values() for lo, _ in TABS
    )
    assert sorted(slots) == expected, slots
    print("Verified the face,", len(found), "ribs and", len(slots), "slots")
