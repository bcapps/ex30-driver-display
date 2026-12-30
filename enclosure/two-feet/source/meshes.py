import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import cadquery as cq
import numpy as np
import trimesh as tm
from layout import DEFAULT, MOUNTS, ORIGIN, ROOT, model_key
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
        "Extended": "0f968a",
        "Cradle": "0f968a",
        "Side": "b6d891",
        "Nut": "a1a7b5",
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
    scene = tm.Scene()
    shared = {
        "Housing",
        "Lens",
        "Frame",
        "HDMI_C",
        "USB_C",
        "Pi_ports",
        "LCD_board",
        "Pi4B",
        "Heatsinks",
        "Backplate",
        "Straight_plug",
        "Drop_lead",
    }
    # Put one copy of the common geometry in the scene. Switch feet in place.
    with TemporaryDirectory() as d:
        tmp = str(Path(d) / "part.stl")
        for mount in MOUNTS:
            path = out / f"EX30-{model_key(option, mount)}.step"
            assembly = cq.Assembly.load(str(path))
            for child in assembly.children:
                name = child.name
                if name in scene.geometry:
                    continue
                if name not in shared and not name.startswith(
                    (
                        "Bolt_",
                        "Nut_",
                        "Shoe_",
                        "Liner_",
                        "Extended_",
                        "Cradle_",
                        "Side_pad_",
                    )
                ):
                    continue
                obj = child.obj.located(child.loc)
                obj.exportStl(
                    tmp, tolerance=0.045, angularTolerance=0.15, relative=False
                )
                m = tm.load_mesh(tmp)
                m.update_faces(m.nondegenerate_faces() & m.unique_faces())
                m.remove_unreferenced_vertices()
                m.vertices -= ORIGIN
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
    assert saved.geometry.keys() == scene.geometry.keys() and len(saved.geometry) == 31
    print(option, sorted(saved.geometry))


for a in sys.argv[1:] or [DEFAULT]:
    main(a)
