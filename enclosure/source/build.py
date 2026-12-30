"""Build the shared display with each mount, plus separate STEP parts in build/cad."""

from itertools import combinations
from math import comb

import cadquery as cq
import cradle
from design import housing, pair
from layout import ACTIVE, DEFAULT, MOUNTS, ORIGIN, ROOT, model_key
from reference import case_fixings, display, lock_bolt, lock_nut
from supports import boot, cable, foot, placement

out = ROOT / "build/cad"


def parts():
    shared = {"Housing": housing(), "Straight_plug": boot(), "Drop_lead": cable()}
    original, extended, contoured, inserts = {}, {}, {}, {}
    for hand, side in ((-1, "L"), (1, "R")):
        shoe, liner, inserts["Insert_" + side] = foot(hand)
        original["Shoe_" + side] = shoe
        original["Liner_" + side] = liner
        wide, pad, inserts["Insert_extended_" + side] = foot(hand, extended=True)
        extended["Extended_" + side] = wide
        extended["Liner_extended_" + side] = pad
        arm, cushion = cradle.half(hand, shoe)
        contoured["Cradle_" + side] = arm
        contoured["Side_pad_" + side] = cushion
        contoured["Liner_" + side] = liner
    if ACTIVE == DEFAULT:
        for name, shape in (shared | original | extended | contoured | inserts).items():
            assert shape.isValid() and len(shape.Solids()) == 1, name
            shape.exportStep(str(out / (name + ".step")))
    hardware = {**display(), **case_fixings()}
    for name, part in (("Nut", lock_nut()), ("Bolt", lock_bolt())):
        hardware[name + "_L"], hardware[name + "_R"] = pair(part)
    return shared | hardware, {
        "original": original,
        "extended": extended,
        "contoured": contoured | cradle.hardware(),
    }


def check(assembly, mount):
    shapes = {a.name: a.obj.located(a.loc) for a in assembly.children}
    extra = 4 if mount == "contoured" else 0
    assert len(shapes) == 34 + extra and all(s.isValid() for s in shapes.values())
    assert sum(len(s.Solids()) for s in shapes.values()) == 118 + extra
    bounds = {name: shape.BoundingBox() for name, shape in shapes.items()}
    for p, q in combinations(shapes, 2):
        a, b = bounds[p], bounds[q]
        if any(
            min(getattr(a, d + "max"), getattr(b, d + "max"))
            - max(getattr(a, d + "min"), getattr(b, d + "min"))
            < 0.00001
            for d in "xyz"
        ):
            continue
        overlap = shapes[p].intersect(shapes[q])
        assert sum(abs(s.Volume()) for s in overlap.Solids()) < 0.00005, (p, q)
    print(
        f"Checked {len(shapes)} groups, {118 + extra} solids and {comb(len(shapes), 2)} group pairs"
    )


def build():
    out.mkdir(exist_ok=True, parents=True)
    shared, mounts = parts()
    location = placement(ORIGIN)
    colors = {
        "Shoe": "1d9e97",
        "Extended": "1d9e97",
        "Cradle": "1d9e97",
        "Side": "bbe1ac",
        "Liner": "bbe1ac",
        "Drop": "e98334",
        "Straight": "ed803c",
        "Housing": "2a2e32",
        "Lens": "0e1116",
        "Pixels": "171c22",
        "Frame": "30343b",
        "Pi4B": "106544",
        "LCD": "055d8b",
        "Standoffs": "c4974d",
        "Bolt": "30343a",
        "Nut": "a2a8a9",
        "Heatsinks": "babebf",
        "HDMI": "144c69",
        "USB": "144c69",
    }
    paths = {}
    for mount in MOUNTS:
        key = model_key(ACTIVE, mount)
        assembly = cq.Assembly(name=f"EX30_{key}")
        for name, shape in (shared | mounts[mount]).items():
            rgb = bytes.fromhex(colors.get(name.split("_")[0], "687782"))
            assembly.add(
                shape.moved(location),
                name=name,
                color=cq.Color(*(n / 255 for n in rgb)),
            )
        path = out / ("Display_in_EX30.step" if key == DEFAULT else f"EX30-{key}.step")
        assembly.export(str(path), unit="MM")
        check(cq.Assembly.load(str(path)), mount)
        print(path)
        paths[key] = path
    return paths


if __name__ == "__main__":
    build()
