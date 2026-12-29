import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import cadquery as cq
import numpy as np
import trimesh as tm
from layout import DEFAULT, ORIGIN, ROOT
from PIL import Image

out = Path(__file__).resolve().parents[1]


def convert(name, m):
    m = m.copy()
    m.vertices = m.vertices[:, [1, 2, 0]] * 0.001
    m = tm.graph.smooth_shade(m, angle=0.55, facet_minarea=None)
    k = name.split("_")[0]
    color = {
        "Housing": "2b333f",
        "Lens": "101620",
        "Pi4B": "196340",
        "LCD": "216b79",
        "Heatsinks": "a1a7b5",
        "Shoe": "0f968a",
        "Liner": "b6d891",
        "Straight": "e47915",
        "Drop": "f69937",
        "Bolt": "758a99",
    }.get(k, "48535c")
    srgb = np.array(list(bytes.fromhex(color))) / 255
    rgb = np.where(srgb < 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
    mat = tm.visual.material.PBRMaterial(
        name=name,
        baseColorFactor=[*rgb, 1.0],
        metallicFactor=0.09,
        roughnessFactor=0.65,
        doubleSided=True,
    )
    m.visual = tm.visual.TextureVisuals(material=mat)
    return m


def main(option):
    path = out / f"EX30-{option}.step"
    assembly = cq.Assembly.load(str(path))
    models = {}
    with TemporaryDirectory() as d:
        tmp = str(Path(d) / "part.stl")
        for child in assembly.children:
            obj = child.obj.located(child.loc)
            obj.exportStl(tmp, tolerance=0.045, angularTolerance=0.15, relative=False)
            m = tm.load_mesh(tmp)
            m.vertices -= ORIGIN
            models[child.name] = m
    scene = tm.Scene()
    for name, m in models.items():
        if name in [
            "Housing",
            "Lens",
            "Frame",
            "Bolt_L",
            "Bolt_R",
            "HDMI_C",
            "USB_C",
            "Pi_ports",
            "Shoe_L",
            "Shoe_R",
            "Liner_L",
            "Liner_R",
            "LCD_board",
            "Pi4B",
            "Heatsinks",
            "Backplate",
            "Straight_plug",
            "Drop_lead",
        ]:
            scene.add_geometry(convert(name, m), node_name=name, geom_name=name)
    pos = json.loads((out / f"check-{option}.json").read_text())
    angle = np.deg2rad(pos["back_deg"])
    s, c = np.sin(angle), np.cos(angle)
    rot = np.array([[0, -s, -c], [-1, 0, 0], [0, c, -s]])
    xyz = np.array(
        [
            [95.54, 30.2, -0.021],
            [-95.54, 30.2, -0.021],
            [-95.54, -30.2, -0.021],
            [95.54, -30.2, -0.021],
        ]
    )
    xyz = (xyz + [0, 38.121, 1.0]) @ rot.T + [pos["rim_x"], 0, pos["rim_z"]]
    screen = tm.Trimesh(
        xyz[:, [1, 2, 0]] * 0.001, np.array([[2, 1, 0], [3, 2, 0]]), process=False
    )
    screen.visual = tm.visual.TextureVisuals(
        material=tm.visual.material.PBRMaterial(
            name="Pixels",
            doubleSided=True,
            baseColorTexture=Image.open(ROOT / "viewer/frames/park.png"),
        ),
        uv=np.array([[0.0, 1.0], [1.0, 1.0], [1.0, 0.0], [0.0, 0.0]]),
    )
    scene.add_geometry(screen, node_name="Pixels", geom_name="Pixels")
    scene.export(f"web{option}.glb", include_normals=True)
    saved = tm.load_scene(f"web{option}.glb")
    assert len(saved.geometry) >= 15 and "Pixels" in saved.geometry
    print(option, sorted(saved.geometry))


for a in sys.argv[1:] or [DEFAULT]:
    main(a)
