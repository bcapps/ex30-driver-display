# EX30 Driver Display

A small instrument panel for the Volvo EX30. A read-only Android Automotive app sends vehicle readings over Bluetooth Classic to a Raspberry Pi, which draws the instruments locally. Driving needs no internet connection, Wi-Fi hotspot or OBD adapter.

![Night driving view with speed in the center, range and battery on the left, and gear and power on the right](docs/live-mph.png)

[Setup guide](SETUP.md) · [Display enclosure](enclosure/) · [Day and night previews](docs/driving-states.png) · [Charging states](docs/parked-charge-states.png) · [Vehicle signals](ex30-companion-aaos/docs/properties.md)

## Connect the display

1. [Install the car app](SETUP.md#install-the-car-app) on the EX30’s center screen.
2. [Set up the Pi](SETUP.md#set-up-the-pi) with an HDMI screen and Raspberry Pi OS Lite. The installer includes wireless driver display updates.
3. [Pair in Park](SETUP.md#pair-in-park), wait for SD card protection to finish and [restart the Pi](SETUP.md#finish-setup). Check that live readings return.

The app reconnects when the center screen wakes. It closes the connection and stops reading the car when the screen turns off. If the car forgets the pairing, use [Re-pair display](docs/display-help.md#re-pair-from-the-car). The Pi shows a one-time code and uses Bluetooth LE for this recovery step.

## What the display shows

| View | Behavior |
| --- | --- |
| [Welcome](docs/welcome-night.png) | The first stationary Park reading after wake shows the greeting, range, battery and optional odometer. [READY](docs/ready-night.png) appears briefly on the first shift into Drive or Reverse. The app infers this cue from gear and speed. |
| [Driving](docs/calm-day.png) | Speed follows the car’s display speed and unit. Range uses the car’s separate distance unit. The selected gear and parking brake appear independently. Turn arrows follow the lamp signals when available. |
| [This drive](docs/this-drive.gif) | After at least 100 m, returning to Park brings up distance, elapsed time and, when available, efficiency in mi/kWh or kWh/100 km. The card stays until you shift, plug in or the display sleeps. |
| [Battery](docs/battery-temperature-states.png) | Range and charge round down. The battery icon changes at 15%, 10% and 5%. A snowflake indicates a battery pack below 0°C. |
| [Power](docs/driving-states.png) | The vertical bar uses signed battery power to show energy use and regeneration. Its scale is fixed. The car’s available power and braking limits are separate measurements. |
| [Charging](docs/charging-night.png) | Range and Power stay beneath the percentage. Status and Done in appear on the right. The tick marks the charge target. The plug follows the cable connection independently of charging status. |

![Charging with range and power under the battery percentage and an estimate beside it](docs/charging-day.png)

**Power** shows whole kW entering the battery. Brief fluctuations are filtered, and the value can differ from the charger or center screen. **Done in** uses the EX30’s estimate. An interrupted session clears the time until the car provides a new one. [Charging signals and units](ex30-companion-aaos/docs/properties.md)

Use the car’s own instruments for warnings and current speed. This panel can briefly hold a reading through a data gap. Vehicle permissions and available signals vary. We have no verified reading for cable unlock, scheduled charging, recognized road signs or Pilot Assist.

## Troubleshooting

- **Dark screen** — A parked disconnect puts the panel to sleep. The Pi keeps listening while powered and wakes on the next snapshot. [Startup and connection checks](docs/display-help.md#checking-the-display)
- **Missing reading** — Check the app’s vehicle permissions. Speed and power tolerate a five-second gap independently. Longer gaps leave a dash for speed or hide power without interrupting the other instruments.
- **Power use while parked** — Open [More info](docs/vehicle-stats.png) for connection timing, uptime and activity during the last pause. The Pi draws power separately. [How to read the counters](docs/display-help.md#connection-and-uptime)
- **Driver display updates** — The car app sends [signed updates](SETUP.md#update-the-driver-display) automatically over Bluetooth while stopped in Park. They take effect the next time the display powers on.

## Development

[Build and test locally](docs/development.md) to run the tests, make a debug APK or preview the dashboard with simulated readings. When you’re ready to release, [sign and package a dashboard update](docs/publishing.md).

| Task | Start here |
| --- | --- |
| Add or verify a car reading | [Permissions](ex30-companion-aaos/docs/permissions.md), [property list](ex30-companion-aaos/app/src/main/java/com/ex30companion/PropertyCatalog.kt), [subscriptions](ex30-companion-aaos/app/src/main/java/com/ex30companion/CarPropertyService.kt) and [state](ex30-companion-aaos/app/src/main/java/com/ex30companion/VehicleStateRepository.kt) |
| Trace a reading to the Pi | [Wire mapping](ex30-companion-aaos/app/src/main/java/com/ex30companion/WireFieldMapper.kt), [Bluetooth protocol](ex30-companion-aaos/pi_bridge/protocol.md) and [snapshot reader](display/stream.py) |
| Check a trip estimate | [Trip calculation](ex30-companion-aaos/app/src/main/java/com/ex30companion/TripMeter.kt) and [signal requirements](ex30-companion-aaos/docs/properties.md#this-drive) |
| Change the instruments | [Drawing and transitions](display/cluster.py), [display lifecycle](display/dashboard.py) and [preview data](display/preview.py) |
| Investigate pairing or startup | [Android connection](ex30-companion-aaos/app/src/main/java/com/ex30companion/BridgeClient.kt), [Pi receiver](display/bluez.py), [installer](display/install.sh) and [Pi startup](display/early-boot/README.md) |

Based on [ifmeidan’s EX30 driver display](https://github.com/ifmeidan/ex-30-driver-display). The [MIT license](LICENSE) covers the project code. The bundled Volvo Novum fonts have their own [copyright notice](display/fonts/NOTICE).
