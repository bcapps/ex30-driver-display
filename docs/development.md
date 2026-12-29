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
