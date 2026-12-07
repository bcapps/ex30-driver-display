#!/usr/bin/env python3
"""Fullscreen instrument display for Raspberry Pi OS."""
import traceback

import dbus
import gi
from dbus.mainloop.glib import DBusGMainLoop

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from bluez import AdapterNotReady, Receiver
from cluster import FaceTransition, WAITING_FOR_CAR, draw
from stream import Stream


def main():
    DBusGMainLoop(set_as_default=True)
    window = Gtk.Window(title="EX30 Driver Display")
    window.set_decorated(False)
    area = Gtk.DrawingArea()
    window.add(area)
    stream = Stream()
    receiver = None
    transition = FaceTransition()
    timer = interval = 0
    last_live = None

    def start_bluetooth():
        nonlocal receiver
        try:
            receiver = Receiver(dbus.SystemBus(), stream, area.queue_draw)
        except AdapterNotReady:
            GLib.timeout_add(500, start_bluetooth)
        except Exception:
            # Leaving the process releases any partially registered BlueZ objects.
            traceback.print_exc()
            Gtk.main_quit()
        else:
            area.queue_draw()
        return False

    def refresh():
        nonlocal timer, interval
        timer = interval = 0
        area.queue_draw()
        return False

    def paint(widget, ctx):
        nonlocal timer, interval, last_live
        if not stream.live:
            transition.progress(None)
        message = receiver.waiting if receiver else WAITING_FOR_CAR
        animating = draw(ctx, widget.get_allocated_width(), widget.get_allocated_height(), stream.fields,
                         stream.lettering, dark=stream.dark, message="" if stream.live else message,
                         transition=transition if stream.live else None)
        if last_live is None:
            GLib.idle_add(start_bluetooth)
        if last_live != stream.live:
            print("Live dashboard drawn" if stream.live else "Connection screen drawn", flush=True)
            last_live = stream.live
        if animating:
            delay = 16 if stream.live else 33
        else:
            delay = 125 if transition.mode == "charging" else 0
        if delay != interval:
            if timer:
                GLib.source_remove(timer)
            interval = delay
            timer = GLib.timeout_add(delay, refresh) if delay else 0
        return False

    area.connect("draw", paint)
    window.connect("destroy", Gtk.main_quit)
    window.fullscreen()
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
