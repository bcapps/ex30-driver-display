#!/bin/sh
set -eu
dest=
if [ "$#" -eq 2 ] && [ "$1" = --root ] && [ -d "$2" ]
then
    dest=$(realpath "$2")
elif [ "$#" -ne 0 ]
then
    echo "Usage: sudo sh display/install.sh [--root /mounted/pi-root]" >&2
    exit 1
fi
if [ "$(id -u)" != 0 ]
then
    exec sudo sh "$0" "$@"
fi
cd "$(dirname "$0")"
app=$dest/opt/ex30-display
units=$dest/etc/systemd/system

protect_card=false
if [ -n "$dest" ]
then
    # Only stage files on a separately mounted, provisioned display card.
    if [ "$dest" -ef / ] || [ "$dest" -ef /media/root-ro ] ||
        [ ! -f "$units/ex30-update.socket" ] || ! cmp -s update.pub "$app/update.pub"
    then
        echo "Expected an offline display root with the matching publisher key." >&2
        exit 1
    fi
    protect_card=true
elif [ -x /usr/bin/raspi-config ]
then
    protect_card=true
    boot=/boot
    if [ -f /boot/firmware/config.txt ]
    then
        boot=/boot/firmware
    fi
    if ! findmnt -rn -M "$boot" -t vfat -O rw >/dev/null
    then
        echo "Setup requires a writable boot partition." >&2
        exit 1
    fi
fi
if "$protect_card"
then
    if ! root=$(findmnt -rn -M "${dest:-/}" -t ext4 -O rw -o MAJ:MIN)
    then
        echo "Setup requires a writable ext4 root partition." >&2
        exit 1
    fi
    root=/dev/block/$root
    # Pin an explicitly provisioned journaled partition on the same card.
    # The installer must never format a device or resize a running system.
    data=$(blkid -t LABEL=EX30DATA -o device || true)
    if [ ! -b "$data" ] || [ ! -b "$root" ] || [ "$data" -ef "$root" ] ||
        [ "$(lsblk -dnro TYPE "$data")" != part ] ||
        [ "$(lsblk -dnro PKNAME "$data")" != "$(lsblk -dnro PKNAME "$root")" ] ||
        [ "$(blkid -s TYPE -o value "$data")" != ext4 ] ||
        ! LC_ALL=C tune2fs -l "$data" | grep -Eq '^Filesystem features:.* has_journal( |$)'
    then
        echo "Prepare one ext4 partition labeled EX30DATA on the Pi card. See docs/dashboard-storage.md." >&2
        exit 1
    fi
    uuid=$(blkid -s UUID -o value "$data")
    echo "$uuid" | grep -Eq '^[a-f0-9-]{36}$'
    test "$data" -ef "/dev/disk/by-uuid/$uuid"
    if [ ! -f update.pub ] || [ "$(wc -c < update.pub)" -ne 32 ]
    then
        echo "Copy the entire display folder, including its 32-byte update.pub key." >&2
        exit 1
    fi
fi

install_display() {
    install -d "$app/fonts"
    install -m 644 fonts/*.ttf fonts/NOTICE "$app/fonts/"
    install -m 644 app.py bluez.py bundle.py cluster.py dashboard.py dashboard_loader.py native.py \
        recovery.py slots.py start-display.sh stream.py updates.py "$app/"
    install -m 644 ex30-display.service "$units/"
    if "$protect_card"
    then
        ln -sfn "/dev/disk/by-uuid/$uuid" "$app/update-device"
        sed "s/@UUID@/$uuid/" mnt-ex30.mount > "$units/mnt-ex30.mount"
        install -m 644 protect_storage.py repair_storage.py save_dashboard.py update.pub "$app/"
        install -m 644 ex30-protect-storage.path ex30-protect-storage.service ex30-repair.path ex30-repair.service \
            ex30-update.socket ex30-update@.service "$units/"
    fi
}

if [ -n "$dest" ]
then
    install_display
    systemctl --root="$dest" enable mnt-ex30.mount ex30-update.socket
    sync
    echo "Display files installed. Unmount the card before starting the Pi."
    exit 0
fi

apt-get update
apt-get install -y bluez rfkill cage seatd python3-dbus python3-gi python3-cairo python3-gi-cairo gir1.2-gtk-3.0 gir1.2-pango-1.0 fonts-dejavu-core
python3 -c 'import gi
gi.require_version("PangoCairo", "1.0")
from gi.repository import PangoCairo
if not hasattr(PangoCairo.FontMap.get_default(), "add_font_file"):
    raise SystemExit("The display requires Pango 1.56 or later (Raspberry Pi OS Trixie).")'
# The Raspberry Pi OS Cage build probes the Xwayland binary even for a Wayland-only client.
apt-get install -y --no-install-recommends xwayland
if apt-cache show python3-kms++ >/dev/null 2>&1
then
    apt-get install -y --no-install-recommends python3-kms++
fi
systemctl enable --now bluetooth.service seatd.service
if [ "$(systemctl show bluetooth.service -p ConfigurationDirectoryMode --value)" = 0555 ] && [ -d /etc/bluetooth ]
then
    chmod 0555 /etc/bluetooth
fi
rfkill unblock bluetooth

if ! id ex30-display >/dev/null 2>&1
then
    adduser --system --group --no-create-home ex30-display
fi
# Raspberry Pi OS seatd grants socket access to the video group.
usermod -aG video,render,bluetooth ex30-display
if "$protect_card"
then
    # Install the initramfs hook while internet is available, before pairing in the car.
    apt-get install -y overlayroot python3-cryptography
    if grep -qx 'VERSION_CODENAME=trixie' /etc/os-release
    then
        install -D -m 644 overlayroot-remount.conf /etc/systemd/system/systemd-remount-fs.service.d/ex30-overlayroot.conf
    fi
    # The stock swap file can exceed the entire RAM overlay on its first write.
    if [ -x /usr/lib/systemd/system-generators/rpi-swap-generator ] &&
        swap_settings=$(rpi-systemd-config rpi/swap.conf mechanism Main::Mechanism file File::Path) &&
        [ -z "$swap_settings" ]
    then
        install -D -m 644 ram-swap.conf /etc/rpi/swap.conf.d/20-ex30-display.conf
    fi
fi
install_display
systemctl daemon-reload
if "$protect_card"
then
    systemctl enable --now mnt-ex30.mount
    findmnt -rn -S "$data" -M /mnt/ex30 -t ext4 -O ro >/dev/null
    runuser -u ex30-display -- test -x /mnt/ex30
    systemctl enable --now ex30-update.socket ex30-protect-storage.path ex30-repair.service ex30-repair.path
fi
systemctl enable ex30-display.service
systemctl restart ex30-display.service
echo "In Park, tap Find display in EX30 Driver Display and choose the name on the Pi."
if "$protect_card"
then
    echo "Keep power connected. After pairing, follow the restart step in SETUP.md."
fi
