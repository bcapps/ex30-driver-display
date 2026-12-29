"""Paint the same instruments and run the same Bluetooth session on either display backend."""
import math
import os
import signal
import time

import dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

from bluez import AdapterNotReady, Receiver
from cluster import FaceTransition, STARTING, WAITING_FOR_CAR, draw
from stream import HOLD_SECONDS, Stream
from updates import presented

WAIT_SECONDS = 30
QUIET_SECONDS = 6
ENERGY_FIELDS = {"range_m_aaos", "distance_unit", "soc_aaos", "usable_capacity_wh", "pack_capacity_wh",
                 "battery_low", "pack_temp_c"}


def frame_painter(redraw, stop, *, stream=None, on_live=presented):
    DBusGMainLoop(set_as_default=True)
    # An orderly service restart must not quarantine a working dashboard.
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, stop)
    if stream is None:
        stream = Stream()
    transition = FaceTransition()
    receiver = None
    last_status = None
    timer = 0
    power_retry_ms = 250
    rotation = os.environ.get("EX30_ROTATION", "0")
    if rotation not in ("0", "90", "180", "270"):
        print(f"Unsupported EX30_ROTATION {rotation!r}. Using 0 degrees.", flush=True)
        rotation = "0"

    def start_bluetooth():
        nonlocal receiver, power_retry_ms
        try:
            try:
                bus = dbus.SystemBus()
            except dbus.DBusException as error:
                if error.get_dbus_name() not in ("org.freedesktop.DBus.Error.FileNotFound",
                                                 "org.freedesktop.DBus.Error.NoServer"):
                    raise
                raise AdapterNotReady from error
            receiver = Receiver(bus, stream, redraw, stop)
            print("Classic telemetry listener ready", flush=True)
            redraw()
        except AdapterNotReady as error:
            if error.args:
                if power_retry_ms == 250:
                    print(str(error), flush=True)
                GLib.timeout_add(power_retry_ms, start_bluetooth)
                power_retry_ms = min(4000, power_retry_ms * 2)
            else:
                GLib.timeout_add(250, start_bluetooth)
        except Exception as error:
            stop(error)
        return False

    def refresh():
        nonlocal timer
        timer = 0
        redraw()
        return False

    def paint(ctx, width, height, present=None):
        nonlocal last_status, timer
        start = time.monotonic()
        fields = stream.fields if stream.live else {}
        refresh_in = None
        sleeping = False
        if stream.live:
            message = ""
            status = "Live dashboard drawn"
        else:
            transition.progress(None)
            message = receiver.waiting if receiver else WAITING_FOR_CAR
            status = "Connection screen drawn"
        if message == WAITING_FOR_CAR:
            elapsed = start - stream.last_frame
            if stream.parked or elapsed >= WAIT_SECONDS:
                sleeping = True
            elif stream.fields:
                # Stay on the driving face. A silent reconnect needs only two redraws.
                message = ""
                status = "Holding last dashboard"
                if elapsed < HOLD_SECONDS:
                    fields = stream.fields
                    refresh_in = HOLD_SECONDS - elapsed
                else:
                    fields = {k: v for k, v in stream.fields.items() if k in ENERGY_FIELDS}
                    refresh_in = WAIT_SECONDS - elapsed
            elif elapsed < QUIET_SECONDS:
                message = STARTING
        ctx.save()
        if rotation != "0":
            ctx.translate(*{"90": (width, 0), "180": (width, height), "270": (0, height)}[rotation])
            ctx.rotate(math.radians(int(rotation)))
            if rotation in ("90", "270"):
                width, height = height, width
        if sleeping:
            status = "Display asleep"
            ctx.set_source_rgb(0, 0, 0)
            ctx.paint()
            animating = False
        else:
            animating = draw(ctx, width, height, fields, dark=stream.dark,
                             message=message, transition=transition if stream.live else None)
        ctx.restore()
        if present:
            present(not sleeping)
        if status != last_status:
            print(status, flush=True)
            if stream.live:
                on_live()
            if last_status is None:
                GLib.idle_add(start_bluetooth)
            last_status = status
        if timer:
            GLib.source_remove(timer)
            timer = 0
        if animating or transition.mode == "charging":
            interval = (16 if stream.live else 33) if animating else 125
            delay = max(1, interval - int(1000 * (time.monotonic() - start)))
            timer = GLib.timeout_add(delay, refresh)
        elif refresh_in is not None:
            timer = GLib.timeout_add(math.ceil(refresh_in * 1000), refresh)

    return paint
