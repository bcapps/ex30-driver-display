# Rebuild the EX30 enclosure

Run the commands from the [enclosure directory](../../). The [placement table](../../source/layout.py) sets the 3° default and the 0°, 6° and 10° comparisons. All four have two lined feet and the same lower rim height.

## Build the selected assembly and print files

Use Python 3.12. The CAD builder reloads the STEP and checks 34 groups, 118 solids and all 561 group pairs for overlap. The print builder reads the individual STEP exports. The cardboard generator uses the saved sections and checks the actual PDF face, four ribs and eight slots.

```sh
python3.12 -m venv build/venv
source build/venv/bin/activate
python -m pip install -r source/requirements.txt
python source/build.py
python source/print_parts.py
python source/cardboard.py
```

CAD and print outputs go to `build/cad` and `build/print`. The cardboard command updates both copies of the one-page PDF and the assembly guide.

## Check the fit and update the sections

Supply the original 2024 Ultra scan. Its [fingerprint](../../checks/verification.json) must match the reference. Verify the new assembly against the saved measurements before publishing it.

```sh
export SCAN="/path/to/EX30.stl"
export PYTHONPATH="$PWD/source"
python -m pip install -r source/requirements-checks.txt
python source/verify.py "$SCAN" build/cad/Display_in_EX30.step
```

For a full rebuild, run each placement in a separate process. The 3° assembly in `cad` and the viewer download must be identical. The section generator reads the published main assembly and the three comparison STEPs. The 3° sections include the closest corner at rest and the point of first contact when moved vertically.

```sh
for angle in 3 0 6 10
do
    python two-feet/source/two_feet.py "$angle"
    if [ "$angle" = 3 ]
    then
        for part in Display_in_EX30 Housing Liner_L Liner_R Shoe_L Shoe_R Straight_plug Drop_lead
        do
            cp "build/cad/$part.step" cad/
        done
    fi
    python two-feet/source/check_fit.py "$angle" "$SCAN"
    python source/sections.py "$SCAN" "$angle"
done
python source/print_parts.py
python source/cardboard.py
python source/verify.py "$SCAN"
```

The fit checks probe all 12 louvers in the exported housing. Rays along the sloping passages must clear the rear wall. A straight-on grid of rays must hit the wall before reaching the electronics.

The checks also refresh the gap endpoints and visibility profiles for each model, plus the selected layout’s clearance and hidden-pixel tables. The 2D viewer uses sampled wheel and camera boundaries from −20 to +35 mm relative to the centered eye height. The pixel counts use direct ray tests on all 11 frames.

## Build the offline viewer

A UI-only rebuild reuses the display meshes and simplified car surfaces embedded in the checked-in HTML.

```sh
npm --prefix viewer ci
npm --prefix viewer run build
```

To regenerate the meshes and build both viewers, use the Python environment and scan path above.

```sh
(cd two-feet/source && python meshes.py 3 0 6 10)
python two-feet/source/fit_surfaces.py "$SCAN"
npm --prefix viewer run build
python source/vehicle.py "$SCAN"
npm --prefix viewer run build -- --scan
```

The shared viewer embeds the 3° PDF and uses relative links for the four STEP downloads. The build copies these files into `build` as well. Keep the original scan and `EX30-scan-fit.html` local. The macOS launcher opens the detailed version in Safari when it is newer than the shared viewer.
