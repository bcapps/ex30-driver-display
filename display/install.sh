#!/bin/sh
set -eu
if [ "$#" -ne 0 ]
then
    echo "Usage: sudo sh display/install.sh" >&2
    exit 1
fi
cd "$(dirname "$0")"
if [ "$(id -u)" != 0 ]
then
    exec sudo sh ./install.sh
fi

boot=/boot
if [ -f /boot/firmware/config.txt ]
then
    boot=/boot/firmware
fi
protect_card=false
if [ -x /usr/bin/raspi-config ] && [ -f "$boot/config.txt" ]
then
    protect_card=true
    if [ "$(findmnt -n -o FSTYPE /)" = overlay ] || [ "$(raspi-config nonint get_bootro_now)" = 0 ]
    then
        echo "Setup requires writable root and boot partitions." >&2
        exit 1
    fi
    if ! findmnt -rn -M "$boot" -t vfat -O rw >/dev/null
    then
        echo "Dashboard updates require a writable FAT boot partition at $boot." >&2
        exit 1
    fi
    if [ ! -f update.pub ] || [ "$(wc -c < update.pub)" -ne 32 ]
    then
        echo "Copy the entire display folder, including its 32-byte update.pub key." >&2
        exit 1
    fi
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
install -d /opt/ex30-display/fonts
install -m 644 fonts/*.ttf fonts/NOTICE /opt/ex30-display/fonts/
install -m 644 app.py bluez.py bundle.py cluster.py dashboard.py dashboard_loader.py native.py recovery.py start-display.sh stream.py updates.py /opt/ex30-display/
install -m 644 ex30-display.service /etc/systemd/system/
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

    mkdir -p "$boot/ex30-display"
    runuser -u ex30-display -- test -x "$boot/ex30-display"
    install -m 644 protect_storage.py repair_storage.py save_dashboard.py update.pub /opt/ex30-display/
    install -m 644 ex30-protect-storage.path ex30-protect-storage.service ex30-repair.path ex30-repair.service \
        ex30-update.socket ex30-update@.service /etc/systemd/system/
fi
systemctl daemon-reload
if "$protect_card"
then
    systemctl enable --now ex30-update.socket ex30-protect-storage.path ex30-repair.service ex30-repair.path
fi
systemctl enable ex30-display.service
systemctl restart ex30-display.service
echo "In Park, tap Find display in EX30 Driver Display and choose the name on the Pi."
if "$protect_card"
then
    echo "Keep power connected. After pairing, follow the restart step in SETUP.md."
fi
