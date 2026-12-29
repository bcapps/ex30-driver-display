# Dashboard storage

[Setup](../SETUP.md#set-up-the-pi) reserves two 66,048-byte files on the existing boot volume. Each holds one signed dashboard and a small record of whether it worked. The built-in dashboard lives on the protected system volume.

## What happens if power cuts out?

The Pi checks the signature and test-renders the dashboard in memory. It briefly makes the boot volume writable, writes to the spare file, flushes it, restores read-only access and checks the bytes. Routine updates leave the file names, sizes and boot configuration alone.

On startup the Pi verifies both files. It ignores incomplete or invalid dashboards and tries the newest eligible build. A live frame confirms that build. Confirmation is tied to the exact signed bytes, so a partial write can’t inherit another build’s approval.

If a trial crashes, the Pi tries the other slot, then the built-in dashboard. The car checks the saved build when it reconnects. A failed launch needs a newer build. An interrupted transfer can retry the same build.

This protects against interrupted dashboard writes. Power loss can still damage the FAT filesystem or the card itself, including files the Pi needs to boot. Use steady power during setup and keep a backup.

## Verify the installation

After [finishing setup](../SETUP.md#finish-setup) and rebooting, run these commands on the Pi.

```sh
findmnt -no FSTYPE,OPTIONS /
findmnt -no OPTIONS /media/root-ro
findmnt -no OPTIONS /boot/firmware
stat -c '%s %n' /boot/firmware/ex30-display/{a,b}/slot.bin
systemctl is-active ex30-update.socket
```

Between updates, expect an `overlay` root, `ro` on both underlying volumes, two files of `66048` bytes and an `active` socket. If either file is missing or the wrong size, the Pi can still show a dashboard but won’t save updates. Check `sudo journalctl -b -u 'ex30-update@*'` for write errors.
