# Rebuild the EX30 enclosure

Run these commands from the [enclosure directory](../../). The [10° +1 mm placement](../../source/layout.py) drives the housing assembly, feet, liners and cable. The kit also includes two comparison assemblies and a 3° viewer reference.

## CAD and cardboard

Use Python 3.12. The build reloads the STEP, validates 34 groups and 118 solids, and checks all 561 group pairs for overlap. The print builder reads those STEP files and checks the resulting STL and 3MF files.

```sh
python3.12 -m venv build/venv
source build/venv/bin/activate
python -m pip install -r source/requirements.txt
python source/build.py
python source/print_parts.py
python source/cardboard.py
```

The generated CAD and prints are in `build/cad` and `build/print`. The cardboard command uses saved sections. It updates the PDF in both locations, checks all 15 rib outlines and ten slots, then draws the assembly guide. Page 1 contains the raised set.

## Verify against the scan

Use the matching 2024 Ultra scan. The reader checks the [file fingerprint](../../checks/verification.json). The following verifies a fresh build against the saved measurements, then regenerates the five DXFs and the section curves from the published assembly.

```sh
export SCAN="/path/to/EX30.stl"
python -m pip install -r source/requirements-checks.txt
python source/verify.py "$SCAN" build/cad/Display_in_EX30.step
python source/sections.py "$SCAN"
```

To rebuild a comparison, run it in its own process so the parts use the correct transform. This example updates the regular 10° assembly. Use `8` for the 8° comparison.

```sh
export PYTHONPATH="$PWD/source"
python two-feet/source/two_feet.py 10
python two-feet/source/check_fit.py 10 "$SCAN"
python source/sections.py "$SCAN" 10
```

The static sightline masks in `visibility.json` describe these exact poses. Recalculate them if the placements or viewpoint change. The detailed scan stays local.

## Offline viewer

With Node and npm installed, a UI rebuild can reuse the meshes embedded in the checked-in HTML.

```sh
npm --prefix viewer ci
npm --prefix viewer run build
```

To refresh the meshes from the three STEP assemblies and the scan, run these commands in the same Python environment.

```sh
export PYTHONPATH="$PWD/source"
(cd two-feet/source && python meshes.py 10-high 10 8)
python two-feet/source/fit_surfaces.py "$SCAN"
npm --prefix viewer run build
python source/vehicle.py "$SCAN"
npm --prefix viewer run build -- --scan
```

The HTML and its sibling downloads are in `two-feet` and `build`. The repo viewer uses simplified reference surfaces. The local `EX30-scan-fit.html` embeds the detailed scan layers and is excluded from Git.
