import pymupdf
from ribs import TABS, out
from ribs import tabbed as form
from shapely import Polygon
from shapely.affinity import rotate, translate

letter = {"C": "C", "P": "P", "R": "E", "T": "T", "L": "D"}
variant = {"8°": "8", "10°": "10", "10° +1 mm": "10-high"}


def zero(g):
    return translate(g, -g.bounds[0], -g.bounds[1])


found = []
for i, page in enumerate(pymupdf.open(out / "EX30-cardboard.pdf")):
    texts = [
        s
        for b in page.get_text("dict")["blocks"]
        if "lines" in b
        for l in b["lines"]
        for s in l["spans"]
    ]
    for path in page.get_drawings():
        box = path["rect"]
        if not (
            40 < min(box.width, box.height) * 25.4 / 72 < 41
            and max(box.width, box.height) * 25.4 / 72 > 75
        ):
            continue
        pts = [
            (line[1].x * 25.4 / 72, -line[1].y * 25.4 / 72)
            for line in path["items"]
            if line[0] == "l"
        ]
        cut = zero(Polygon(pts))
        names = [s["text"].strip() for s in texts if pymupdf.Rect(s["bbox"]) in box]
        code = next(letter[k] for k in names if k in letter)
        option = next(variant[k] for k in names if k in variant)
        assert (option == "10-high") == (i == 0)
        src = form(option, code)
        hd = min(
            cut.hausdorff_distance(zero(rotate(src, t, origin=(0, 0))))
            for t in (-90, 0, 90, 180)
        )
        found.append((option, code))
        print("Sheet", i + 1, "variation", option, code, round(hd, 6))
        assert hd < 0.001, (option, code, hd)
    slots = []
    for drawing in page.get_drawings():
        r = drawing["rect"]
        mm = 25.4 / 72
        if abs(r.width * mm - 0.6) < 0.002 and abs(r.height * mm - 8.4) < 0.002:
            slots.append(
                (
                    round(((r.x0 + r.x1) - page.rect.width) * mm / 2, 2),
                    round((page.rect.height - r.y1) * mm - 120.3, 2),
                )
            )
    expected = [(d, lo - 0.2) for d in (-46.5, 0, 21.4, 32.56, 46.5) for lo, _ in TABS]
    assert sorted(slots) == ([] if i else expected), slots
assert i == 1
assert sorted(found) == sorted(
    (v, k) for v in variant.values() for k in letter.values()
)
print("All 15 final cuts and 10 slots match")
