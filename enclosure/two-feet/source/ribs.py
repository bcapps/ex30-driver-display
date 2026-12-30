import json
from functools import lru_cache

import numpy as np
import shapely as sp
from layout import DEFAULT, HALF_HEIGHT, ROOT
from shapely import Polygon, box
from shapely.affinity import rotate

out = ROOT / "two-feet"
data = json.loads((out / f"source/cuts{DEFAULT}.json").read_text())
pose = json.loads((out / f"check-{DEFAULT}.json").read_text())

# The right foot section includes the closest corner of the case.
RIBS = {
    "L": ("D", "Left foot"),
    "C": ("C", "Center"),
    "P": ("P", "Cable"),
    "R": ("T", "Right foot"),
}
TABS = ((9, 17), (57, 65))
CARD = 0.6
TAB_LENGTH = 6


@lru_cache(None)
def geometry(tag):
    station = RIBS[tag][0]

    def poly(path):
        x, z = np.array(path).T
        q = Polygon(np.column_stack([pose["rim_x"] - x, z - pose["rim_z"]]))
        return rotate(q, pose["back_deg"], origin=(0, 0)).buffer(0)

    p = {
        k: sp.union_all([poly(path) for path in v if len(path) > 3])
        for k, v in data[station].items()
        if k not in ["camera", "dash"]
    }
    basic = (
        sp.union_all(
            [p[k] for k in ("Housing", "Lens", "Frame", "LCD_board") if k in p]
        )
        .intersection(box(0, 1.5, 45, 78))
        .convex_hull
    )
    face = sp.union_all(
        [
            box(CARD, 0, 1.15, 2 * HALF_HEIGHT),
            box(1.12, 7, 29, 69),
            basic,
            Polygon([(CARD, 2 * HALF_HEIGHT), (CARD, 69), (15, 69)]),
        ]
    )
    g = sp.union_all([face, *p.values()]).buffer(0.09).buffer(-0.09)
    g = g.difference(box(-12, 0, CARD, 86))
    assert g.geom_type == "Polygon"
    g = Polygon(g.exterior).simplify(0.06)
    return g


def tabbed(tag):
    return sp.union_all(
        [geometry(tag), *(box(CARD - TAB_LENGTH, lo, 1, hi) for lo, hi in TABS)]
    )
