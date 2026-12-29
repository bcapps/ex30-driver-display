#!/usr/bin/env python3
"""Wayland fallback for the Pi dashboard."""
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

import dashboard_loader


def main():
    window = Gtk.Window(title="EX30 Driver Display")
    window.set_decorated(False)
    area = Gtk.DrawingArea()
    window.add(area)

    def draw_area(widget, ctx):
        return draw(ctx, widget.get_allocated_width(), widget.get_allocated_height())

    with dashboard_loader.session(area.queue_draw, Gtk.main_quit) as draw:
        area.connect("draw", draw_area)
        window.connect("destroy", Gtk.main_quit)
        window.fullscreen()
        window.show_all()
        Gtk.main()


if __name__ == "__main__":
    main()
