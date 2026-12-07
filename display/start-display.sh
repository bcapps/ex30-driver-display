#!/bin/sh
/usr/bin/python3 -B /opt/ex30-display/native.py && exit 0
echo 'Native dashboard unavailable. Starting the Wayland dashboard.' >&2
exec /usr/bin/cage -- /usr/bin/python3 -B /opt/ex30-display/app.py
