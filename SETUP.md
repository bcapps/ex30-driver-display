# Setup

The Android app sends [vehicle readings](ex30-companion-aaos/pi_bridge/protocol.md) to the Pi over Bluetooth Classic.

## Raspberry Pi

Start with 64-bit Raspberry Pi OS Lite (Trixie or later), Bluetooth Classic on the Pi, a connected display and working internet for package installation. The installer uses the screen mode selected by Raspberry Pi OS. The layout is designed for a wide panel such as 1920 × 480 and scales uniformly to fit.

```sh
git clone https://github.com/bcapps/ex30-driver-display.git
cd ex30-driver-display
sudo sh display/install.sh
```

The installer copies the bundled Volvo Novum fonts to `/opt/ex30-display/fonts/`. Only the display app loads them. It also creates the unprivileged `ex30-display` service user. On a single HDMI panel the dashboard uses native KMS when available. Cage and GTK provide a fullscreen fallback. For a panel mounted sideways, set `Environment=EX30_ROTATION=90` in the `[Service]` section of an `ex30-display.service` drop-in. The angle is clockwise and supports 0, 90, 180 or 270 degrees.

On a dedicated Pi that has finished Imager provisioning, you can skip cloud-init on future boots by running `sudo touch /etc/cloud/cloud-init.disabled` on the writable system. Restoring cloud-init requires removing that file on the writable system.

The screen shows a name such as **EX30 Display A1B2**. A fresh display is discoverable for three minutes. Restart the display to open a new window if setup takes longer.

## Android Automotive

The fork’s package is `com.bcapps.ex30display`. It needs AAOS API 32 or later and Bluetooth Classic. Build with Android SDK Platform 36 and JDK 17 or 21.

```sh
cd ex30-companion-aaos
./gradlew :app:assembleDebug
```

The APK is `app/build/outputs/apk/debug/app-debug.apk`. Use ADB on an Automotive emulator or a development head unit that supports it.

```sh
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

On a retail EX30, enrolled testers can install or update EX30 Driver Display through Google Play’s Android Automotive OS internal testing track. Use the tester’s Google account in the car. [Internal test](https://play.google.com/apps/testing/com.bcapps.ex30display)

## First pairing

1. With the car parked, open **EX30 Driver Display** and tap **Find display**.
2. Approve the permissions Android shows. Android can group vehicle speed under location, energy under car information and Bluetooth under nearby devices. On cars that offer exterior-light or mileage access, you can grant each to enable the turn arrows or welcome odometer. Pairing works if you decline either.
3. Select the exact name displayed on your Pi, then tap **Pair** in Android’s system dialog. There is no code to enter. The Pi saves the first bonded car that connects to its display service.

On Raspberry Pi OS, the first connection also prepares the SD card for power loss. Once the car address and its Bluetooth Classic bond are on disk, the Pi automatically configures a read-only boot partition and a RAM overlay for the system. The display keeps running. Keep power connected while these settings are saved. The first session still uses writable storage. Protection takes effect at the next normal boot with the pairing already saved.

On later trips, the app connects in the background when Android reports the center screen is on or in doze. It keeps sending readings through accessory mode and after you unplug the charging cable. If the car turns off Bluetooth, the app waits for the radio to return before retrying.

When the screen turns off or suspends, the app checks again after two seconds. If the screen stays asleep, the app closes Bluetooth, cancels retries, releases vehicle subscriptions and clears the readings. This also applies while charging. The app reconnects with fresh readings on wake. It requests no wake lock and schedules no wake-up alarms. [Android display state](https://developer.android.com/reference/android/view/Display#getState())

After an app update or head-unit reboot, the service resumes automatically if a display is saved and Bluetooth access is granted. If the center screen is off, it waits for the screen to wake before reconnecting. Force-stopping the Android app requires opening it again.

## Connection and uptime

In parked setup, the green dot appears when Android has written a snapshot to the paired display. The footer keeps three groups of local diagnostics.

| Group | How to read it |
| --- | --- |
| Time to connect | Both times start when the app starts looking for the Pi and include retries. **Bluetooth** ends when the socket connects. **Speed data** shows **Waiting** until Android sends the first speed, including zero. The timing stays visible for the rest of the connection. |
| App uptime | **Total** is the age of this app process, including deep sleep. **Active** counts time the bridge is enabled, including connection attempts, and excludes deep sleep. **CPU time** is the processor time used by the whole app. |
| Last pause | Appears after the bridge resumes. **Duration** counts the full pause. **Android awake** counts time the head unit spent outside deep sleep. **CPU time** measures just this app’s work during the pause, including the transitions. |

To check an overnight stop, lock the car and compare **Last pause** with the time away when you return. A long pause with very little app CPU time indicates little app work. Android can stay awake for other reasons. A process restart clears the counters and the last pause. These measurements cannot establish battery draw. [Android clocks](https://developer.android.com/reference/android/os/SystemClock) · [Process counters](https://developer.android.com/reference/android/os/Process) · [Automotive power management](https://source.android.com/docs/automotive/power/power)

The Pi and panel draw power independently while the USB port is live. Volvo says the EX30 normally cuts USB power after you leave. An unlocked car can delay cutoff, and parking comfort can keep the port powered while locked. Check the actual supply when assessing drain. [EX30 USB ports](https://www.volvocars.com/us/support/car/ex30/25w17/article/47d2c97fd33effd3c0a8cc3718c999b7-6888f498d47e491bc0a8cc375c44aa9f-8664b2fa77a7e089c0a8296870d1a409/)

## Re-pair from the car

A dropped connection reconnects automatically. After the first pairing, the setup screen offers **Re-pair display**. When the car and Pi need a fresh Bluetooth key, park the car and leave the Pi powered.

If you reinstalled the app, tap **Find display**. Select the existing pairing to reconnect if Android remembers it. If only the Pi remembers the pairing, select **Re-pair EX30 Display** with your Pi’s four-character identifier and continue at step 2.

1. Tap **Re-pair display**. If the car still lists the Pi, follow the prompt to forget it in Bluetooth settings and return to the app. Select your Pi from the search results.
2. Enter the six digits from the Pi’s screen on the car’s touchscreen. If you mistype the code, you can correct it there. The code lasts two minutes. After three incorrect attempts, wait until it expires and start again.
3. Raspberry Pi OS restarts the display. When the Pi says **Select EX30 Display**, tap **Pair display** in the app and approve Android’s pairing request. Android may put the request in notifications. The Pi gives the saved car three minutes to pair. If the window expires, start **Re-pair display** again.

Recovery requires Bluetooth Low Energy scanning and broadcasting on both devices. The Pi listens while it is waiting for its saved car. The short broadcasts work even when the car has forgotten its Bluetooth Classic key. Only the Pi shows the code. The Pi accepts the new Classic pairing from the same car radio. The recovery boot saves the new key to the SD card. The following boot restores read-only operation, including if you abandon recovery. Keep power connected through pairing.

## Checking the display

```sh
systemctl status ex30-display
journalctl -b -u ex30-display
```

Startup begins with a small spinner on a dark screen. **Waiting for car** appears after six seconds if the display is still waiting for data. Pairing prompts appear immediately. The screen goes dark after 30 seconds without a snapshot.

If the link drops while driving, the instruments stay in place for up to five seconds from the last snapshot. After that the Pi keeps the battery and range visible with a dash for speed. The panel sleeps after 30 seconds without data. A parked disconnect puts it to sleep immediately. Native HDMI enters standby and the Wayland fallback shows black. The Pi keeps listening while USB power is available. A new snapshot or a re-pair request wakes the screen.

If the Pi goes dark while the EX30 shows charging progress, check the app’s status while parked. **Display asleep** means the app paused the link. **Waiting for display** means it is retrying. A green dot means Android wrote a snapshot, which does not confirm the Pi received it. The Pi can show charging without a speed reading.

**Restart display to pair** means the initial pairing window expired. A live dash in the speed position can also mean the car has withheld the speed property or its permission.

During initial setup, `journalctl -b -u ex30-protect-storage` reports when protection is configured. After restarting, `findmnt -no FSTYPE /` should show `overlay`. Both `findmnt -no OPTIONS /media/root-ro` (the underlying SD filesystem) and `findmnt -no OPTIONS /boot/firmware` should include `ro`. Use the stock kernel mount options. A custom `rw` argument in `cmdline.txt` leaves the underlying filesystem writable.

### Measuring a cold start

While parked, time three points from plugging in power: the first visible logo, the waiting spinner, and the first live dashboard. If the car connects immediately, the spinner may be skipped. Timing the same Pi on wall power up to the spinner gives a comparison without needing SSH in the car.

On the Pi, these read-only commands show the current boot's service dependencies and the moments the app drew its connection screen, accepted Bluetooth, and drew live data:

```sh
systemd-analyze critical-chain ex30-display.service
sudo journalctl -b -u ex30-display.service -o short-monotonic --no-pager
```

The journal timestamps start on the Pi's boot clock. Each connection logs the first snapshot and first speed relative to Bluetooth acceptance. Android logs its own connection and send times under `CalmDisplay`. Neither clock captures how long the USB port took to supply power or when the monitor first showed pixels. With the RAM overlay, a later boot at home has its own log.

### Early HDMI on a Pi 4 with packed startup

On a paired Pi 4 using this project's packed boot reader, the initramfs can start the installed `/opt/ex30-display/native.py` as soon as native HDMI and the protected root are ready. The usual display service takes ownership of that process. Checking `journalctl -b -u ex30-display -o cat` shows the supervised PID and the Linux uptime at the first committed frame. Updating the Pi app updates the early dashboard too.

To rebuild this optional reader on Raspberry Pi OS, extract `ex30-early-boot/early.img` from the original packed `boot.img` as `original-early.img`. Run the builder from the repository root.

```sh
sudo bash display/early-boot/build-reader.sh original-early.img /boot/firmware/initramfs8 early-hdmi.img
```

When built on a Pi with the display app installed and a native 400×1280 RGB565 panel, the reader also includes the dark startup spinner. It runs at 90° rotation until the first dashboard frame, with a short timeout if the app fails. The normal dashboard handles all live data. Rebuild the image to pick up changes to the spinner.

The output replaces `ex30-early-boot/early.img` **inside a copy** of the packed boot image. Validate the copy with a one-time boot before selecting it for ordinary startup. First pairing, writable maintenance boots and pending re-pairing use the installed service startup. The standard installer also uses that service on fresh cards.

## Updates and replacement pairing

To save changes on a protected Pi, run `sudo raspi-config nonint disable_overlayfs` and reboot into the writable system. For package or software updates, also run `sudo raspi-config nonint disable_bootro` on that writable boot and reboot again. Rerun the display installer after updating to restore protection for the saved car.

For a replacement car or head unit with a different Bluetooth address, forget the display in the old car’s Bluetooth settings if available. On the Pi’s writable system, clear the old pairing and rearm automatic protection before connecting the new car.

```sh
sudo systemctl stop ex30-protect-storage.path ex30-protect-storage.service ex30-display
sudo bluetoothctl remove "$(sudo cat /var/lib/ex30-display/car)"
sudo rm /var/lib/ex30-display/car
sudo systemctl enable --now ex30-protect-storage.path
sudo systemctl start ex30-display
```

## Preview and test

To check sleep and wake on a paired Android 15 Automotive emulator, leave setup in the background. Replace `emulator-5580` with the car emulator’s serial from `adb devices`. Check the receiver after each step.

```sh
adb -s emulator-5580 shell cmd car_service inject-vhal-event IGNITION_STATE 3
adb -s emulator-5580 shell cmd display power-off 0
adb -s emulator-5580 shell cmd display power-reset 0
```

Switching to accessory mode should keep readings flowing. Restore the screen within two seconds to check that the connection survives. Repeat with the screen off for three seconds to check that the app pauses and reconnects on wake.

Run the preview and instrument tests from the repository root with Python 3, Pycairo, PyGObject and Pango 1.56 or later. On Raspberry Pi OS Trixie, install `python3-cairo python3-gi-cairo gir1.2-pango-1.0 python3-dbus` if you skipped the installer.

```sh
python3 display/preview.py day /tmp/ex30-day.png
python3 display/preview.py night /tmp/ex30-night.png
python3 display/preview.py night /tmp/ex30-welcome.png --welcome
python3 display/preview.py day /tmp/ex30-ready.png --ready
python3 display/preview.py day /tmp/ex30-opd.png --opd high
python3 display/preview.py night /tmp/ex30-trip.png --trip
python3 display/preview.py day /tmp/ex30-charging.png --charging
python3 display/preview.py night /tmp/ex30-target.png --charging full
python3 display/preview.py night /tmp/ex30-fault.png --charging fault
python3 display/preview.py day /tmp/ex30-reverse.png --gear R
PYTHONPATH=display python3 -m unittest discover -s display/tests -v
```

The preview uses example readings. `--welcome` includes an example odometer. Add `--signals left`, `--signals right` or `--signals hazards` to see the lamps during a lit pulse on any face. Use `--gear` with P, R, N or D to preview the selected gear. Use `--charging plugged` for a connected cable with no state, `--charging idle` for Waiting, `--charging full` for Done or `--charging fault` for the interruption screen.
