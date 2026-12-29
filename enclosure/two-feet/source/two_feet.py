"""Rebuild a bench fit study. Use enclosure/source on PYTHONPATH."""

import sys
from pathlib import Path

import cadquery as cq
import layout
import numpy as np
from design import box, cleaned, pair
from OCP.gp import gp_Trsf

positions = {
    "8": (8, 24.90, 13.75),
    "10": (10, 24.55, 13.50),
    "10-high": (10, 24.55, 14.50),
}
key = sys.argv[1]
layout.BACK, layout.LOWER_X, layout.LOWER_Z = positions[key]
import supports as frame
from build import check
from reference import case_fixings, display, lock_bolt, lock_nut

out = Path(__file__).resolve().parents[1]


def case():
    housing = cq.importers.importStep(str(layout.ROOT / "cad/Housing.step")).val()
    # Shorten the lower wall behind the HDMI area. Keep both existing key sockets.
    return cleaned(housing.cut(box(-39, 39, -55, -38, 18.3, 44)))


def build():
    shapes = {
        **display(),
        **case_fixings(),
        "Housing": case(),
        "Straight_plug": frame.boot(),
        "Drop_lead": frame.cable(),
    }
    for hand, side in ((-1, "L"), (1, "R")):
        shapes["Shoe_" + side] = frame.riser(hand)
        shapes["Liner_" + side] = frame.liner(hand)
    for name, ob in (("Nut", lock_nut()), ("Bolt", lock_bolt())):
        shapes[name + "_L"], shapes[name + "_R"] = pair(ob)
    colors = {
        "Lens": "142631",
        "Housing": "344454",
        "Shoe": "148a82",
        "Liner": "b3dca3",
        "Straight": "f18436",
        "Drop": "f18436",
        "Pi4B": "15614d",
    }
    tr = gp_Trsf()
    tr.SetValues(*np.column_stack([frame.R, frame.u + layout.ORIGIN]).ravel())
    assembly = cq.Assembly(name=f"EX30_{key}")
    for name, ob in shapes.items():
        assert ob.isValid(), name
        rgb = bytes.fromhex(colors.get(name.split("_")[0], "677887"))
        assembly.add(
            ob.moved(cq.Location(tr)),
            name=name,
            color=cq.Color(*(n / 255 for n in rgb)),
        )
    path = out / f"EX30-{key}.step"
    assembly.export(str(path), unit="MM")
    print(path)
    loaded = cq.Assembly.load(str(path))
    assert all(a.obj.isValid() for a in loaded.children)
    check(loaded)


if __name__ == "__main__":
    build()
