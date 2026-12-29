# EX30 driver display enclosure

**10° +1 mm** is the working fit for the 7.9-inch display and Pi 4B. The lower rim sits **14.50 mm above** the center dash lip and **24.55 mm toward the driver**. The top leans 13.24 mm toward the windshield relative to the lower rim.

[STEP assembly](cad/Display_in_EX30.step) · [Offline viewer](two-feet/EX30-fit.html) · [Cardboard PDF](EX30-cardboard.pdf) · [Assembly guide](two-feet/Assembly.svg)

| Driver view in the 2024 Ultra scan | Display and feet |
|---|---|
| ![PARK in the upper right just below the wheel rim](viewer/views/10-high/park.png) | ![Display with two lined feet and the cable between them](viewer/views/10-high/assembly.png) |

## Test the fit

**Print page 1 only** on US Letter landscape at 100%. Check the 100 mm bar before cutting. The face has ten slots for the five pairs of tabs. Insert the ribs from the back in the order **R T P C L**, align their Base marks with the bottom edge, and trim the tabs flush on the front. Page 2 has optional regular 10° and 8° ribs for the same face. [Cardboard instructions and comparison measurements](two-feet/README.md)

With the car parked and off, hold the mock-up by hand. Check the point on C against the center dash lip, then remove the point at the dashed line. Check PARK from your normal seat, the case near T and the cable near P. Remove the mock-up before adjusting the wheel or driving.

This is a bench prototype. The feet locate the display without securing it. The scan covers one column position. Retention, driver monitoring, airbag clearance and steering travel remain unverified. [Volvo airbag guidance](https://www.volvocars.com/us/support/car/ex30/article/47d2c97fd33effd3c0a8cc3718c999b7-dc8d1323d325cb39c0a8cc3741ba679c-8664b2fa77a7e089c0a8296870d1a409/47d2c97fd33effd3c0a8cc3718c999b7-bbd2d0ead3267338c0a8cc37502ab65b-8664b2fa77a7e089c0a8296870d1a409/47d2c97fd33effd3c0a8cc3718c999b7-15e4092ad326b207c0a8cc374ca398b0-8664b2fa77a7e089c0a8296870d1a409/)

## Fit in the scan

The [profile](checks/profile.svg) shows the 10° tilt. Each foot meets the camera cover through a 2 mm liner. The housing has a 4.25 mm relief behind the HDMI opening. The power model uses a 14 mm straight plug and a 3.5 mm cable that curves 5.5 mm toward the driver before dropping vertically. Check the actual plug and bend radius separately.

| Nearest surfaces | Gap |
|---|---:|
| [Case to camera cover](checks/center.svg) | 1.15 mm minimum, 1.42 mm at center |
| Glass to camera cover | 3.79 mm |
| [Case to dash](checks/first-contact.svg) | 4.01 mm |
| [Cable to dash](checks/power.svg) | 3.60 mm |
| [Liners to camera cover](checks/right-foot.svg) | Both touch |

In a straight translation with the cable held in shape, the case reaches the dash after 4.24 mm down. The lead reaches it after 4.28 mm toward the windshield or 2.68 mm in each direction together. These are simulated contact points.

The [centered sightline check](checks/hidden_pixels.csv) uses a viewpoint 650 mm toward the driver and 340.6 mm above the lip. All 11 examples clear the wheel there. Raising the viewpoint 10 mm hides 16 pixels at the upper edge of PARK. [Night view](viewer/views/10-high/drive.png) · [Measured gaps](checks/clearance_mm.csv) · [Verification](checks/verification.json)

## CAD and prints

The [assembly](cad/Display_in_EX30.step) and [viewer download](two-feet/EX30-10-high.step) are identical. Import the assembly and original EX30.stl in millimeters with automatic centering off. The center dash lip is at (802.2726261, -365.5, 818.03067891) in the scan. Local X points toward the driver, Y right and Z up. [Individual STEP parts](cad) use display coordinates. DXFs show local X and Z at stations D, C, P, T and E, corresponding to L, C, P, T and R on the cardboard.

Print the [housing](print/Housing.stl), [two shoes](print/Shoe_pair.3mf) and [two liners](print/Liner_pair.3mf) at 100%. The paired files contain the same parts as the individual STLs. Each side uses an M3 × 12 flanged button screw and an M3 nylon lock nut. The [desk replica](print/Car_profile.stl) reproduces the contact area. Support the model by hand.

[Rear view](viewer/views/10-high/back.png) · [Foot and cable detail](viewer/views/10-high/shoes.png) · [Build and verification instructions](two-feet/source/README.md)
