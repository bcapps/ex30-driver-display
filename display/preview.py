"""Render the documented example through the same painter as the live Pi."""
import argparse
from pathlib import Path

import cairo

from cluster import draw
from stream import OPD_LEVELS

EXAMPLE = {
    "speed_display_aaos": 0, "speed_unit": "km/h",
    "range_m_aaos": 488000, "distance_unit": "km",
    "soc_aaos": 57600, "usable_capacity_wh": 64000,
    "gear_selected": "P", "parking_brake": True, "battery_power_mw": 0,
}

CHARGING_EXAMPLE = {
    "charge_state": "charging", "charge_port_connected": True,
    "gear_selected": "P", "speed_display_aaos": 0, "parking_brake": True,
    "soc_aaos": 96000, "usable_capacity_wh": 150000,
    "range_m_aaos": 384000, "distance_unit": "km", "battery_power_mw": 22_000_000,
    "charge_minutes_remaining": 75, "charge_target_pct": 90,
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("day", "night"))
    parser.add_argument("output", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--charging", nargs="?", const="charging",
                       choices=("charging", "plugged", "idle", "full", "fault"),
                       help="Show a parked charging state (defaults to active charging)")
    modes.add_argument("--welcome", action="store_true", help="Show the pre-drive greeting")
    modes.add_argument("--ready", action="store_true", help="Show the first shift into Drive")
    modes.add_argument("--opd", choices=OPD_LEVELS, help="Show a One Pedal Drive change")
    modes.add_argument("--trip", action="store_true", help="Show the summary after parking")
    modes.add_argument("--gear", choices="PRND", help="Show the driving instruments in this gear")
    signals = {"right": 1, "left": 2, "hazards": 3}
    parser.add_argument("--signals", choices=signals, help="Show the lit phase of the selected turn signals")
    args = parser.parse_args()
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1920, 480)
    fields = dict(EXAMPLE)
    if args.welcome:
        fields.update(start_cue="welcome", odometer_m=1_897_750)
    elif args.ready:
        fields.update(start_cue="ready", gear_selected="D", parking_brake=False)
    elif args.opd:
        fields.update(one_pedal_drive=args.opd, gear_selected="D", parking_brake=False,
                      speed_unit="mph", speed_display_aaos=45 * 0.44704, battery_power_mw=-22_000_000,
                      distance_unit="mi", range_m_aaos=313000, soc_aaos=78, usable_capacity_wh=100)
    elif args.trip:
        fields.update(trip_m=36050, trip_seconds=2280, trip_wh=6580, distance_unit="mi",
                      range_m_aaos=277300, soc_aaos=68, usable_capacity_wh=100)
    elif args.gear:
        fields.update(gear_selected=args.gear, parking_brake=args.gear == "P")
    elif args.charging:
        fields = dict(CHARGING_EXAMPLE, charge_state=args.charging)
        if args.charging == "plugged":
            del fields["charge_state"], fields["battery_power_mw"]
        elif args.charging == "fault":
            fields.update(soc_aaos=123000, range_m_aaos=321868.8, distance_unit="mi")
        elif args.charging == "full":
            fields["soc_aaos"] = fields["usable_capacity_wh"] * fields["charge_target_pct"] / 100
    if args.signals:
        fields["turn_signal_lights"] = signals[args.signals]
    draw(cairo.Context(surface), 1920, 480, fields, dark=args.mode == "night", opd_age=1 if args.opd else None)
    surface.write_to_png(str(args.output))
