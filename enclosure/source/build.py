"""Build the selected STEP assembly and individual parts in build/cad."""

from itertools import combinations

import cadquery as cq
import numpy as np
from design import housing, pair
from layout import ACTIVE, DEFAULT, ORIGIN, ROOT
from OCP.gp import gp_Trsf
from reference import case_fixings, display, lock_bolt, lock_nut
from supports import R, boot, cable, liner, riser, u


def parts():
    hardware = {**display(), **case_fixings()}
    made = {"Housing": housing(), "Straight_plug": boot(), "Drop_lead": cable()}
    for hand, side in ((-1, "L"), (1, "R")):
        made["Shoe_" + side] = riser(hand)
        made["Liner_" + side] = liner(hand)
    for name, part in (("Nut", lock_nut()), ("Bolt", lock_bolt())):
        hardware[name + "_L"], hardware[name + "_R"] = pair(part)
    return made, hardware


def check(assembly):
    shapes = {a.name: a.obj.located(a.loc) for a in assembly.children}
    assert len(shapes) == 34 and all(s.isValid() for s in shapes.values())
    assert sum(len(s.Solids()) for s in shapes.values()) == 118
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
    print("Checked 34 groups, 118 solids and 561 group pairs")


def build():
    out = ROOT / "build/cad"
    out.mkdir(exist_ok=True, parents=True)
    made, hardware = parts()
    transform = gp_Trsf()
    transform.SetValues(*np.column_stack([R, u + ORIGIN]).ravel())
    location = cq.Location(transform)
    assembly = cq.Assembly(name=f"EX30_{ACTIVE}")
    colors = {
        "Shoe": "1d9e97",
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
    for name, shape in (made | hardware).items():
        assert shape.isValid(), name
        if ACTIVE == DEFAULT and name in made:
            shape.exportStep(str(out / (name + ".step")))
        rgb = bytes.fromhex(colors.get(name.split("_")[0], "687782"))
        assembly.add(
            shape.moved(location), name=name, color=cq.Color(*(n / 255 for n in rgb))
        )
    path = out / ("Display_in_EX30.step" if ACTIVE == DEFAULT else f"EX30-{ACTIVE}.step")
    assembly.export(str(path), unit="MM")
    check(cq.Assembly.load(str(path)))
    print(path)
    return path


if __name__ == "__main__":
    build()
