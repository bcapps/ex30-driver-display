# Build and test locally

Run the commands from the folder containing `display/` and `ex30-companion-aaos/`. You can test either component without a car, Pi or signing key.

## Android Automotive

Install JDK 17 or 21 and Android SDK Platform 36. Set [`ANDROID_HOME`](https://developer.android.com/tools/variables) to your SDK directory.

```sh
./ex30-companion-aaos/gradlew -p ex30-companion-aaos :app:testDebugUnitTest :app:assembleDebug
```

Gradle checks for vehicle property writes, runs the unit tests and builds a debug APK. Look for **BUILD SUCCESSFUL**.

To try the app on an Android Automotive emulator or development head unit (API 32+), connect one device and use [ADB](https://developer.android.com/tools/adb) from Android SDK Platform Tools.

```sh
adb devices
adb install -r ex30-companion-aaos/app/build/outputs/apk/debug/app-debug.apk
```

Open **EX30 Driver Display** to see the pairing screen. Live readings require Bluetooth Classic and a paired display. For the EX30 itself, follow [Setup](../SETUP.md).

### Test notifications and music in Park

Debug builds and internal releases built with `-PmediaCheck=true` include two checks under **More info**. Standard release builds omit the checks and notification listener. For a local internal bundle use `./ex30-companion-aaos/gradlew -p ex30-companion-aaos -PmediaCheck=true :app:bundleRelease`.

1. Open **Notification check → Notification access**. Android grants broad access. Enable it for EX30 Driver Display, return and tap **Start check**. Permission alone does not start recording.
2. In **Media check**, play two tracks from different albums. A [media browser service](https://developer.android.com/reference/android/service/media/MediaBrowserService#onGetRoot(java.lang.String,int,android.os.Bundle)) can share a session through **Choose source**, even with the permission off. **All sessions** uses [Android media sessions](https://developer.android.com/reference/android/media/session/MediaSessionManager#getActiveSessions(android.content.ComponentName)) with notification access. While parked, keep the check open, skip twice on the iPhone with CarPlay active, pause and switch to radio. A stopped source can retain a title.
3. Leave the checks before driving. The notification check continues in the background for up to one hour. In Park, tap **Stop check**, then **Back to More info → Vehicle report**. Scan all [QR pages](../ex30-companion-aaos/docs/properties.md#parked-diagnostics) before the app process exits. Turn off notification access when finished.

Only automotive warning, emergency, information and navigation notifications are counted. Each check keeps its results in memory. **Clear results** on either screen removes that check’s history. No notification text, route, song title, artist or image is included in the report. Neither check sends data to the Pi.

## Check a Volvo report from a computer

[Create an application](https://developer.volvocars.com/apis/docs/getting-started/) to obtain your own VCC API key. Under [Test access tokens](https://developer.volvocars.com/apis/docs/test-access-tokens/), select **Connected Vehicle API** for a demo vehicle or **My Volvo car**. Authorize your own car with its Volvo ID.

```sh
python3 tools/volvo.py
```

The [read-only check](../tools/volvo.py) uses Python 3.9 or later. Enter the key and temporary token at the hidden prompts. It lists linked vehicles, asks which one if needed and prints the [odometer](https://developer.volvocars.com/apis/connected-vehicle/v2/endpoints/odometer/) with its report time. Compare it with the car in Park. Repeat after a drive to check how quickly the timestamp changes.

Add `--details` to check service, efficiency since charging and tire status. Add `--energy` for [charging status, type and power](https://developer.volvocars.com/apis/energy/v2/endpoints/energy-state/) with a separate Energy API token for the same vehicle. The tool keeps credentials in memory and sends requests directly to Volvo. Keep credentials out of chat, shell commands and project files. Run the offline tests with `python3 -m unittest discover -s tools`.

## Preview and test the dashboard

On macOS or Linux, install [micromamba](https://mamba.readthedocs.io/en/latest/installation/micromamba-installation.html) and create the Python environment once.

```sh
micromamba create -y -p _local/display -c conda-forge --override-channels \
  python=3.12 pycairo pygobject 'pango>=1.56' dbus-python cryptography
```

Render a preview and run the tests. The font setting lets macOS load the bundled fonts.

```sh
export PANGOCAIRO_BACKEND=fontconfig
micromamba run -p _local/display python3 display/preview.py night /tmp/ex30-night.png --gear D
PYTHONPATH=display micromamba run -p _local/display python3 -m unittest discover -s display/tests
```

Open `/tmp/ex30-night.png` to see a 1920 × 480 preview with simulated readings. The tests should finish with **OK**. To see other views, run the preview command with `--help`.

On a Pi set up with [the installer](../display/install.sh), run the same commands from the folder containing `display/` and omit `micromamba run -p _local/display`.

## Next steps

- [Test sleep and wake on a paired emulator](../ex30-companion-aaos/README.md#check-sleep-and-wake)
- [Measure Pi startup and check early HDMI](../display/early-boot/README.md)
- [Publish a dashboard update](publishing.md)
