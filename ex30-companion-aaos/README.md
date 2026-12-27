# EX30 Driver Display for Android Automotive

The parked setup screen pairs with a Pi by name. A connected-device foreground service reads the EX30’s vehicle properties, observes Android’s light/dark configuration and sends complete snapshots to the selected display through a bonded Bluetooth Classic socket. [Setup and build instructions](../SETUP.md) · [Vehicle properties](docs/properties.md) · [Bluetooth protocol](pi_bridge/protocol.md)

The application ID is `com.bcapps.ex30display`. The package name for source classes remains `com.ex30companion` to keep the shared history easy to merge. Every Android build runs the upstream vehicle-property write API check.

The [adaptive launcher icon](app/src/main/res/mipmap-anydpi/ic_driver_display.xml) uses one gauge for standard, round and monochrome masks. The [512 × 512 Play icon](app/src/main/ic_launcher-playstore.png) keeps the full square so Play can apply its own corners. [Mask previews](../docs/launcher-preview.png) · [Google Play icon specifications](https://developer.android.com/distribute/google-play/resources/icon-design-specifications)

For every Google Play upload, tag the commit used to build the bundle as `v<versionName>` and publish a matching GitHub Release. Include the Play version code and track in the notes. Mark internal testing builds as prereleases.
