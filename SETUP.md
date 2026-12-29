# Set up EX30 Driver Display

You’ll need a Raspberry Pi with Bluetooth Classic, an HDMI screen, a microSD card, steady power and a computer with this project. Park within Wi-Fi range so you can reach the Pi from your computer during setup. The car and Pi communicate over Bluetooth.

## Install the car app

Join the [internal test](https://play.google.com/apps/testing/com.bcapps.ex30display) with an invited Google account. Use that same account in the EX30’s Google Play Store to install **EX30 Driver Display**. Turn on Bluetooth and leave the car in Park.

## Set up the Pi

1. In [Raspberry Pi Imager](https://www.raspberrypi.com/software/), select **Raspberry Pi OS Lite (64-bit, Trixie)**. Set a hostname, username, password and Wi-Fi. Enable SSH and write the card.
2. Insert the card, connect the HDMI screen and power on the Pi. Give it a few minutes to join Wi-Fi.
3. Connect your computer to the same network. From the project folder, copy the display software and connect to the Pi. Replace `alex` and `driverdisplay` with the username and hostname you chose.

```sh
scp -r display alex@driverdisplay.local:
ssh alex@driverdisplay.local
```

In the Pi terminal, run the installer. It downloads the required packages and sets up Bluetooth and wireless updates.

```sh
sudo sh display/install.sh
```

Look for a name like **EX30 Display A1B2** on the Pi screen. If it’s sideways, [rotate the picture](docs/display-help.md#rotate-the-screen) before pairing.

## Pair in Park

1. In the car, open **EX30 Driver Display**, tap **Find display** and allow Bluetooth and vehicle access.
2. Choose the exact name on the Pi. Tap **Pair** in Android’s prompt. You should see live readings on the Pi.

If the three-minute window expires, run `sudo systemctl restart ex30-display` on the Pi and try again.

## Finish setup

**Keep the Pi powered** while it saves the pairing and protects the SD card. In the Pi terminal, check its progress.

```sh
systemctl is-active ex30-protect-storage.service
```

Wait for **active**. If you see **activating** or **inactive**, wait a few seconds and check again. [Check the setup log](docs/display-help.md#pairing-finished-but-the-pi-is-still-setting-up) if it gets stuck.

Once you see **active**, run `sudo reboot`. The terminal will disconnect. When the Pi starts, the readings should return automatically.

## Update the driver display

Open the car app in Park and wait for **Connected** beside the driver display name. If you see **Update available**, tap **Update driver display** → **Install update**. The transfer uses Bluetooth and needs no Wi-Fi.

Stay in Park with the setup screen open and the driver display powered on. The percentage tracks the transfer. Keep waiting while the display checks and saves the update. Once you see **Update saved**, the update takes effect the next time the driver display powers on.

After the display reconnects, tap **More info** to check the running driver display build and the Android app version.

[Display help and pairing](docs/display-help.md) · [Build and test](docs/development.md) · [Publish a dashboard](docs/publishing.md)
