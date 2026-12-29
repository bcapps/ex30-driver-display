# EX30 Driver Display for Android Automotive

[Set up the display](../SETUP.md) · [Build and test locally](../docs/development.md#android-automotive) · [Vehicle properties](docs/properties.md) · [Bluetooth protocol](pi_bridge/protocol.md)

The car app reads vehicle properties and Android’s day or night mode. A foreground service sends complete snapshots to the paired display over Bluetooth Classic. Every Android build checks for vehicle property writes.

## Check sleep and wake

On a paired Android 15 Automotive emulator, put the app in the background and watch the Pi. Use the emulator’s serial from `adb devices` in place of `emulator-5580`.

1. Switch to accessory mode. Readings should continue.

   ```sh
   adb -s emulator-5580 shell cmd car_service inject-vhal-event IGNITION_STATE 3
   ```

2. Turn the center screen off for three seconds. The app should pause the connection and reconnect when the screen wakes.

   ```sh
   adb -s emulator-5580 shell cmd display power-off 0
   sleep 3
   adb -s emulator-5580 shell cmd display power-reset 0
   ```

3. Repeat without the delay. If the screen wakes within two seconds, the connection should stay open.

Check `adb -s emulator-5580 logcat -d -s CalmDisplay:I` for the center screen state when Bluetooth connected. In Park, **More info → Vehicle report** shows the [screen state at the first successful snapshot](docs/properties.md#parked-diagnostics) for each recent connection.

## Publish the Android app

1. Check the [application ID](https://developer.android.com/build/configure-app-module#set-application-id) in [app/build.gradle.kts](app/build.gradle.kts). This project uses `com.bcapps.ex30display`. Each new Play listing needs a unique ID.
2. Configure the [Android upload key](https://developer.android.com/studio/publish/app-signing). Gradle reads `storeFile`, `storePassword`, `keyAlias` and `keyPassword` from `ex30-companion-aaos/keystore.properties`. Keep that file and the keystore private.
3. If the release includes a Pi update, [sign the dashboard before bundling](../docs/publishing.md#sign-and-package-a-release).
4. For each Play upload, tag the build commit as `v<versionName>` and publish a matching GitHub Release with the Play version code and track. Mark internal tests as prereleases.

[Adaptive icon](app/src/main/res/mipmap-anydpi/ic_driver_display.xml) · [512 × 512 Play icon](app/src/main/ic_launcher-playstore.png) · [Mask previews](../docs/launcher-preview.png) · [Play icon specifications](https://developer.android.com/distribute/google-play/resources/icon-design-specifications)
