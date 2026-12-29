# Display help

[Setup](../SETUP.md) · [Rotate the screen](#rotate-the-screen) · [Re-pair](#re-pair-from-the-car) · [Read the counters](#connection-and-uptime)

## Checking the display

In Park, check the row below **EX30 Driver Display** ([day](setup-day.png) · [night](setup-night.png)). The green dot beside **Connected** means the car sent a reading. Look at the driver display to confirm it arrived. Use **Find another display** to switch displays or **Re-pair display** to restore a lost pairing.

| What you see | What to do |
| --- | --- |
| **Restart display to pair** on the Pi | Run `sudo systemctl restart ex30-display` on the Pi. Tap **Find display** in the car within three minutes. |
| **Waiting for car** on the Pi | Open the car app and check Bluetooth. This message appears after six seconds without readings. |
| **Waiting to reconnect…** | Check Pi power. The app retries automatically. |
| **Pairing lost** | [Re-pair the display](#re-pair-from-the-car). |
| **Asleep** | Wake the center screen. The app pauses when the screen sleeps, even during charging. |
| A dash for speed | Check vehicle speed permission in the car. The dash appears when speed data is unavailable. |
| **Waiting for Park** | The car app sends a newer [signed dashboard](publishing.md) automatically once the car reports Park and zero speed. |
| **Retrying soon…** | The app waits five seconds, then checks the display again. |
| **Version unavailable** | After first pairing, [finish setup](../SETUP.md#finish-setup) and reboot the Pi once storage protection is active. If the version is still unavailable, tap **Try again** in Park and check [dashboard storage](dashboard-storage.md#verify-the-installation). |
| **Update interrupted** | The app has already retried once. Tap **Try again** in Park. If the problem persists, check the signing key and [dashboard storage](dashboard-storage.md#verify-the-installation). |
| **Update saved** | The update takes effect the next time the driver display powers on. |
| **Update failed** | The new dashboard couldn’t start, so the Pi switched to a working version. Check the running build under **More info**. A newer signed build can replace the failed one. |

If the Pi stays blank, run these commands over SSH. Look for an active service, **Bluetooth display connection accepted** and **Live dashboard drawn**.

```sh
systemctl status ex30-display --no-pager
sudo journalctl -b -u ex30-display -n 30 --no-pager
```

## Rotate the screen

Before pairing, run these commands on the Pi for a 90° clockwise turn. Use `270` for the other side, `180` for upside down or `0` to reset.

```sh
sudo mkdir -p /etc/systemd/system/ex30-display.service.d
printf '%s\n' '[Service]' 'Environment=EX30_ROTATION=90' | sudo tee /etc/systemd/system/ex30-display.service.d/rotation.conf
sudo systemctl daemon-reload
sudo systemctl restart ex30-display
```

## Pairing finished but the Pi is still setting up

Keep the Pi powered and check the storage service.

```sh
sudo journalctl -b -u ex30-protect-storage -n 20 --no-pager
```

If it’s waiting for a Bluetooth bond, check that the dashboard shows live readings. The service retries automatically. When you see **SD card protection is configured for the next boot**, [finish setup](../SETUP.md#finish-setup).

After the restart, [check that the card is protected](dashboard-storage.md#verify-the-installation). If it’s still writable, check for a custom `rw` setting in `cmdline.txt`.

## Re-pair from the car

Use this when the same car has lost its Bluetooth pairing. Stay in Park and keep the Pi powered.

1. Tap **Re-pair display**. If prompted, forget the Pi in Bluetooth settings, return to the app and select your display. If you see **Find display** instead, tap it and choose **Re-pair EX30 Display** with your Pi’s four-character identifier.
2. Enter the six digits shown on the Pi into the car app. The code lasts two minutes. After three incorrect attempts, wait two minutes and start again.
3. The Pi may restart. When it says **Select EX30 Display**, tap **Pair display** in the app and approve Android’s request. Check notifications if the prompt is missing. You have three minutes to finish.

Re-pairing uses Bluetooth Low Energy scanning and broadcasting on both devices. The Pi accepts only the saved car. To connect a different vehicle, [clear the saved car](#clear-the-saved-car).

## When the car sleeps

The app connects to the Pi only when Android reports the center screen fully on. If the screen turns off or enters low-power doze, the app waits two seconds before closing an existing connection and stopping vehicle readings. This keeps brief screen transitions from interrupting a drive. If you force-stop the app, open it again.

If a powered panel lights up while the car is locked, note the time. In Park, open **More info → Vehicle report** and compare it with the [reconnection times and screen states](../ex30-companion-aaos/docs/properties.md#parked-diagnostics). The center screen state alone can't tell you what woke the car.

The panel sleeps immediately after a parked disconnect. During a driving disconnect, it holds the instruments for up to five seconds, then shows battery and range until it sleeps at 30 seconds. A new reading wakes it.

## Connection and uptime

Open the app in Park and tap [More info](vehicle-stats.png). **Software** shows the Android app version and build, plus the build the connected driver display is running. **Built-in** means the original software is running. A saved update appears here once it starts.

**Last pause** appears after the app resumes from a pause. Open **Vehicle report** for the [diagnostic QR codes](../ex30-companion-aaos/docs/properties.md#parked-diagnostics).

| Counter | What it measures |
| --- | --- |
| **Time to connect** | Time from the start of the search to the Bluetooth connection and to the first speed sent, including zero. Both include retries. |
| **App uptime** | **Total** includes deep sleep. **Active** counts awake time with the connection service enabled. **CPU time** counts the app’s processor use. |
| **Last pause** | When the app resumes, compare the full pause with how long Android was awake and how much CPU time the app used. |

The counters reset when the app process restarts. They can help explain an overnight pause, but they don’t measure battery drain. The Pi and panel draw power separately while the [USB port](https://www.volvocars.com/us/support/car/ex30/25w17/article/47d2c97fd33effd3c0a8cc3718c999b7-6888f498d47e491bc0a8cc375c44aa9f-8664b2fa77a7e089c0a8296870d1a409/) supplies power.

## Clear the saved car

Only do this when moving the Pi to **a different vehicle**. These steps erase the Pi’s pairing. Forget the display in the car’s Bluetooth settings first.

On the Pi, run `sudo raspi-config nonint disable_overlayfs` followed by `sudo reboot`. Reconnect over SSH and run the commands below.

```sh
sudo systemctl stop ex30-protect-storage.path ex30-protect-storage.service ex30-display
sudo bluetoothctl remove "$(sudo cat /var/lib/ex30-display/car)"
sudo rm /var/lib/ex30-display/car
sudo systemctl enable --now ex30-protect-storage.path
sudo systemctl start ex30-display
```

[Pair in Park](../SETUP.md#pair-in-park) and finish setup to protect the SD card.
