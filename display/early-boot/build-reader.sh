#!/bin/bash
# Add early HDMI to an existing EX30 packed reader, leaving its recovery checks intact.
# Inputs are the early.img from inside boot.img and the installed distro initramfs.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
reader=$(realpath "${1:?Specify the packed early.img}")
distro=$(realpath "${2:?Specify the distribution initramfs}")
output=$(realpath -m "${3:?Specify a new output file}")
test ! -e "$output"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
mkdir "$scratch/root"
unmkinitramfs "$distro" "$scratch/distribution"
cd "$scratch/root"
gzip -dc "$reader" | cpio -idm --quiet
test -s ex30-early/packed/source.sha256
test ! -e ex30-early/display
mkdir ex30-early/display
install -m 644 "$src/session.sh" ex30-early/display/session.sh
# Only include the waiting animation on the portrait RGB565 panel it was drawn for.
fb=/sys/class/graphics/fb0
if [[ $(cat "$fb/virtual_size" 2>/dev/null) = 400,1280 &&
      $(cat "$fb/bits_per_pixel" 2>/dev/null) = 16 &&
      -x /bin/busybox && -r /opt/ex30-display/cluster.py ]]
then
    mkdir -m 755 ex30-early/display/spinner
    /usr/bin/python3 -IB "$src/spinner.py" ex30-early/display/spinner
    chmod 644 ex30-early/display/spinner/*
    install -m 644 "$src/spinner.sh" ex30-early/display/spinner.sh
fi
stock="$scratch/distribution/init"
if [[ ! -f $stock ]]
then
    stock="$scratch/distribution/main/init"
fi
install -m 755 "$stock" ex30-early/display/stock-init
python3 - <<'PY'
from pathlib import Path

display = Path("ex30-early/display")
stock = (display / "stock-init").read_text()
handoff = 'exec run-init ${drop_caps} "${rootmnt}" "${init}"'
if stock.count(handoff) != 1 or stock.index('mount -n -o move /proc') > stock.index(handoff):
    raise SystemExit("Unsupported initramfs root handoff")
start = '''if [ "$init" = /sbin/init ] && [ -f "$rootmnt/run/ex30-early-display/session.sh" ]
then
    if [ -f /ex30-early/display/spinner.sh ]
    then
        /ex30-early/busybox cp -R /ex30-early/display/spinner /ex30-early/display/spinner.sh "$rootmnt/run/ex30-early-display/" ||
            echo '<4>ex30-display: early spinner unavailable' > "$rootmnt/dev/kmsg"
    fi
    /ex30-early/busybox chroot "$rootmnt" /bin/sh /run/ex30-early-display/session.sh start ||
        echo '<4>ex30-display: continuing with the installed service' > "$rootmnt/dev/kmsg"
fi
'''
(display / "hdmi-init").write_text(stock.replace(handoff, start + handoff))
loader = Path("ex30-early/load")
source = loader.read_text()
unmount = '"$bb" umount "$tools/in"'
if source.count(unmount) != 1 or "/ex30-early/packed/" not in source:
    raise SystemExit("Unrecognised packed boot reader")
prepare = '''if [ ! -e "$tools/in/ex30-repair-pending" ] &&
    [ -f /scripts/local-bottom/ORDER ] && "$bb" cmp -s /init /ex30-early/display/stock-init
then
    echo '/bin/sh /ex30-early/display/session.sh prepare "$rootmnt" || echo "<4>ex30-display: early HDMI unavailable" > /dev/kmsg' >> /scripts/local-bottom/ORDER
    "$bb" cp /ex30-early/display/hdmi-init /init.ex30 && "$bb" chmod 755 /init.ex30 && "$bb" mv /init.ex30 /init
fi
'''
loader.write_text(source.replace(unmount, prepare + unmount))
PY
sh -n ex30-early/load
sh -n ex30-early/display/hdmi-init
sh -n ex30-early/display/session.sh
find . -print0 | sort -z | cpio --null -o -H newc --owner=0:0 --quiet | gzip -n -6 > "$scratch/early.img"
install -m 644 "$scratch/early.img" "$output"
