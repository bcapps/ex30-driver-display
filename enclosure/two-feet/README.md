# EX30 driver display · Fit check

[Offline viewer](EX30-fit.html) · [STEP assembly](../cad/Display_in_EX30.step) · [One-sheet template](EX30-cardboard.pdf) · [Assembly diagram](Assembly.svg)

## Explore the fit

On macOS, double-click **EX30 Viewer** in the enclosing folder. It opens Safari with the detailed scan if a current local copy exists. Otherwise it opens the shared viewer with simplified wheel, camera and dashboard surfaces. Both use measurements from the original 2024 Ultra scan.

The [offline viewer](EX30-fit.html) opens on **Driver** with the selected screen position fixed. Choose **Original**, **Extended** or **Contoured** without moving the camera. The steering wheel and camera cover are opaque so you can check the sightline. Only the dash is slightly transparent. **Highlight parts** shows the feet in teal, the pads in green and the cable in orange.

Rotate **Assembly** to look through the open back of the dash at the feet. Use **Mount** to separate the parts, or turn on **Cutaway** to see the right foot in the socket. **Case** and **Cable** show the closest gaps. **Fit details** reports the assembled clearances.

**STEP file** saves the assembly for the selected mount. **Cardboard PDF** always uses the original feet. See the [print table](../README.md#one-housing-three-mounts) for individual parts.

## One-sheet cardboard model for the original feet

1. Print one US Letter sheet in landscape at **100%**. Check the 100 mm bar. The cutouts span 234 × 172 mm. Use a finished face about 0.6 mm thick.
2. Cut the face, eight slots and four ribs. Keep both 6 mm tabs on each rib. Start with a slit down each slot and widen only as needed.
3. Flip the face left to right. The order from the back is **R P C L**. Insert each pair of tabs, align the Base marks with the lower edge and tape the ribs square to the face. Trim the tips flush on the front.
4. L and R include the full 2 mm liner allowance, including any adhesive. R also checks the closest case corner. P shows the cable and C shows the center of the housing.
5. With the car parked and off, hold the model by hand behind the camera cover. Check R and P against the dash and look for PARK through the wheel from your usual seat. Remove the model before moving the wheel or driving.

![Rear slot order and side profile](Assembly.svg)

## Measurements in the scan

All measurements are in millimeters. The lower rim is 13.50 mm above the center dash lip in every layout. The top leans toward the windshield as the angle increases. Each gap is the minimum across the 3D surfaces and may be smaller than the gap in a single section.

| Tilt | Original STEP | Top setback | Rim toward driver | Case to cover | Glass to cover | Case to dash | Cable to dash |
|---|---|---:|---:|---:|---:|---:|---:|
| **3°** | [Download](EX30-3.step) | 3.99 | 25.10 | 1.13 | 2.76 | 4.05 | 3.69 |
| 0° | [Download](EX30-0.step) | 0.00 | 25.20 | 1.15 | 2.50 | 3.89 | 3.88 |
| 6° | [Download](EX30-6.step) | 7.97 | 24.90 | 1.16 | 3.11 | 4.33 | 3.45 |
| 10° | [Download](EX30-10.step) | 13.24 | 24.55 | 1.02 | 3.65 | 3.06 | 3.14 |

The case and cable positions are common to all three mounts. These are parked fit models. The scan captures one column position and does not establish vehicle tolerances, retention, cable routing, or clearance through steering travel. Keep the driver camera and airbag deployment space clear. Volvo cautions against mounting objects to the dash, airbag panels or adjacent trim. [Volvo front airbags](https://www.volvocars.com/us/support/car/ex30/article/47d2c97fd33effd3c0a8cc3718c999b7-dc8d1323d325cb39c0a8cc3741ba679c-8664b2fa77a7e089c0a8296870d1a409/47d2c97fd33effd3c0a8cc3718c999b7-bbd2d0ead3267338c0a8cc37502ab65b-8664b2fa77a7e089c0a8296870d1a409/47d2c97fd33effd3c0a8cc3718c999b7-15e4092ad326b207c0a8cc374ca398b0-8664b2fa77a7e089c0a8296870d1a409/) · [Volvo driver alert](https://www.volvocars.com/us/support/car/ex30/article/47d2c97fd33effd3c0a8cc3718c999b7-c3a4bab1efeb951fc0a8b09723381172-8664b2fa77a7e089c0a8296870d1a409/)

[Full measurements](../checks/angle_study.csv) · [Build and verification](source/README.md)
