#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ "$(id -u)" != 0 ]
then
    exec sudo sh ./install.sh
fi

protect_card=false
if [ -x /usr/bin/raspi-config ] && ( [ -f /boot/firmware/config.txt ] || [ -f /boot/config.txt ] )
then
    protect_card=true
    if [ "$(findmnt -n -o FSTYPE /)" = overlay ] || [ "$(raspi-config nonint get_bootro_now)" = 0 ]
    then
        echo "Make the root and boot partitions writable before updating. See SETUP.md." >&2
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
install -m 644 app.py bluez.py cluster.py dashboard.py native.py recovery.py start-display.sh stream.py /opt/ex30-display/
install -m 644 ex30-display.service /etc/systemd/system/
if "$protect_card"
then
    # Install the initramfs hook while internet is available, before pairing in the car.
    apt-get install -y overlayroot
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
    install -m 644 protect_storage.py repair_storage.py /opt/ex30-display/
    install -m 644 ex30-protect-storage.path ex30-protect-storage.service ex30-repair.path ex30-repair.service /etc/systemd/system/
fi
systemctl daemon-reload
systemctl enable ex30-display.service
systemctl restart ex30-display.service
if "$protect_card"
then
    systemctl enable --now ex30-protect-storage.path
    systemctl enable --now ex30-repair.service ex30-repair.path
fi
