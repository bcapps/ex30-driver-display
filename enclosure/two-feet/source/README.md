# Rebuild the EX30 fit study

The [offline viewer](../EX30-fit.html) and [two-sheet template](../EX30-cardboard.pdf) work directly from the repository. To rebuild them, start in this directory with Python 3.12 in a virtual environment. The two-foot variants share dimensions and parts with the [3° reference](../../source).

## Cardboard template

The saved cross sections and example screen are enough for the PDF and assembly guide. The print check compares all 15 tabbed rib outlines and all 10 slots with their expected shapes and locations.

```sh
export ENCLOSURE="$(cd ../.. && pwd)"
export PYTHONPATH="$ENCLOSURE/source"
python -m pip install -r requirements.txt
python template.py
python verify_print.py
python guide.py
```

## CAD and measured clearances

Set `SCAN` to your copy of the 2024 Ultra STL. The reader checks its [fingerprint](../../checks/verification.json) before using it. Run the options separately so each pair of feet uses its own coordinate transform.

```sh
export SCAN="/path/to/EX30.stl"
for option in 10 10-high 8
do
  python two_feet.py "$option"
  python check_fit.py "$option" "$SCAN"
done
```

The assembly check reloads the STEP, checks 34 groups and 118 solids, then tests all 561 group pairs for overlap. The fit check measures gaps and sightlines against the scan. It models column travel as translation to first contact with the dash. Diagonal distances are per axis.

The `cuts*.json` and `visibility.json` files hold the section curves and centered sightlines for these specific placements. Recompute those inputs if you change the geometry or viewpoint.

## Viewer

Use Node and npm. The normal build draws the nearby surfaces from measured profiles. The HTML includes the display meshes, screen examples and Three.js runtime.

```sh
npm --prefix "$ENCLOSURE/viewer" ci
python meshes.py 10 10-high 8
python fit_surfaces.py "$SCAN"
node link.cjs
```

To reproduce the local viewer with the detailed vehicle layer, run the following after generating the display meshes. The output is `../EX30-scan-fit.html`. Git ignores this file and the intermediate meshes.

```sh
python "$ENCLOSURE/source/vehicle.py" "$SCAN"
node link.cjs --scan
```
