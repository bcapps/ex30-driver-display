# Dashboard storage

The Pi keeps two signed dashboards on a small, journaled ext4 partition. During an update, only this partition becomes writable. The operating system and boot files stay protected.

## Prepare the card

Let Raspberry Pi OS finish its first boot so it can expand the root filesystem. Shut down the Pi with `sudo poweroff` and wait for shutdown to finish. **Back up the card before changing partitions.** Use steady power throughout.

1. Open the card in [GParted](https://gparted.org/display-doc.php?name=help-manual) on Linux or [GParted Live](https://gparted.org/liveusb.php). Identify the card by its size and its FAT boot and ext4 root partitions. Unmount the card’s partitions.
2. If there is no unallocated space at the end, select the ext4 root partition and choose **Resize/Move**. Set **Free space following** to **128 MiB**. Keep **Free space preceding** unchanged. [Shrinking ext4 requires an unmounted filesystem](https://man7.org/linux/man-pages/man8/resize2fs.8.html).
3. Create a primary **ext4** partition in that free space. Set its **file system label** to `EX30DATA`. Keep the default journal.
4. Review the operations. Only the end of the root partition should move. Format only the new partition. Apply, wait for success and safely eject the card.

For a new setup, put the card back in the Pi and [continue with the installer](../SETUP.md#set-up-the-pi). It checks the journal and the card, then pins the data partition by UUID. It never partitions or formats a disk.

## Install from a maintenance system

For a paired Pi, you can keep the operating system, Bluetooth pairing and packed boot image. Use a Linux computer with the card in a reader, or boot the Pi from **independent maintenance media** with SSH. Verify with `lsblk -o NAME,SIZE,FSTYPE,LABEL,MOUNTPOINTS` that the SD card is unused before resizing it. A running Pi still uses its SD root beneath the RAM overlay.

After preparing the partition, mount just the card’s ext4 **root** read-write at `/mnt/pi`. On the maintenance system, from the project folder, run the following.

```sh
sudo sh display/install.sh --root /mnt/pi
sudo umount /mnt/pi
```

This mode requires the display software and its matching public key on the card. It stages the files and enables the units offline. Leave the boot partition unmounted. Start the Pi from the SD card and check that it reconnects.

## Verify the installation

After pairing and restarting, check the mounts between updates. Use `/boot` if that’s where the Pi stores `config.txt`.

```sh
findmnt -no FSTYPE /
findmnt -no OPTIONS /media/root-ro
findmnt -no OPTIONS /boot/firmware
findmnt -no FSTYPE,OPTIONS /mnt/ex30
```

Expect `overlay` for the running root, `ro` for the underlying root and boot, and `ext4` with `ro` for the dashboard data. If the data mount fails, check `sudo journalctl -b -u mnt-ex30.mount`. The built-in dashboard can still run.

## Recovery

The Pi verifies both slots on startup and tries the newest eligible build. A live frame confirms that the dashboard works. If native HDMI presentation fails, the Pi retries the same dashboard through Wayland.

If the dashboard itself crashes, the display service tries the other slot, then the built-in dashboard. Once the fallback draws live readings, the Pi records the failed build so it can skip it on future boots.

After a power cut, [ext4 can replay its journal](https://www.kernel.org/doc/html/latest/admin-guide/ext4.html). The loader ignores temporary files and invalid signatures. The car checks the saved build on reconnect. Both slots share the same physical card, so keep a backup in case the card itself fails.
