#!/bin/sh
# Optional Pi 4 packed boot. systemd takes ownership of the same native process.
set -eu
state=/run/ex30-early-display
app=/opt/ex30-display
case "$1" in
prepare)
    root=$2
    unit=$root/etc/systemd/system/ex30-display.service
    [ -s "$root/var/lib/ex30-display/car" ] || exit 0
    [ -L "$root/etc/systemd/system/multi-user.target.wants/ex30-display.service" ] || exit 0
    [ -r "$root$app/native.py" ] || exit 0
    grep -Fxq 'User=ex30-display' "$unit" || exit 0
    grep -Fxq 'ExecStart=/bin/sh /opt/ex30-display/start-display.sh' "$unit" || exit 0
    /sbin/modprobe -d "$root" -a i2c_brcmstb vc4
    mkdir -p "$state"
    chmod 0755 "$state"
    cp "$0" "$state/session.sh"
    chmod 0644 "$state/session.sh"
    ;;
start)
    [ "$(stat -f -c %T /)" = overlayfs ] || exit 0
    findmnt -rn -M /media/root-ro -t ext4 -O ro >/dev/null || exit 0
    [ -s /var/lib/ex30-display/car ] && [ ! -e /run/ex30-display/request-repair ] || exit 0
    setting=/etc/systemd/system/ex30-display.service.d/rotation.conf
    rotation=0
    if [ -f "$setting" ]
    then
        rotation=$(sed -n 's/^Environment=EX30_ROTATION=//p' "$setting")
    fi
    case "$rotation" in 0|90|180|270) ;; *) exit 0 ;; esac
    # udev normally grants this group access after the early launcher runs.
    card=
    for entry in /sys/class/drm/card*/dev
    do
        parent=${entry%/dev}
        [ "$(readlink -f "$parent/device/driver")" = /sys/bus/platform/drivers/vc4-drm ] || continue
        card=/dev/dri/${parent##*/}
        break
    done
    [ -c "$card" ] && [ ! -L "$card" ] || exit 0
    chgrp video "$card"
    chmod 0660 "$card"
    export EX30_ROTATION="$rotation" STATE_DIRECTORY=/var/lib/ex30-display
    export RUNTIME_DIRECTORY=/run/ex30-display XDG_RUNTIME_DIR=/run/ex30-display
    export XDG_CACHE_HOME=/run/ex30-display/cache HOME=/nonexistent
    install -d -m 700 -o ex30-display -g ex30-display "$RUNTIME_DIRECTORY"

    # Buffer the first messages until journald and the ordinary unit can receive them.
    # The pipes live in a root-owned directory and require no writes to the SD card.
    mkfifo -m 600 "$state/output" "$state/journal"
    dropin=/run/systemd/system/ex30-display.service.d
    mkdir -p "$dropin"
    cat > "$dropin/85-early-hdmi.conf" <<'UNIT'
[Service]
Type=forking
PIDFile=/run/ex30-early-display/main.pid
ExecStart=
ExecStart=+/bin/sh /run/ex30-early-display/session.sh supervise
UNIT
    exec 3<>"$state/journal"
    run_user() {
        exec setpriv --reuid=ex30-display --regid=ex30-display --init-groups "$@"
    }
    if [ -r "$state/spinner.sh" ] && [ -c /dev/fb0 ] && [ "$rotation" = 90 ]
    then
        chgrp video /dev/fb0 && chmod 0660 /dev/fb0
        run_user /bin/sh "$state/spinner.sh" >&3 3>&- </dev/null &
    fi
    run_user /bin/sh "$state/session.sh" log < "$state/output" >&3 3>&- &
    relay=$!
    run_user /usr/bin/python3 -uB "$app/native.py" > "$state/output" 2>&1 3>&- </dev/null &
    pid=$!
    awk -v pid="$pid" '{ print pid, $22 }' "/proc/$pid/stat" > "$state/renderer.pid"
    awk -v pid="$relay" '{ print pid, $22 }' "/proc/$relay/stat" > "$state/relay.pid"
    ;;
log)
    while IFS= read -r line
    do
        read -r uptime _ < /proc/uptime
        printf '[%s] %s\n' "$uptime" "$line"
        case "$line" in
            'Connection screen drawn'|'Live dashboard drawn')
                if [ -r "$state/spinner.sh" ] && [ ! -e "$RUNTIME_DIRECTORY/first-frame" ]
                then
                    : > "$RUNTIME_DIRECTORY/first-frame"
                fi ;;
        esac
    done
    ;;
supervise)
    uid=$(id -u ex30-display)
    group=$(sed -n 's/^0:://p' /proc/self/cgroup)
    [ "$group" = /system.slice/ex30-display.service ]
    adopt() {
        read -r pid birth < "$1" &&
            [ "$(stat -c %u "/proc/$pid" 2>/dev/null)" = "$uid" ] &&
            awk -v birth="$birth" '$3 != "Z" && $22 == birth { live=1 } END { exit !live }' "/proc/$pid/stat" &&
            echo "$pid" > "/sys/fs/cgroup$group/cgroup.procs"
    }
    if [ -s "$state/relay.pid" ] && adopt "$state/relay.pid"
    then
        # Opening the FIFO as root precedes dropping privileges.
        setpriv --reuid=ex30-display --regid=ex30-display --init-groups cat < "$state/journal" &
    fi
    if [ -s "$state/renderer.pid" ] && adopt "$state/renderer.pid"
    then
        renderer=$pid
        echo "Supervising early HDMI dashboard, PID $renderer"
    else
        echo 'Starting the installed display service after early HDMI was unavailable.'
        setpriv --reuid=ex30-display --regid=ex30-display --init-groups /bin/sh "$app/start-display.sh" &
        renderer=$!
    fi
    rm -f "$state/renderer.pid" "$state/relay.pid"
    echo "$renderer" > "$state/main.pid"
    ;;
*) exit 2 ;;
esac
