# Pi startup

The [installer](../install.sh) starts the dashboard as `ex30-display`. It tries native KMS on a single HDMI panel, then Cage and GTK if native HDMI is unavailable.

## Measure a cold start

While parked, time the first logo, spinner and live readings from the moment you connect power. A quick connection can skip the spinner. For comparison, time the same Pi on wall power until the spinner appears.

Run these on the Pi during the boot you’re measuring.

```sh
systemd-analyze critical-chain ex30-display.service
sudo journalctl -b -u ex30-display.service -o short-monotonic --no-pager
```

The journal timestamps start at Linux boot. Look for Bluetooth acceptance and **Live dashboard drawn**. First snapshot and speed timings start at Bluetooth acceptance. The Android log tag is `CalmDisplay`.

## Optional early HDMI on Pi 4

This applies only to a Pi 4 with the packed boot reader. It starts the native dashboard as soon as HDMI and the protected root are ready. The display service then takes over the same process.

1. Extract `ex30-early-boot/early.img` from the packed `boot.img` as `original-early.img` in the project root. Use the plain reader as input. The [builder](build-reader.sh) requires a new output filename.
2. On the Pi, build the reader from the project root. Use `/boot/initramfs8` if that’s where the file is on your Pi.

   ```sh
   sudo bash display/early-boot/build-reader.sh original-early.img /boot/firmware/initramfs8 early-hdmi.img
   ```

3. Put the output at `ex30-early-boot/early.img` **inside a copy** of the packed image. Test the copy with a one-time boot before selecting it for normal startup.
4. Check `journalctl -b -u ex30-display -o cat` for **Supervising early HDMI dashboard** and the first frame time.

With a 400 × 1280 RGB565 framebuffer, BusyBox and the display app on the build Pi, the reader includes a spinner for 90° rotation. Rebuild the reader to change that animation.
