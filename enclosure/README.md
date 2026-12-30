# EX30 driver display enclosure

The 7.9-inch display leans **3° toward the windshield**. The top sits **3.99 mm** farther from the driver than the bottom. The lower rim sits **13.50 mm above** the center dash lip and **25.10 mm toward the driver**.

[STEP assembly](cad/Display_in_EX30.step) · [Offline viewer](two-feet/EX30-fit.html) · [Cardboard PDF](EX30-cardboard.pdf) · [Assembly guide](two-feet/Assembly.svg)

| Driver view in the 2024 Ultra scan | Display and feet |
|---|---|
| ![PARK visible below the upper wheel rim](viewer/views/3/park.png) | ![Display with two lined feet and the cable between them](viewer/views/3/assembly.png) |

## Check the fit

On a Mac, double-click **EX30 Viewer** in this folder to open Safari. On other platforms, open the downloaded `two-feet/EX30-fit.html` in a browser. It starts on **Driver** at **3°**. Adjust eye height to check the wheel rim against PARK, or select **Case** and **Cable** to see the closest gaps. [Viewer and cardboard instructions](two-feet/README.md)

Each foot includes a **2 mm liner** where it meets the camera cover. Any adhesive counts toward that total. Stacking tape on top of the full liner would change the fit. The cardboard feet include this layer.

The [rear housing](viewer/views/3/back.png) has two banks of six recessed louvers. Each 30 × 3 mm channel slopes down 45° toward the outside. The 5.5 mm deep grille blocks a straight-on view of the electronics. Cooling and water resistance have not been tested.

This is a bench prototype. The feet locate the display without securing it. The scan covers one column position. Retention, driver monitoring, airbag clearance and steering travel remain unverified. [Volvo airbag guidance](https://www.volvocars.com/us/support/car/ex30/article/47d2c97fd33effd3c0a8cc3718c999b7-dc8d1323d325cb39c0a8cc3741ba679c-8664b2fa77a7e089c0a8296870d1a409/47d2c97fd33effd3c0a8cc3718c999b7-bbd2d0ead3267338c0a8cc37502ab65b-8664b2fa77a7e089c0a8296870d1a409/47d2c97fd33effd3c0a8cc3718c999b7-15e4092ad326b207c0a8cc374ca398b0-8664b2fa77a7e089c0a8296870d1a409/)

## Fit in the scan

The [side profile](checks/profile.svg) shows the 3° tilt. The housing has a 4.25 mm relief behind the HDMI opening. The power model uses a 14 mm straight plug and a 3.5 mm cable that curves 5.5 mm toward the driver before dropping vertically. Check the actual plug and bend radius separately.

| Nearest surfaces | Gap |
|---|---:|
| [Case to camera cover](checks/center.svg) | 1.13 mm |
| Glass to camera cover | 2.76 mm |
| [Case to dash](checks/case.svg) | 4.05 mm |
| [Cable to dash](checks/power.svg) | 3.69 mm |
| Straight plug to dash | 6.51 mm |
| Case to wheel | 70.41 mm |
| [Liners to camera cover](checks/right-foot.svg) | Both touch |

With the cable held in shape, the case [first touches the dash](checks/first-contact.svg) after a simulated 7.15 mm straight down. The cable touches first after 4.44 mm toward the windshield, or 2.73 mm in each direction together. The closest corner at rest is farther to the right than the first point of contact when moving down.

The [visibility check](checks/hidden_pixels.csv) uses a centered viewpoint 650 mm toward the driver and 340.6 mm above the lip. The wheel clears the content of all 11 display examples at that height and at the tested heights up to 15 mm higher. At 20 mm higher it covers 11 pixels of PARK. [Night view](viewer/views/3/drive.png) · [Measured gaps](checks/clearance_mm.csv) · [Verification](checks/verification.json)

## CAD and prints

The [assembly](cad/Display_in_EX30.step) and [viewer download](two-feet/EX30-3.step) are identical. Import the assembly and original EX30.stl in millimeters with automatic centering off. The center dash lip is at (802.2726261, -365.5, 818.03067891) in the scan. Local X points toward the driver, Y right and Z up. [Individual STEP parts](cad) use display coordinates.

The six DXFs show side sections through the center (C), foot centers (D and E), power lead (P), closest case corner (T) and first vertical contact (V). The cardboard uses section T for the right foot so that the same rib also checks the closest corner.

Print the [housing](print/Housing.stl), [two shoes](print/Shoe_pair.3mf) and [two liners](print/Liner_pair.3mf) at 100%. The paired files contain the same parts as the individual STLs. Each side uses an M3 × 12 flanged button screw and an M3 nylon lock nut. The [desk replica](print/Car_profile.stl) reproduces the contact area. Support the model by hand.

[Rear view](viewer/views/3/back.png) · [Foot and cable detail](viewer/views/3/shoes.png) · [Build and verification instructions](two-feet/source/README.md)
