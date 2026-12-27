# EX30 Driver Display

A Bluetooth instrument display for the Volvo EX30. A read-only Android Automotive app sends readings directly to a Raspberry Pi. The instruments follow the layout of the **EX90 Calm** display, with the EX30’s light theme and a darker EX90-style night theme.

![Day preview with range and battery on the left, a centred speed of zero and Park on the right](docs/calm-day.png)
![Night preview of the same instruments](docs/calm-night.png)

The previews use the Pi renderer with simulated readings. The individual frames are 1920 × 480. Speed uses **Volvo Novum Regular with tabular lining digits**. The EX30 emulator ships Novum Regular 2.001 at `/product/fonts/VolvoNovum-Regular.ttf`. The launcher and System UI contain identical copies. Its tabular 8 and 0 are 530 and 510 font units wide and both are 712 units tall. At the 139-pixel height in Volvo’s published EX30 Calm view, those outlines predict widths of 103.5 and 99.6 pixels. The image measures 104 and 100. The 12-pixel gap comes from the image. The factory screen’s exact text-style declaration on retail 2.x remains unverified. [Volvo’s EX30 Calm view](https://www.volvocars.com/uk/cars/ex30-electric/features/) · [Volvo’s archived EX30 emulator catalog](https://web.archive.org/web/20260903221015id_/https://developer.volvocars.com/sdk/volvo-sys-img.xml)

Speed is centred and occupies about 34% of the wide panel’s height, following the EX90 photograph. Its digit width and spacing follow the EX30 top strip. The gear column uses Novum SemiLight and Medium. [Volvo’s EX90 photograph, p. 43](https://www.volvocars-news.ch/wp-content/uploads/2022/12/Volvo_FTM_2_2022_DE.pdf#page=43)

Range and battery charge sit together on the left of the driving screen, balancing the gears and power meter on the right. The welcome screen puts these readings on the right. Both screens use large Novum Regular range digits above the battery icon and SemiLight percentage. The design draws on a [production EX90 road test](https://www.tagtik.co.uk/news/volvo-ex90-7-seater-electric-suv-in-long-distance-stress-test) and the increased text sizes [reported by EX30 drivers](https://www.reddit.com/r/ex30/comments/1o7n77n/) after [Volvo updated Calm view](https://www.volvocars.com/us/support/car/ex30/software-release-notes/). [Driving states in both themes](docs/driving-states.png)

The emulator’s decoded `activity_charging.xml` specifies 136 sp and 40 sp for its charging settings page. The top strip’s own font weight remains unverified. Volvo’s image shows a percent sign about 16–17 pixels tall beside 23-pixel numerals. The compact battery and charge target readings use Novum’s shorter percent glyph at 72% of the digits’ visible height and align their bottoms. [Volvo’s EX30 Calm view](https://www.volvocars.com/uk/cars/ex30-electric/features/)

The Pi app loads Volvo Novum Regular, SemiLight and Medium directly from [display/fonts](display/fonts). It draws the instruments and previews locally. Android sends a complete snapshot of vehicle readings as soon as Bluetooth connects. The fonts retain their [original copyright](display/fonts/NOTICE).

## Connect

Android 0.1.5 uses the same Bluetooth snapshot format as 0.1.4. If the Pi runs 0.1.4, update just the car app and keep the existing pairing.

1. Install the Pi display on a Raspberry Pi with Bluetooth Classic and an attached screen.
2. Open **EX30 Driver Display** on the parked car and tap **Find display**. Grant the vehicle and Nearby devices permissions Android requests.
3. Select the **EX30 Display** name shown on the Pi and approve Android’s pairing dialog. The Pi needs only its screen. Subsequent trips reuse the saved bond. On Raspberry Pi OS, the first connection also prepares the SD card for read-only operation starting at the next boot.

After the first pairing, **Re-pair display** lets you recover the connection with a one-time code shown on the Pi. If you reinstall the app, **Find display** can also locate a Pi that remembers its pairing. [Re-pair from the car](SETUP.md#re-pair-from-the-car)

No Wi-Fi password, camera, OBD adapter or internet connection is needed for the drive. This fork has its own Android application ID. See the installation and build steps, including retail installation availability. [Setup guide](SETUP.md)

The parked setup screen shows the live connection above the controls. The footer shows connection times, app uptime and activity during the last pause. [Reading the diagnostics](SETUP.md#connection-and-uptime) · [Day](docs/setup-day.png) · [Night](docs/setup-night.png)

## What appears on screen

| Instrument | Source and behavior |
| --- | --- |
| Speed | Calibrated display speed in the car’s selected unit. A dash replaces a missing reading or one that is three seconds old, even if the other instruments are still updating. |
| Range | The car’s remaining-range estimate in miles or kilometres. Distance and speed units are independent. |
| Battery | Percentage calculated from remaining energy and usable capacity, with nominal capacity as a fallback. The battery icon and charging bolt change from neutral to amber at 15%, orange at 10%, and red at 5%. The car’s low-energy flag can also turn it amber. |
| Cold battery | A snowflake appears beside the battery percentage when the car reports a pack temperature below 0°C (32°F). |
| Gear and parking brake | A circle highlights the current gear. The column reads R P D in Park and R N D otherwise. Red **PARK** at the upper right follows the parking brake independently of gear. |
| Turn signals | Green arrows above the instruments follow the actual lamp pulses, including both arrows for hazards. They appear on any active face when the car supplies the reading. |
| Power and charging | A signed battery-power bar estimates draw and regeneration. A plug appears below the gears when the car reports a connected cable. The factory meter’s available-power limits and friction-brake section require more signals. |
| Day and night | The app sends AAOS’s current appearance, including changes while the setup screen is closed. The cabin night flag is a fallback. |

A missing speed displays a dash. Each snapshot replaces all the previous readings. If the car goes silent for three seconds, the Pi clears the instruments. After a parked disconnect, the screen goes dark and wakes on the next snapshot. The photograph’s recognized speed-limit sign, automatic-wiper indicator and position lamps are left empty because this app has no verified read for their factory states. Use the car’s instruments for warnings. [Vehicle signals](ex30-companion-aaos/docs/properties.md)

## Welcome

![Night welcome screen with Hello and the starting prompt on the left, and live range and battery on the right](docs/welcome-night.png)

When the car first reports Park and zero speed after waking, the display fades in “Hello” and a short starting prompt. Range and battery appear on the right in the car’s units against a plain background. The 320 ms fade is this project’s timing. [EX90 dashboard walk-through](https://www.youtube.com/watch?v=7fxO3fzyoW0&t=892s) · [Volvo’s starting instructions](https://www.volvocars.com/uk/support/car/ex90/article/47d2c97fd33effd3c0a8cc3718c999b7-58bf8ef6ce7e618dc0a8b04a2f79ccf2-8664b2fa77a7e089c0a8296870d1a409/47d2c97fd33effd3c0a8cc3718c999b7-4e78107d596eb7b6c0a8b0970bdcd43f-8664b2fa77a7e089c0a8296870d1a409/) · [Welcome in daylight](docs/welcome-day.png) · [Animated transition](docs/welcome-to-drive.gif)

Selecting D, R or N, or detecting motion, starts a 320 ms crossfade. The greeting, starting prompt and optional odometer fade down four pixels as the driving instruments appear. Range and battery crossfade from right to left while the gear and other indicators stay in place and update live. The car app remembers that driving has started across Bluetooth reconnects and later stops in Park. The driver display follows the center screen’s power state, including in accessory mode and while charging. A screen wake rearms the greeting.

On the first shift from Park into Drive or Reverse, a small green **READY** in regular weight appears beneath the battery percentage, aligned with the left edge of the range. It clears above 5 km/h (about 3 mph) or when you select Park or Neutral and stays off at traffic lights. The app infers this cue from gear and speed. The 5 km/h cutoff is our interpretation of Volvo’s “walking pace.” [EX90 starting sequence](https://www.volvocars.com/us/support/car/ex90/article/47d2c97fd33effd3c0a8cc3718c999b7-4e78107d596eb7b6c0a8b0970bdcd43f-8664b2fa77a7e089c0a8296870d1a409/) · [Day preview](docs/ready-day.png) · [Night preview](docs/ready-night.png)

When the car shares its odometer, a small total-distance reading appears beneath the range and battery on the welcome screen. It uses the car’s distance unit and disappears with the greeting. Mileage and turn-signal access are independent and optional. Retail EX30 availability remains unverified. [Android odometer property](https://developer.android.com/reference/android/car/VehiclePropertyIds#PERF_ODOMETER) · [Android turn-signal lamp state](https://developer.android.com/reference/android/car/VehiclePropertyIds#TURN_SIGNAL_LIGHT_STATE)

## Charging

![Charging at 64 percent, with 384 km of range, 1 h 15 min remaining, 22 kW into the battery, and a 90 percent target](docs/charging-day.png)

The [EX60 charging display](https://www.reddit.com/r/VolvoEX60/comments/1yu60k7/speeeeed/) inspired the large percentage on the left, with range beneath it and charging status alongside. At 1920 × 480, the digits and percent sign are about 108 pixels tall. The bar spans 61% of the instrument face’s height. Its width shows the current charge. The target label and vertical line move along the same scale. Only active charging pulses and shows the available time estimate and net kW. [EX90 charging illustration](https://www.volvocars.com/media/support-content/img2bd25bed8087ea7ac0a801f2015637bf_1_--_--_SVG.png) · [Dark mode](docs/charging-night.png)

A connected cable with no charge state shows **Plugged in** unless parked power readings indicate charging. An explicit idle state with a cable shows **Waiting**. Both use a steady neutral bar. **Done** uses steady green and **Charging fault** uses steady red with “Charging interrupted” underneath. Both require an explicit report. The target can be below 100%. Selecting D, R or N or detecting motion restores the driving instruments immediately. [EX90 status guide](https://www.volvocars.com/us/support/car/ex90/24w36/article/47d2c97fd33effd3c0a8cc3718c999b7-a27aa276ce5ec813c0a8b04a2b2eb5e5-8664b2fa77a7e089c0a8296870d1a409/47d2c97fd33effd3c0a8cc3718c999b7-1b7fb6d0ce5f8953c0a8b04a77d5ba32-8664b2fa77a7e089c0a8296870d1a409/a3d4c324d33d417cc0a8cc37744d76ea-ec8b59f1d33539aec0a8cc374c819eab-8664b2fa77a7e089c0a8296870d1a409/a3d4c324d33d417cc0a8cc37744d76ea-ec8b59f1d33539aec0a8cc374c819eab-f0a1926ca35316b9c0a8b04a6f1985b3/) · [EX30 status guide](https://www.volvocars.com/us/support/car/ex30/article/a3d4c324d33d417cc0a8cc37744d76ea-ec8b59f1d33539aec0a8cc374c819eab-77f3800cb793a946c0a8b05d49c187d2/) · [Charging signals and availability](ex30-companion-aaos/docs/properties.md)

The Pi uses the EX30 illustration’s green (`#2b7e49`) at night and a brighter shade (`#3aaa62`) by day. Exact colours and spacing are approximations. The car app has no verified signals for scheduled charging, payment authorization or a specific fault cause. [Fault preview at 82%](docs/fault-night.png)

Volvo documents low-charge warnings at 15%, 10%, 5%, and 0%. The amber, orange and red bands are this display’s interpretation of those milestones. The pack snowflake uses Android’s average battery temperature and Volvo’s published freezing threshold. Volvo’s factory sensor selection and exact low-charge colors on a retail 2.x strip remain unverified. [EX30 release notes](https://www.volvocars.com/us/support/car/ex30/software-release-notes/) · [Volvo’s cold-battery indicator](https://www.volvocars.com/us/support/car/ex30/article/f558786dce01385ec0a8b04a5cd4f99b-382ed7f148ede59fc0a8004a48515dfc-d5ea19374a848da4c0a8b097474f8a2b/)

Volvo places the clock, outside temperature and cold-air snowflake in the EX90’s center touchscreen status bar. The Pi follows the EX90 instrument panel’s placement of the cold-battery snowflake beside the charge percentage. [EX90 center display symbols](https://www.volvocars.com/en-ca/support/car/ex90/article/fa683eafd4b47850c0a8cc3708e5f447-7c728792d3b6ebc6c0a8cc373f75534a-8664b2fa77a7e089c0a8296870d1a409/) · [EX90 battery meter](https://www.volvocars.com/en-ca/support/car/ex90/article/47d2c97fd33effd3c0a8cc3718c999b7-d88cae054b0cabbbc0a8b09745ef70a6-8664b2fa77a7e089c0a8296870d1a409/)

Day is on the left and night on the right. The examples show a warm battery at 15% and a cold battery at 10%, 5% and 0%. [Battery indicator detail](docs/battery-temperature-detail.png)

![Battery warning colours and cold pack indicator](docs/battery-temperature-states.png)

![Plugged in, waiting, charging, done and charging fault in both themes](docs/parked-charge-states.png)

## Verification

For 0.1.4, two Android Automotive emulators exchanged snapshots over paired Bluetooth radios. Pausing vehicle updates cleared speed after three seconds while other readings and the connection stayed live. Turning the screen off with a simulated charge cable attached closed the link and stopped speed and power subscriptions. They resumed on wake. The Pi parser also replayed snapshots captured from that link. Battery use and sleep behavior still need a check on the car.

Tested with Google’s Android 15 Automotive emulator and a separate ARM64 Linux VM running BlueZ and the Pi receiver. The two systems paired over virtual Bluetooth radios with Wi-Fi disabled. The display followed active charging and day/night changes. It also recovered after an Android reboot and a receiver restart, and cleared a frozen speed reading in about three seconds before reconnecting. The renderer tests cover wide and 16:9 screens. The 0.1.2 renderer and snapshot receiver passed their tests on a physical Pi with simulated readings. Live readings from a retail EX30 still need verification with this release. [Preview with 60 mph, 100 mi of range and 90% charge](docs/live-mph.png)

After the emulated car forgot its display, the Pi rejected an incorrect screen code. Entering the correct code and approving Android’s Bluetooth request restored the live instruments with a fresh Classic pairing. A separate Raspberry Pi OS test verified that recovery allows one writable boot and that a replacement key persisted across the next read-only boot.

The welcome flow was also exercised over the paired virtual radios. Selecting a driving gear dismissed the greeting, reconnecting in Park kept the driving instruments, and turning the center screen off and back on restored the greeting.

On the Android 15 Automotive emulator, the Bluetooth link stayed live through accessory mode, unplugging and turning off the secondary display. Turning off the center screen alone released all vehicle subscriptions, even with a cable attached. The service stayed idle through a restart until the screen woke. The Pi display loop separately cleared and restored the screen over local test sockets. HDMI standby and wake still need a check on the physical panel.

On Google’s API 35 Automotive emulator, the vehicle layer reported a zero odometer, but the app had no mileage access. The turn-lamp property was absent. Setup still reached Bluetooth discovery. For the visible cases, the Pi renderer replayed simulated left, right, hazard, off and missing readings from the Android mapper in both themes at 1280 × 400.

## Project

The car app lives in `ex30-companion-aaos/`. The Pi kiosk, renderer and installer live in `display/`. The original `ex30-companion-runner/` remains in the shared history and source tree for upstream merges. This fork’s installer launches the Bluetooth kiosk. [Original project by ifmeidan](https://github.com/ifmeidan/ex-30-driver-display)

The EX30 day and night images informed the palettes. The night background was darkened to approximate the EX90 photo. The colours on any individual panel depend on its calibration. [Volvo EX90 Calm manual](https://www.volvocars.com/static/support-content/pdfs/uk_en-GB_ex90_2025_UM_56de2ae2718076a243a7173854585416.pdf) · [EX30 day reference](https://www.volvocars.com/uk/cars/ex30-electric/features/) · [EX30 night reference](https://www.vosautobedrijven.nl/modellen/volvo-ex30/)
