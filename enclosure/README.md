# EX30 display enclosure

For the **10° two-foot prototype**, [open the fit study](two-feet/README.md), [download the offline viewer](two-feet/EX30-fit.html) or [print the two-sheet tab-and-slot template](two-feet/EX30-cardboard.pdf). The same face works with the 10°, raised 10° and 8° ribs.

## 3° reference

**3° back, with the top 4.0 mm closer to the windshield.** The two keyed supports set the tilt for the 7.9-inch display and Pi 4B. All measurements are in millimeters.

[Print the cardboard test](EX30-cardboard.pdf) · [Open the STEP assembly](cad/Display_in_EX30.step) · [See the view through the wheel](viewer/views/3deg/park.png) · [Inspect the supports](viewer/views/3deg/shoes.png)

| At the center | Through the right foot |
|---|---|
| ![Clearance between lower case and camera cover](checks/center.svg) | ![Right foot and green liner following the cover](checks/right-foot.svg) |

## Test with cardboard

1. Print single-sided on US Letter in landscape at **Actual Size / 100%**. Check the 100 mm and 50 mm rulers. The front is 214.47 × 76.24 mm. The lower sockets and feet extend below it.
2. Cut A and B from page 1. Glue them to opposite sides of cereal-box card with their tops aligned. Aim for 0.6 mm including the paper. The back guide is mirrored.
3. Check R against the page 3 outline. Tape R, C and L perpendicular to B, matching each blue edge to its line and each short tick to the bottom. The feet are 93 mm apart. Add T for the tight dash corner and P for the power cable.
4. For the depth check, line up the paper pointer on C as shown on page 4. The tip marks the center dash lip, 23.35 mm toward the windshield and 15 mm below the lower rim. The green tips should follow the camera cover. Compare both gaps with the 3 mm strip held alongside.
5. For a sightline check, have a helper hold the card centered with the vehicle parked and off. Check PARK in the top right, the speed and range from your usual driving position. Note any rocking, unequal gaps or clipped text. A side photo with a ruler makes a useful comparison.

Keep the dashboard clear. Remove the mock-up before operating the wheel or moving the car. This is a hand-held visual check and bench prototype. The design lacks verified retention, airbag clearance, steering travel and driver monitoring coverage. See the [EX30 owner's manual](https://www.volvocars.com/static/support-content/pdfs/uk_en-GB_ex30_2024_UM_b715c9c58b848a9d52f1dee0383783f0.pdf#page=113) and [driver monitoring guidance](https://www.volvocars.com/us/support/car/ex30/article/47d2c97fd33effd3c0a8cc3718c999b7-c3a4bab1efeb951fc0a8b09723381172-8664b2fa77a7e089c0a8296870d1a409/).

## Why the gap is there

The feet meet the shroud through 2 mm liners. The case stays clear to allow for scan error, build tolerances and movement. These are nominal distances from one steering position. A higher eye position can hide content even when the case fits.

| Case position | Case to shroud | Case to dash | Glass to shroud |
|---|---:|---:|---:|
| **3° CAD** | **3.07** | **3.06** | **4.70** |
| 3° moved 1 mm toward driver | 2.08 | 3.92 | 3.71 |
| 3° at first contact | 0.00 | 5.06 | 1.63 |
| 4° moved 1 mm toward driver | 2.03 | 3.89 | 3.81 |
| 5° moved 2 mm toward driver | 0.98 | 3.75 | 2.83 |

At [first contact](checks/first-contact.svg), the lower apron touches about 4 mm left of center after 3.10 mm of movement. The [angle study](checks/angle_study.csv) moves only the rigid display, holding lower rim height at 15 mm. Changes would require matching feet and a cable check. The [power section](checks/power.svg) shows a 14 mm straight plug and a 3.5 mm jacket bending 5.5 mm toward the driver, then descending vertically. Check the actual boot and bend radius. The scan cannot establish an internal wiring route.

## CAD and bench parts

- The [assembly](cad/Display_in_EX30.step) includes simplified hardware and uses the original scan coordinates. Import the source EX30.stl and assembly STEP in mm with automatic centering off. The center lip is at (802.2726261, -365.5, 818.03067891). The local axes point toward the driver, right and up respectively. The tilt uses scan vertical.
- Individual [STEP parts](cad) use display coordinates. DXF cuts D, C, P, E and T correspond to L, C, P, R and T on the cardboard. Vertical and Flat layers are comparisons.
- Use the [housing](print/Housing.stl), [two shoes](print/Shoe_pair.3mf), [two liners](print/Liner_pair.3mf) and [desk replica](print/Car_profile.stl) at 100%. The paired files contain the same parts as the single STLs. The case locks use an M3 × 12 flanged button screw and M3 nylon lock nut on each side. Support the assembly by hand over the replica.

## Rebuild

Run from this folder. The viewer needs Node and npm. The STEP and print files open directly. The Python tools were checked with Python 3.12.

```sh
cd viewer
npm ci
npm run build
cd ..
```

Open `build/EX30-fit.html` for the rendered views, interactive sections and sightlines. The 3° view is selected at startup and reset. In **Side sections → Center**, toggle **Compare first contact**. The 6° sightline preview uses the upright lower edge at 15.5 mm. The separate angle study holds the edge at 15 mm.

```sh
python3 -m venv build/venv
source build/venv/bin/activate
python -m pip install -r source/requirements.txt
python source/build.py
python source/cardboard.py
```

The build exports to `build/cad` and checks all 561 assembly pairs. The cardboard script regenerates the PDF from the saved sections. The viewer meshes, templates and measurements describe this revision. Recheck them if you change the geometry.

For 3D orbit, supply the matching 2024 Ultra scan locally. The [scan fingerprint and checks](checks/verification.json) identify the input. The original scan and private photographs are excluded from this repository.

```sh
python source/vehicle.py /path/to/EX30.stl
npm --prefix viewer run build -- --scan
python -m pip install -r source/requirements-checks.txt
python source/verify.py /path/to/EX30.stl
```

The private viewer is `build/EX30-scan-fit.html`. Verification compares the [clearances](checks/clearance_mm.csv) with the STEP and checks [pixel visibility](checks/hidden_pixels.csv) through the scanned wheel. The reference eye is 650 mm toward the driver and 340.6 mm above the lip, with lateral offsets of 0 and ±32 mm. These positions are estimates. The screen examples cover 191.08 × 60.4 mm at 1280 × 400 pixels.
