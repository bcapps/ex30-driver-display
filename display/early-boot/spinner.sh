#!/bin/sh
# The kernel owns this framebuffer until the dashboard's first native commit.
set -eu
cd /run/ex30-early-display/spinner
fb=/sys/class/graphics/fb0
[ "$(cat "$fb/name")" = vc4drmfb ]
[ "$(cat "$fb/virtual_size")" = 400,1280 ]
[ "$(cat "$fb/bits_per_pixel")" = 16 ]
[ "$(cat "$fb/stride")" = 800 ]
read -r row < row
dd if=first of=/dev/fb0 bs=32768 conv=notrunc status=none
read -r up unused < /proc/uptime
echo "[$up] Waiting spinner written to native framebuffer"
for cycle in 1 2 3 4
do
    for frame in f[0-9][0-9]
    do
        [ ! -e "$RUNTIME_DIRECTORY/first-frame" ] || exit 0
        dd if="$frame" of=/dev/fb0 bs=800 seek="$row" conv=notrunc status=none
        /bin/busybox usleep 87500
    done
done
