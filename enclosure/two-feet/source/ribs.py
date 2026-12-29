import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapely as sp
from shapely import Polygon, box
from shapely.affinity import rotate

out = Path(__file__).resolve().parents[1]
data = {
    a: json.loads((out / f"source/cuts{a}.json").read_text())
    for a in ("8", "10", "10-high")
}
results = {a: json.loads((out / f"check-{a}.json").read_text()) for a in data}


@lru_cache(None)
def geometry(a, station):
    d = results[a]
    angle = results[a]["back_deg"]

    def poly(path):
        x, z = np.array(path).T
        q = Polygon(np.column_stack([d["rim_x"] - x, z - d["rim_z"]]))
        return rotate(q, angle, origin=(0, 0)).buffer(0)

    p = {
        k: sp.union_all([poly(path) for path in v if len(path) > 3])
        for k, v in data[a][station].items()
        if k not in ["camera", "dash"]
    }
    basic = (
        sp.union_all([p["Housing"], p["Lens"], p["Frame"], p["LCD_board"]])
        .intersection(box(0, 1.5, 45, 78))
        .convex_hull
    )
    face = sp.union_all(
        [
            box(0.6, 0, 1.15, 76.242),
            box(1.12, 7, 29, 69),
            basic,
            Polygon([(0.6, 76.242), (0.6, 69), (15, 69)]),
        ]
    )
    g = sp.union_all([face, *p.values()]).buffer(0.09).buffer(-0.09)
    g = g.difference(box(-12, 0, 0.6, 86))
    assert g.geom_type == "Polygon"
    g = Polygon(g.exterior).simplify(0.06)
    return g


def pointer(opt):
    angle = results[opt]["back_deg"]
    b = rotate(geometry(opt, "C"), -angle, origin=(0, 0))

    def low(d):
        return d, b.intersection(sp.LineString([(d, -36), (d, 30)])).bounds[1]

    l, r = low(12), low(25.5)
    tip = results[opt]["rim_x"], -results[opt]["rim_z"]
    p = Polygon([(l[0], l[1] + 0.01), (r[0], r[1] + 0.01), r, tip, l])
    return rotate(p, angle, origin=(0, 0)), rotate(
        sp.LineString([l, r]), angle, origin=(0, 0)
    ).coords


@lru_cache(None)
def form(opt, k):
    g = geometry(opt, k)
    return g.union(pointer(opt)[0]) if k == "C" else g


# Heights measured from the bottom of the shared face, in mm.
TABS = ((9, 17), (57, 65))


@lru_cache(None)
def tabbed(opt, k):
    return sp.union_all([form(opt, k), *(box(-0.9, lo, 1, hi) for lo, hi in TABS)])
