#!/usr/bin/env python3
"""Wayland fallback for the Pi dashboard."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from dashboard import frame_painter


def main():
    window = Gtk.Window(title="EX30 Driver Display")
    window.set_decorated(False)
    area = Gtk.DrawingArea()
    window.add(area)
    paint = frame_painter(area.queue_draw, Gtk.main_quit)

    def draw_area(widget, ctx):
        paint(ctx, widget.get_allocated_width(), widget.get_allocated_height())
        return False

    area.connect("draw", draw_area)
    window.connect("destroy", Gtk.main_quit)
    window.fullscreen()
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
