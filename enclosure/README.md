# EX30 driver display enclosure

The 7.9-inch display leans **3° toward the windshield**. The top sits **3.99 mm** farther from the driver than the bottom. The lower rim sits **13.50 mm above** the center dash lip and **25.10 mm toward the driver**.

[STEP assembly](cad/Display_in_EX30.step) · [Offline viewer](two-feet/EX30-fit.html) · [Cardboard PDF](EX30-cardboard.pdf) · [Assembly guide](two-feet/Assembly.svg)

| Driver view in the 2024 Ultra scan | Display and feet |
|---|---|
| ![PARK visible below the upper wheel rim](viewer/views/3/park.png) | ![Display with two lined feet and the cable between them](viewer/views/3/assembly.png) |

## Check the fit

On a Mac, double-click **EX30 Viewer** to open Safari. Elsewhere, download and open [EX30-fit.html](two-feet/EX30-fit.html). It starts on **Driver**. Pick **Original**, **Extended** or **Contoured**, then open **Mount** to see the feet and slide the parts apart. **Highlight parts** makes it easier to distinguish the feet, pads and cable. **STEP file** saves the assembly for the selected mount. [Viewer and cardboard instructions](two-feet/README.md)

The [rear housing](viewer/views/3/back.png) has two banks of six recessed louvers. Each 30 × 3 mm channel slopes down 45° toward the outside. The 5.5 mm deep grille blocks a straight-on view of the electronics. Cooling and water resistance have not been tested.

Use these prototypes for bench and parked fit checks only. The scan covers one column position. Retention, driver monitoring, airbag clearance and steering travel remain unverified. [Volvo airbag guidance](https://www.volvocars.com/us/support/car/ex30/article/47d2c97fd33effd3c0a8cc3718c999b7-dc8d1323d325cb39c0a8cc3741ba679c-8664b2fa77a7e089c0a8296870d1a409/47d2c97fd33effd3c0a8cc3718c999b7-bbd2d0ead3267338c0a8cc37502ab65b-8664b2fa77a7e089c0a8296870d1a409/47d2c97fd33effd3c0a8cc3718c999b7-15e4092ad326b207c0a8cc374ca398b0-8664b2fa77a7e089c0a8296870d1a409/)

## Fit in the scan

The [side profile](checks/profile.svg) shows the 3° tilt. The [underside](viewer/views/3/underside.png) encloses the HDMI bridge and tapers up 4.25 mm toward the dash. The [USB-C opening](checks/power.svg) is 16.1 × 10.45 mm with rounded corners. The modeled straight plug measures 12.2 × 6.3 × 14 mm, leaving at least 1.75 mm on each side. Its 3.5 mm cable curves 5.5 mm toward the driver before dropping vertically. Check the actual plug and bend radius on the bench.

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

The [main assembly](cad/Display_in_EX30.step) uses the original feet. Import the assembly and original EX30.stl in millimeters with automatic centering off. The center dash lip is at (802.2726261, -365.5, 818.03067891) in the scan. Local X points toward the driver, Y right and Z up. [Individual STEP parts](cad) use display coordinates.

The six DXFs show side sections through the center (C), foot centers (D and E), power lead (P), closest case corner (T) and first vertical contact (V). The cardboard uses section T for the right foot so that the same rib also checks the closest corner.

### One housing, three mounts

Print the [housing](print/Housing.stl) once. Use millimeters at 100% scale. Each 3MF contains a left and a right part, also available as [individual STLs](print). Use a rigid material for the housing and feet and a compliant material for the liners, inserts and side pads. Check supports under the curved arms and keep the nut pockets clear.

| Assembly | Rigid parts | Dry fit | With adhesive |
|---|---|---|---|
| [Original](two-feet/EX30-3.step) | [Shoes](print/Shoe_pair.3mf) | [Liners](print/Liner_pair.3mf) | [Inserts](print/Insert_pair.3mf) |
| [Extended](two-feet/EX30-3-extended.step) | [Longer feet](print/Extended_pair.3mf) | [Longer liners](print/Liner_extended_pair.3mf) | [Longer inserts](print/Insert_extended_pair.3mf) |
| [Contoured](two-feet/EX30-3-contoured.step) | [Cradle halves](print/Cradle_pair.3mf) | [Liners](print/Liner_pair.3mf) + [side pads](print/Side_pad_pair.3mf) | [Inserts](print/Insert_pair.3mf) + [side pads](print/Side_pad_pair.3mf) |

**Choose one stack under each foot.** The assembled STEP and cardboard allow 2 mm total. Use the full 2 mm liner for a dry fit. For an adhesive test, replace it with a 1.6 mm insert and 0.20 mm double-sided film on each curved face. Adding tape to a full liner raises the screen. Verify the actual thickness, bonding and removal on a sample first.

The extended footprint measures 28 × 12.5 mm in plan instead of 28 × 9.25 mm. Original and contoured share a footprint. One pair of loose liners can serve both during dry fits. Print a separate pair of inserts for each bonded mount.

### Bench assembly

Connect the HDMI bridge to the display and Pi before fitting them into the housing. Leave power unplugged. Hold the top of the display about 15° out from the housing and guide the lower edge in first. Once the bridge is in its pocket, swing the top into place. Stop if anything catches. Seat the bushings against the posts before fitting the rear screws and washers. Test the USB-C plug straight up from below before attaching the feet.

1. Keep left and right as seen from the driver’s seat. Each mount takes two M3 × 12 flanged button screws and two M3 nylon lock nuts (5.5 mm across flats, 4 mm high). Load the nuts into the tops of the feet with the nylon collars toward the center.
2. For **Contoured**, attach each side pad to the inside of its printed arm only. Leave its camera-facing surface bare. Slide a third lock nut into the open end of the left crossbar, collar down. Bring the halves together from the sides, seat the right tongue in the left channel and fit a third M3 × 12 screw from above with a 2 mm hex key. The screw joins the halves. It does not pull the feet down. Stop if the joint needs force or the cover flexes.
3. Lower the housing onto both keys, guide the power lead past the crossbar if present and install the two side screws from the outside. Check for rocking and cable contact while supporting the display by hand. The [desk replica](print/Car_profile.stl) checks the seats under the feet only. It omits the sides where the cradle wraps around.

[Rear view](viewer/views/3/back.png) · [Foot and cable detail](viewer/views/3/shoes.png) · [Build and verification instructions](two-feet/source/README.md)
