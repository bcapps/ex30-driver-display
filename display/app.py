#!/usr/bin/env python3
"""Wayland fallback for the Pi dashboard."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

import dashboard_loader


def main():
    dashboard_loader.activate()
    from dashboard import frame_painter

    window = Gtk.Window(title="EX30 Driver Display")
    window.set_decorated(False)
    area = Gtk.DrawingArea()
    window.add(area)
    paint = frame_painter(area.queue_draw, Gtk.main_quit)
    failure = None

    def draw_area(widget, ctx):
        # GTK otherwise logs callback exceptions and keeps the broken view alive.
        nonlocal failure
        try:
            paint(ctx, widget.get_allocated_width(), widget.get_allocated_height())
        except Exception as error:
            failure = error
            Gtk.main_quit()
        return False

    area.connect("draw", draw_area)
    window.connect("destroy", Gtk.main_quit)
    window.fullscreen()
    window.show_all()
    Gtk.main()
    if failure:
        raise failure
    dashboard_loader.stopped()


if __name__ == "__main__":
    main()
