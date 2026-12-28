# EX30 Driver Display

A small instrument panel for the Volvo EX30. A read-only Android Automotive app sends vehicle readings over Bluetooth Classic to a Raspberry Pi, which draws the instruments locally. Driving needs no internet connection, Wi-Fi hotspot or OBD adapter.

![Night driving view with speed in the center, range and battery on the left, and gear and power on the right](docs/live-mph.png)

[Setup guide](SETUP.md) · [Day and night previews](docs/driving-states.png) · [Charging states](docs/parked-charge-states.png) · [Vehicle signals](ex30-companion-aaos/docs/properties.md)

## Connect the display

1. [Install the Pi software](SETUP.md#raspberry-pi) on a Raspberry Pi with Bluetooth Classic, a screen and 64-bit Raspberry Pi OS Lite. The Pi displays its name for pairing.
2. [Install the Android app](SETUP.md#android-automotive). In Park, open **EX30 Driver Display**, tap **Find display** and grant the requested permissions.
3. Select the name shown on the Pi and approve Android’s pairing request. On Raspberry Pi OS, leave the Pi powered while it saves the pairing and prepares the SD card for read-only operation.

The app reconnects when the center screen wakes. It closes the connection and stops reading the car when the screen turns off. If the car forgets the pairing, use [Re-pair display](SETUP.md#re-pair-from-the-car). The Pi shows a one-time code and uses Bluetooth LE for this recovery step.

## What the display shows

| View | Behavior |
| --- | --- |
| [Welcome](docs/welcome-night.png) | The first stationary Park reading after wake shows the greeting, range, battery and optional odometer. [READY](docs/ready-night.png) appears briefly on the first shift into Drive or Reverse. The app infers this cue from gear and speed. |
| [Driving](docs/calm-day.png) | Speed follows the car’s display speed and unit. Range uses the car’s separate distance unit. The selected gear and parking brake appear independently. Turn arrows follow the lamp signals when available. |
| [One Pedal Drive](docs/one-pedal-drive.gif) | A brief panel shows Off, Low or High when the car reports a change. The EX30’s braking signal can disagree with the setting on the center display. [Check the readings in Park](ex30-companion-aaos/docs/properties.md#parked-diagnostics). |
| [This drive](docs/this-drive.gif) | After at least 100 m, returning to Park brings up distance, elapsed time and, when available, efficiency in mi/kWh or kWh/100 km. The card stays until you shift, plug in or the display sleeps. |
| [Battery](docs/battery-temperature-states.png) | Range and charge round down. The battery icon changes at 15%, 10% and 5%. A snowflake indicates a battery pack below 0°C. |
| [Power](docs/driving-states.png) | The vertical bar uses signed battery power to show energy use and regeneration. Its scale is fixed. The car’s available power and braking limits are separate measurements. |
| [Charging](docs/charging-night.png) | Range and Power stay beneath the percentage. Status and Done in appear on the right. The tick marks the charge target. The plug follows the cable connection independently of charging status. |

![Charging with range and power under the battery percentage and an estimate beside it](docs/charging-day.png)

**Power** shows whole kW entering the battery. Brief fluctuations are filtered, and the value can differ from the charger or center screen. **Done in** uses the EX30’s estimate. An interrupted session clears the time until the car provides a new one. [Charging signals and units](ex30-companion-aaos/docs/properties.md)

Use the car’s own instruments for warnings and current speed. This panel can briefly hold a reading through a data gap. Vehicle permissions and available signals vary. We have no verified reading for cable unlock, scheduled charging, recognized road signs or Pilot Assist.

## Troubleshooting

- **Dark screen** — A parked disconnect puts the panel to sleep. The Pi keeps listening while powered and wakes on the next snapshot. [Startup and connection checks](SETUP.md#checking-the-display)
- **Missing reading** — Check the app’s vehicle permissions. Speed and power tolerate a five-second gap independently. Longer gaps leave a dash for speed or hide power without interrupting the other instruments.
- **Power use while parked** — The [setup footer](docs/setup-night.png) shows connection timing, uptime and activity during the last pause. The Pi draws power separately. [How to read the counters](SETUP.md#connection-and-uptime)
- **Updating the Pi** — Check the [SD card protection steps](SETUP.md#updates-and-replacement-pairing) before installing changes. The [early boot spinner](SETUP.md#early-hdmi-on-a-pi-4-with-packed-startup) is part of the packed boot image.

## Development

| Task | Start here |
| --- | --- |
| Add or verify a car reading | [Permissions](ex30-companion-aaos/docs/permissions.md), [property list](ex30-companion-aaos/app/src/main/java/com/ex30companion/PropertyCatalog.kt), [subscriptions](ex30-companion-aaos/app/src/main/java/com/ex30companion/CarPropertyService.kt) and [state](ex30-companion-aaos/app/src/main/java/com/ex30companion/VehicleStateRepository.kt) |
| Trace a reading to the Pi | [Wire mapping](ex30-companion-aaos/app/src/main/java/com/ex30companion/WireFieldMapper.kt), [Bluetooth protocol](ex30-companion-aaos/pi_bridge/protocol.md) and [snapshot reader](display/stream.py) |
| Check a trip estimate | [Trip calculation](ex30-companion-aaos/app/src/main/java/com/ex30companion/TripMeter.kt) and [signal requirements](ex30-companion-aaos/docs/properties.md#this-drive) |
| Change the instruments | [Drawing and transitions](display/cluster.py), [display lifecycle](display/dashboard.py) and [preview data](display/preview.py) |
| Investigate pairing or startup | [Android connection](ex30-companion-aaos/app/src/main/java/com/ex30companion/BridgeClient.kt), [Pi receiver](display/bluez.py), [installer](display/install.sh) and [early boot](display/early-boot/) |

Run the checks from the repository root with the [Android build tools](SETUP.md#android-automotive) and the Pi’s Python dependencies installed. The renderer uses Cairo, PyGObject and Pango 1.56 or newer. The Bluetooth and dashboard tests also need Python D-Bus.

```sh
./ex30-companion-aaos/gradlew -p ex30-companion-aaos :app:verifyReadOnly :app:testDebugUnitTest :app:assembleDebug
PYTHONPATH=display python3 -m unittest discover -s display/tests
python3 display/preview.py night /tmp/ex30-night.png --gear D
python3 display/preview.py day /tmp/ex30-charging.png --charging
```

The previews use simulated readings and the same renderer as the Pi. For hardware checks, verify startup, reconnect, charging and screen sleep on a paired display. [Android app and release instructions](ex30-companion-aaos/README.md)

Based on [ifmeidan’s EX30 driver display](https://github.com/ifmeidan/ex-30-driver-display). The [MIT license](LICENSE) covers the project code. The bundled Volvo Novum fonts have their own [copyright notice](display/fonts/NOTICE).
