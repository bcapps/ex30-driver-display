# Rebuild the EX30 enclosure

Run the commands from the [enclosure directory](../../). The [placement table](../../source/layout.py) sets the 3° default and the 0°, 6° and 10° comparisons. Each position has Original, Extended and Contoured mounts. All use one housing and the same lower rim height.

## Build the selected assembly and print files

Use Python 3.12. The CAD builder reloads each assembly and checks every group pair for overlap. Original and Extended have 34 groups and 118 solids each. Contoured has 38 groups and 122 solids. The print builder checks closed volumes against individual STEP parts and reopens the paired 3MFs. The cardboard generator uses the saved sections and checks the actual PDF face, four ribs and eight slots.

```sh
python3.12 -m venv build/venv
source build/venv/bin/activate
python -m pip install -r source/requirements.txt
python source/build.py
python source/print_parts.py
python source/cardboard.py
```

CAD and print outputs go to `build/cad` and `build/print`. The assembled liners represent the entire 2 mm contact layer. The separate tape inserts leave 0.20 mm on each curved face. The cardboard command updates both copies of the one-page PDF and the assembly guide.

## Check the fit and update the sections

Supply the original 2024 Ultra scan. Its [fingerprint](../../checks/verification.json) must match the reference. Verify the new assembly against the saved measurements before publishing it.

```sh
export SCAN="/path/to/EX30.stl"
export PYTHONPATH="$PWD/source"
python -m pip install -r source/requirements-checks.txt
python source/verify.py "$SCAN" build/cad/Display_in_EX30.step
python source/verify.py "$SCAN" build/cad/EX30-3-extended.step
python source/verify.py "$SCAN" build/cad/EX30-3-contoured.step
```

For a full rebuild, run each placement in a separate process. The selected Original assembly in `cad` matches its viewer download. The section generator keeps the DXFs and cardboard on Original. The mount checks write the additional viewer layers to `mounts<angle>.json`. The 3° sections include the closest corner at rest and the point of first contact when moved vertically.

```sh
for angle in 3 0 6 10
do
    python two-feet/source/two_feet.py "$angle"
    if [ "$angle" = 3 ]
    then
        cp build/cad/Display_in_EX30.step build/cad/Housing.step cad/
        cp build/cad/Straight_plug.step build/cad/Drop_lead.step cad/
        cp build/cad/*_[LR].step cad/
    fi
    python two-feet/source/check_fit.py "$angle" "$SCAN"
    python source/sections.py "$SCAN" "$angle"
done
python source/print_parts.py
cp build/print/*.stl build/print/*.3mf print/
python source/cardboard.py
python source/verify.py "$SCAN"
```

The fit checks move the assembled display, Pi and HDMI bridge into the exported housing lower edge first, then swing the top into place. They also check the straight USB-C plug along its insertion path and probe all 12 louvers. Rays along the sloping passages must clear the rear wall. A straight-on grid of rays must hit the wall before reaching the electronics.

All three assemblies are checked against the scan for each tilt. The viewer reuses the common case and cable distances after checking they match within 0.01 mm. Each tilt shares one visibility profile. The 2D viewer uses sampled wheel and camera boundaries from −20 to +35 mm relative to the centered eye height. The pixel counts use direct ray tests on all 11 frames.

## Build the viewer

A UI-only rebuild reuses the display meshes and simplified car surfaces embedded in the checked-in HTML.

```sh
npm --prefix viewer ci
npm --prefix viewer run build
```

To regenerate the meshes and build both viewers, use the Python environment and scan path above.

```sh
(cd two-feet/source && python meshes.py)
python two-feet/source/fit_surfaces.py "$SCAN"
npm --prefix viewer run build
python source/vehicle.py "$SCAN"
npm --prefix viewer run build -- --scan
```

The viewer uses one display position and three switchable mounts. Both offline files embed the original PDF and all three matching STEP assemblies. The macOS launcher opens the detailed version in Safari when it is newer than the shared viewer.

For private web hosting, run `npm --prefix viewer run build -- --site` after generating the detailed vehicle. Serve only `build/site/` over HTTPS or localhost. The page loads the two compressed 3D assets together and fetches a STEP assembly only when selected for download. Keep the original scan, detailed HTML and site build out of the shared repository.

The [viewing surfaces](../../source/view_shells.py) finish the sides and lower edge of the dash while leaving the back open to see the feet. The dash and steering column trim panels disappear in cutaways. The fit checks read the original mesh directly.
