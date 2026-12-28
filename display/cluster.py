"""The Calm instrument face. All coordinates refer to its 1920 × 448 design."""
import math
import time
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import cairo
import gi

from stream import parking_state

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo

WIDTH, HEIGHT = 1920, 448
FADE_OFFSET = 4
OPD_ENTER, OPD_HOLD, OPD_EXIT = 0.18, 2.2, 0.22
TRIP_HANDOFF = 0.4
# In the EX90 artwork, a 64% charge fills about 61% of the panel width.
CHARGE_TRACK_WIDTH = WIDTH - 112
DRIVING_ENERGY_X = 192
# Novum range digits reach 61 px above this baseline and the battery row ends 57 px below it.
DRIVING_BASELINE = HEIGHT // 2 + 2
WELCOME_ENERGY_X = 1450
GEAR_X = 1868
# EX30 daylight palette and the darker EX90 instrument background.
DAY = ("#f0f0f0", "#444444", "#969696", "#d6d6d6", "#c52631", "#22764c")
NIGHT = ("#10141b", "#ffffff", "#99a5b3", "#555b64", "#ff443e", "#69d99b")
WELCOME_LABELS = ("Hello", "Brake and shift D/R to start")
STARTING = "Starting"
WAITING_FOR_CAR = "Waiting for car"
CHARGE_TITLES = {
    "charging": "Charging", "plugged": "Plugged in", "waiting": "Waiting",
    "full": "Done", "fault": "Charging fault",
}
REGULAR = Pango.Weight.NORMAL
LIGHT = Pango.Weight.SEMILIGHT
MEDIUM = Pango.Weight.MEDIUM


def font_context():
    fonts = PangoCairo.FontMap.new()
    directory = Path(__file__).resolve().parent / "fonts"
    for style in ("Regular", "SemiLight", "Medium"):
        fonts.add_font_file(str(directory / f"VolvoNovum-{style}.ttf"))
    context = fonts.create_context()
    context.set_round_glyph_positions(False)
    options = cairo.FontOptions()
    options.set_hint_metrics(cairo.HINT_METRICS_OFF)
    options.set_hint_style(cairo.HINT_STYLE_NONE)
    PangoCairo.context_set_font_options(context, options)
    return context


FONTS = font_context()


@lru_cache(maxsize=128)
def layout(text, size, weight=REGULAR, tracking=0):
    font = Pango.FontDescription()
    font.set_family("Volvo Novum")
    font.set_weight(weight)
    font.set_absolute_size(size * Pango.SCALE)
    line = Pango.Layout.new(FONTS)
    line.set_font_description(font)
    line.set_text(text, -1)
    attrs = Pango.AttrList()
    attrs.insert(Pango.attr_font_features_new("tnum,lnum,case" if text.endswith("%") else "tnum,lnum"))
    if tracking:
        attrs.insert(Pango.attr_letter_spacing_new(round(tracking * Pango.SCALE)))
    line.set_attributes(attrs)
    return line


def number(fields, key):
    value = fields.get(key)
    if type(value) in (int, float) and -3.403e38 <= value <= 3.403e38:
        return value
    return None


def rounded_text(value):
    return str(math.floor(value + 0.5))


def completed_units(value):
    # Division can leave an exact reading one float below it, e.g. 172199.808 m is 107 mi.
    return int(math.nextafter(value, math.inf))


def set_color(ctx, color, alpha=1):
    ctx.set_source_rgba(*(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)), alpha)


class PairingPrompt(NamedTuple):
    device_name: str


def text_width(text, size, weight=REGULAR):
    return layout(text, size, weight).get_size()[0] / Pango.SCALE


def paint_text(ctx, text, x, y, size, color, *, weight=REGULAR, align=0, tracking=0):
    line = layout(text, size, weight, tracking)
    width = line.get_size()[0] / Pango.SCALE
    set_color(ctx, color)
    ctx.move_to(x - width * align, y - line.get_baseline() / Pango.SCALE)
    PangoCairo.show_layout(ctx, line)
    return width


def paint_speed(ctx, text, face_height, ink):
    # Volvo's tabular zero is 100 by 139 pixels with 114 pixels between digit centres.
    zero = layout("0", 216)
    bounds, logical = zero.get_extents()
    height = 0.34 * face_height
    ctx.save()
    ctx.translate(954, HEIGHT / 2 + 0.148 * face_height)
    ctx.scale(0.72 * height * Pango.SCALE / bounds.width, height * Pango.SCALE / bounds.height)
    baseline = (zero.get_baseline() - bounds.y - bounds.height) / Pango.SCALE
    tracking = (1.14 * bounds.width - logical.width) / Pango.SCALE
    paint_text(ctx, text, 0, baseline, 216, ink, align=0.5, tracking=tracking)
    ctx.restore()


def battery(ctx, x, y, percent, ink):
    set_color(ctx, ink)
    ctx.set_line_width(2.75)
    ctx.rectangle(x, y, 50, 24)
    ctx.stroke()
    ctx.rectangle(x + 52, y + 7, 3, 10)
    if percent is not None:
        ctx.rectangle(x + 3, y + 3, 44 * percent / 100, 18)
    ctx.fill()


def battery_ink(percent, low, dark):
    level = completed_units(percent) if percent is not None else 100
    if level <= 5:
        return NIGHT[4] if dark else DAY[4]
    if level <= 10:
        return "#ff9956" if dark else "#ac5017"
    if level <= 15 or low is True:
        return "#ffbd53" if dark else "#936300"
    return NIGHT[1] if dark else DAY[1]


def snowflake(ctx, x, y, radius, color):
    # Six spokes, each with a single fork, like the EX30 temperature glyph.
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(radius, radius)
    set_color(ctx, color)
    ctx.set_line_width(0.12)
    ctx.set_line_cap(cairo.LINE_CAP_BUTT)
    ctx.new_path()
    for _ in range(6):
        ctx.move_to(0, 0)
        ctx.line_to(0, -1)
        ctx.move_to(-0.24, -0.76)
        ctx.line_to(0, -0.52)
        ctx.line_to(0.24, -0.76)
        ctx.rotate(math.tau / 6)
    ctx.stroke()
    ctx.restore()


def cold_pack(fields):
    celsius = number(fields, "pack_temp_c")
    return celsius is not None and celsius < 0


def gear_column(ctx, gear, ink, track):
    if gear not in ("P", "R", "N", "D"):
        return
    # Park replaces Neutral in the centre slot.
    for i, letter in enumerate("RPD" if gear == "P" else "RND"):
        y = 208 + (i - 1) * 60
        chosen = letter == gear
        if chosen:
            set_color(ctx, track)
            ctx.new_path()
            ctx.arc(GEAR_X, y, 28, 0, math.tau)
            ctx.fill()
        paint_text(ctx, letter, GEAR_X, y + 14, 40, ink, weight=MEDIUM if chosen else LIGHT, align=0.5)


def turn_arrows(ctx, mask, color):
    if type(mask) is not int or mask not in (1, 2, 3):
        return
    ctx.new_path()
    # The AAOS left flag is 0x2 and the right flag is 0x1.
    for bit, x, direction in ((2, WIDTH / 3, -1), (1, 2 * WIDTH / 3, 1)):
        if mask & bit:
            ctx.move_to(x + direction * 24, 41)
            for dx, dy in ((3, -18), (3, -8), (-24, -8), (-24, 8), (3, 8), (3, 18)):
                ctx.line_to(x + direction * dx, 41 + dy)
            ctx.close_path()
    set_color(ctx, color)
    ctx.fill()


def lightning(ctx, x, y, scale, ink):
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(scale, scale)
    set_color(ctx, ink)
    ctx.move_to(5, -21)
    for point in ((-11, 3), (-1, 3), (-5, 19), (11, -6), (1, -6)):
        ctx.line_to(*point)
    ctx.close_path()
    ctx.fill()
    ctx.restore()


def power_meter(ctx, milliwatts, ink, track, regen):
    # Battery power is positive under regen in the fork's wire convention.
    x, neutral = 1785, 211
    set_color(ctx, track)
    ctx.rectangle(x, 105, 9, 210)
    ctx.fill()
    kw = milliwatts / 1_000_000
    length = min(abs(kw) / (100 if kw > 0 else 200), 1) * 104
    set_color(ctx, regen if kw > 0 else ink)
    ctx.rectangle(x, neutral if kw >= 0 else neutral - length, 9, length)
    ctx.fill()
    lightning(ctx, x - 29, neutral, 1, ink)


def charge_plug(ctx, ink):
    ctx.save()
    ctx.translate(GEAR_X, 400)
    set_color(ctx, ink)
    ctx.set_line_width(5)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.new_path()
    ctx.move_to(-3, 0)
    ctx.line_to(-23, 0)
    ctx.arc_negative(-23, 7, 7, -math.pi / 2, -3 * math.pi / 2)
    ctx.line_to(-12, 14)
    ctx.arc(-12, 21, 7, -math.pi / 2, math.pi / 2)
    ctx.line_to(-25, 28)
    for y in (-6, 6):
        ctx.move_to(17, y)
        ctx.line_to(29, y)
    ctx.stroke()
    ctx.arc(9, 0, 14, math.pi / 2, 3 * math.pi / 2)
    ctx.line_to(20, -14)
    ctx.line_to(20, 14)
    ctx.fill()
    ctx.restore()


DISTANCE_METRES = {"mi": 1609.344, "km": 1000, "m": 1}


def distance_reading(fields, key):
    distance = number(fields, key)
    unit = fields.get("distance_unit", "km")
    divisor = DISTANCE_METRES.get(unit)
    if distance is not None and distance >= 0 and divisor:
        return completed_units(distance / divisor), unit
    return None


def battery_percent(fields):
    energy = number(fields, "soc_aaos")
    capacity = number(fields, "usable_capacity_wh")
    if capacity is None or capacity <= 0:
        capacity = number(fields, "pack_capacity_wh")
    if energy is not None and energy >= 0 and capacity is not None and capacity > 0:
        return min(100, 100 * energy / capacity)
    return None


class PercentLabel:
    """A number and a smaller percent sign aligned at the bottom of their ink."""
    def __init__(self, text, size, weight):
        self.text = text
        self.size = size
        self.weight = weight
        digit = layout("0", size, weight)
        sign = layout("%", size, weight)
        digit_ink = digit.get_extents()[0]
        sign_ink = sign.get_extents()[0]
        scale = 0.72 * digit_ink.height / sign_ink.height
        self.sign_size = size * scale
        bottom = digit_ink.y + digit_ink.height - digit.get_baseline()
        self.sign_y = (bottom - scale * (sign_ink.y + sign_ink.height - sign.get_baseline())) / Pango.SCALE
        self.sign_x = text_width(text, size, weight) + size * (2 / 39)
        self.width = self.sign_x + text_width("%", self.sign_size, weight)
        self.baseline_from_center = (digit_ink.height / 2 - bottom) / Pango.SCALE

    def paint(self, ctx, x, y, ink):
        paint_text(ctx, self.text, x, y, self.size, ink, weight=self.weight)
        paint_text(ctx, "%", x + self.sign_x, y + self.sign_y, self.sign_size, ink, weight=self.weight)
        return self.width


def paint_percent(ctx, percent, x, y, size, ink, weight):
    if percent is None:
        return paint_text(ctx, "–", x, y, size, ink)
    return PercentLabel(str(completed_units(percent)), size, weight).paint(ctx, x, y, ink)


def charging_kw(fields):
    power = number(fields, "battery_power_mw")
    return power / 1_000_000 if power is not None and power >= 100_000 else None


def display_mode(fields):
    if parking_state(fields) is False:
        return "driving"
    gear = fields.get("gear_selected")
    plugged = fields.get("charge_port_connected")
    if plugged is not False:
        state = fields.get("charge_state")
        if state in ("charging", "full", "fault"):
            return state
        if state is None and plugged is True and gear == "P" and charging_kw(fields) is not None:
            return "charging"
        if plugged is True:
            return "waiting" if state == "idle" else "plugged"
    if fields.get("start_cue") == "welcome" and gear == "P" and number(fields, "speed_display_aaos") == 0:
        return "welcome"
    if gear == "P" and (number(fields, "trip_m") or 0) > 0 and (number(fields, "trip_seconds") or 0) > 0:
        return "trip"
    return "driving"


class ChargePower:
    """Show whole kW without flickering at rounding boundaries."""
    def __init__(self):
        self.kw = self.changed_at = None

    def update(self, kw):
        # Allow 0.2 kW of noise beyond the half-kW boundary before timing a change.
        if kw is not None and self.kw is not None:
            if abs(kw - self.kw) < 0.7:
                self.changed_at = None
                return self.kw
            now = time.monotonic()
            if self.changed_at is None:
                self.changed_at = now
            if now - self.changed_at < 3:
                return self.kw
        self.kw = math.floor(kw + 0.5) if kw is not None else None
        self.changed_at = None
        return self.kw


def hours_minutes(total_minutes):
    hours, minutes = divmod(total_minutes, 60)
    return [(str(n), unit) for n, unit in ((hours, "h"), (minutes, "min")) if n]


def charge_duration(remaining):
    if type(remaining) is not int or remaining <= 0:
        return None
    return " ".join(f"{value} {unit}" for value, unit in hours_minutes(remaining))


def paint_charging(ctx, fields, dark, mode, kw):
    ink = NIGHT[1] if dark else "#202926"
    percent = battery_percent(fields)
    top, bottom = 70, 401
    set_color(ctx, "#242931" if dark else "#e4e7e6")
    ctx.rectangle(0, top, CHARGE_TRACK_WIDTH, bottom - top)
    ctx.fill()
    if percent:
        if mode in ("charging", "full"):
            fill = "#237d49" if dark else "#55b97c"
        elif mode == "fault":
            fill = "#d83223" if dark else "#ff8c80"
        else:
            fill = "#444b55" if dark else "#d1d4d5"
        alpha = 0.92 + 0.08 * math.cos(time.monotonic() * math.tau / 4) if mode == "charging" else 1
        set_color(ctx, fill, alpha)
        ctx.rectangle(0, top, CHARGE_TRACK_WIDTH * percent / 100, bottom - top)
        ctx.fill()

    charge_x, status_x = 192, 1076
    icon = battery_ink(percent, fields.get("battery_low"), dark)
    if mode == "charging":
        lightning(ctx, 110, 184, 1.78, icon)
    else:
        battery(ctx, 82, 166, percent, icon)
    width = paint_percent(ctx, percent, charge_x, 242, 181, ink, REGULAR)
    if cold_pack(fields):
        snowflake(ctx, charge_x + width + 32, 178, 20, ink)

    def detail(x, label, value):
        paint_text(ctx, label, x, 295, 31, ink, weight=LIGHT)
        paint_text(ctx, value, x, 343, 43, ink)

    distance = distance_reading(fields, "range_m_aaos")
    if distance:
        value, unit = distance
        detail(charge_x, "Range", f"{value} {unit}")

    paint_text(ctx, CHARGE_TITLES[mode], status_x, 214, 82, ink)
    if mode == "fault":
        paint_text(ctx, "Charging interrupted", status_x, 282, 39, ink)
    elif mode == "charging":
        duration = charge_duration(fields.get("charge_minutes_remaining"))
        if duration:
            advance = paint_text(ctx, "Done in", status_x, 282, 39, ink, weight=LIGHT)
            paint_text(ctx, duration, status_x + advance + 16, 282, 39, ink)
        if kw is not None:
            detail(450, "Power", f"{kw} kW" if kw else "<1 kW")

    target = number(fields, "charge_target_pct")
    if target is not None and 0 <= target <= 100:
        marker = CHARGE_TRACK_WIDTH * target / 100
        tick_height = 47
        set_color(ctx, ink)
        ctx.rectangle(max(0, marker - 3), bottom - tick_height, 6, tick_height)
        ctx.fill()
        limit = PercentLabel(rounded_text(target), 36, REGULAR)
        label_x = marker + 13
        if label_x + limit.width > CHARGE_TRACK_WIDTH:
            label_x = marker - 13 - limit.width
        limit.paint(ctx, label_x, bottom - tick_height / 2 + limit.baseline_from_center, ink)


def paint_welcome(ctx, fields, dark):
    ink = NIGHT[1] if dark else "#2e2e2e"
    paint_text(ctx, WELCOME_LABELS[0], 320, 211, 88, ink, weight=MEDIUM)
    paint_text(ctx, WELCOME_LABELS[1], 320, 268, 32, ink)
    odometer = distance_reading(fields, "odometer_m")
    if odometer:
        value, unit = odometer
        x = WELCOME_ENERGY_X
        for token in f"{value:,}".split(",") + [unit]:
            x += paint_text(ctx, token, x, 361, 28, ink, weight=LIGHT) + 6
    paint_energy(ctx, fields, dark, WELCOME_ENERGY_X, 200)


def paint_energy(ctx, fields, dark, left, baseline):
    ink = NIGHT[1] if dark else DAY[1]
    distance = distance_reading(fields, "range_m_aaos")
    if distance:
        value, unit = distance
        digits = str(value)
        # Metres can take six digits in the same space as three miles or km digits.
        width = text_width(digits, 88)
        size = 88 * min(1, 200 / width)
        advance = paint_text(ctx, digits, left, baseline, size, ink)
        paint_text(ctx, unit, left + advance + 5, baseline, 33, ink, weight=LIGHT)

    percent = battery_percent(fields)
    low = fields.get("battery_low")
    cold = cold_pack(fields)
    if percent is not None or low is True or cold:
        battery(ctx, left + 4, baseline + 30, percent, battery_ink(percent, low, dark))
        x = left + 69
        x += paint_percent(ctx, percent, x, baseline + 57, 44, ink, LIGHT)
        if cold:
            snowflake(ctx, x + 26, baseline + 41, 16, ink)


def paint_panel(ctx, center, width, height, dark, night_color):
    x, y = center - width / 2, (HEIGHT - height) / 2

    def rounded_rect(x, y, w, h, r):
        ctx.new_sub_path()
        corners = ((x + w - r, y + r), (x + w - r, y + h - r), (x + r, y + h - r), (x + r, y + r))
        for i, (cx, cy) in enumerate(corners):
            ctx.arc(cx, cy, r, (i - 1) * math.pi / 2, i * math.pi / 2)
        ctx.close_path()
        ctx.fill()

    for d in range(14, 0, -1):
        set_color(ctx, "#030a16", (0.035 if dark else 0.012) * (1 - d / 15))
        rounded_rect(x - d, y + 6 - d, width + 2 * d, height + 2 * d, 25 + d)
    set_color(ctx, night_color if dark else "#ffffff")
    rounded_rect(x, y, width, height, 25)


def paint_opd(ctx, level, dark):
    paint_panel(ctx, 1410, 406, 212, dark, "#2a303a")
    paint_text(ctx, "One Pedal Drive", 1410, 198, 39, "#c4ccd7" if dark else "#666b72", align=0.5)
    paint_text(ctx, level.capitalize(), 1410, 282, 83, NIGHT[1] if dark else DAY[1], align=0.5)


def trip_rows(fields):
    metres, seconds = fields["trip_m"], int(fields["trip_seconds"])
    unit = fields.get("distance_unit", "km")
    distance = metres / DISTANCE_METRES[unit]
    rows = [
        ("Distance", [(f"{distance:.0f}" if unit == "m" else f"{distance:.1f}", unit)]),
        ("Time", hours_minutes(seconds // 60) or [(str(seconds), "s")]),
    ]
    wh = number(fields, "trip_wh")
    if wh is not None and wh > 0:
        value, units = (distance * 1000 / wh, "mi/kWh") if unit == "mi" else (100 * wh / metres, "kWh/100 km")
        rows.append(("Efficiency", [(f"{value:.1f}", units)]))
    return rows


def paint_trip(ctx, fields, dark):
    rows = trip_rows(fields)
    muted = "#a6b2c0" if dark else "#626e79"
    ink = "#d1d9e3" if dark else "#596470"
    left, right = 721, 1187
    offset = (3 - len(rows)) * 34
    paint_panel(ctx, 954, 552, 352 - 2 * offset, dark, "#242a33")
    paint_text(ctx, "This drive", 954, 119 + offset, 43, "#e0e6ed" if dark else "#464f59", align=0.5)
    set_color(ctx, "#414852" if dark else "#dee2e5")
    ctx.rectangle(left, 150 + offset, right - left, 1.7)
    ctx.fill()
    for i, (label, values) in enumerate(rows):
        y = 217 + offset + i * 68
        label_width = paint_text(ctx, label, left, y, 37, muted)
        width = sum(text_width(v, 50, LIGHT) + 7 + text_width(u, 36, LIGHT) + 17 for v, u in values) - 17
        scale = min(1, (right - left - label_width - 20) / width)
        x = right - width * scale
        for value, unit in values:
            x += paint_text(ctx, value, x, y, 50 * scale, ink, weight=LIGHT) + 7 * scale
            x += paint_text(ctx, unit, x, y, 36 * scale, muted, weight=LIGHT) + 17 * scale


def paint_driving(ctx, fields, face_height, dark):
    _, ink, _, track, _, regen = NIGHT if dark else DAY
    speed = number(fields, "speed_display_aaos")
    unit = fields.get("speed_unit", "km/h")
    factor = {"mph": 3600 / 1609.344, "km/h": 3.6, "m/s": 1}.get(unit)
    if speed is not None and factor is not None:
        paint_speed(ctx, rounded_text(abs(speed) * factor), face_height, ink)
        paint_text(ctx, unit, 954, 351, 37, ink, align=0.5)
    else:
        paint_text(ctx, "–", 954, 291, 210, ink, align=0.5)

    power = number(fields, "battery_power_mw")
    if power is not None:
        power_meter(ctx, power, ink, track, regen)


class FaceTransition:
    def __init__(self):
        self.mode = self.previous = None
        self.started = 0
        self.departure = 0
        self.charge_power = ChargePower()
        self.trip = None

    def progress(self, mode):
        now = time.monotonic()
        elapsed = min(1, (now - self.started) / 0.32)
        progress = elapsed * elapsed * (3 - 2 * elapsed)
        if mode != self.mode:
            self.charge_power.update(None)
            if mode is None:
                self.trip = None
            self.departure = progress
            self.previous, self.mode = self.mode, mode
            self.started = now
            progress = 0
        if mode is None or (mode == "driving" and self.previous is None):
            return 1
        return progress

    def trip_progress(self, fields, progress):
        # The car drops the summary as soon as we shift. Keep it just for the exit.
        if self.mode == "trip":
            self.trip = fields
            return progress
        if self.trip and self.previous == "trip" and progress < 1 and not fields.get("speed_display_aaos"):
            return self.departure * (1 - progress)
        self.trip = None
        return 0


def fade(ctx, opacity, painter, *args, offset=FADE_OFFSET):
    if opacity >= 1:
        painter(ctx, *args)
    elif opacity > 0:
        ctx.save()
        ctx.translate(0, offset * (1 - opacity))
        ctx.push_group()
        painter(ctx, *args)
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(opacity)
        ctx.restore()


def paint_driving_cue(ctx, fields, dark, opd_age):
    if opd_age is not None and opd_age < OPD_HOLD + OPD_EXIT:
        entering = opd_age < OPD_HOLD
        opacity = opd_age / OPD_ENTER if entering else 1 - (opd_age - OPD_HOLD) / OPD_EXIT
        fade(ctx, opacity, paint_opd, fields["one_pedal_drive"], dark, offset=16 if entering else -12)
        return opd_age < OPD_ENTER or not entering
    if fields.get("start_cue") == "ready" and fields.get("gear_selected") in ("D", "R"):
        paint_text(ctx, "READY", 1360, DRIVING_BASELINE, 36, "#70bd85" if dark else "#208a44", align=0.5)
    return False


def draw(ctx, width, height, fields, *, dark=False, message="", transition=None, opd_age=None):
    bg, ink, secondary, track, brake, green = NIGHT if dark else DAY
    mode = display_mode(fields)
    progress = transition.progress(mode) if transition else 1
    set_color(ctx, bg)
    ctx.paint()
    scale = min(width / WIDTH, height / HEIGHT)
    if scale <= 0:
        return False
    ctx.save()
    ctx.translate((width - WIDTH * scale) / 2, (height - HEIGHT * scale) / 2)
    ctx.scale(scale, scale)
    if isinstance(message, PairingPrompt):
        paint_text(ctx, "In the car, select", WIDTH / 2, HEIGHT / 2 - 20, 38, secondary, align=0.5)
        paint_text(ctx, message.device_name, WIDTH / 2, HEIGHT / 2 + 64, 72, ink, weight=MEDIUM, align=0.5)
        ctx.restore()
        return False
    if message in (STARTING, WAITING_FOR_CAR):
        x, y, radius = WIDTH / 2, HEIGHT / 2, 26
        ctx.set_line_width(4)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        set_color(ctx, secondary, 0.32)
        ctx.new_path()
        ctx.arc(x, y, radius, 0, math.tau)
        ctx.stroke()
        start = math.tau * ((time.monotonic() / 1.4) % 1)
        set_color(ctx, ink)
        ctx.arc(x, y, radius, start, start + math.tau / 3)
        ctx.stroke()
        if message == WAITING_FOR_CAR:
            paint_text(ctx, message, x, y + 100, 38, secondary, align=0.5)
        ctx.restore()
        return True
    # Fade out the centre reading before lettering appears in the same space.
    trip = transition.trip_progress(fields, progress) if transition else int(mode == "trip")
    instruments = 1 - trip / TRIP_HANDOFF
    card = (trip - TRIP_HANDOFF) / (1 - TRIP_HANDOFF)
    animating = progress < 1
    if mode == "welcome":
        fade(ctx, min(progress, instruments), paint_welcome, fields, dark)
    elif mode in CHARGE_TITLES:
        power = transition.charge_power if transition else ChargePower()
        kw = power.update(charging_kw(fields)) if mode == "charging" else None
        fade(ctx, min(progress, instruments), paint_charging, fields, dark, mode, kw)
        fade(ctx, card, paint_energy, fields, dark, DRIVING_ENERGY_X, DRIVING_BASELINE)
    else:
        fade(ctx, instruments, paint_driving, fields, min(height / scale, WIDTH / 4), dark, offset=-10)
        paint_energy(ctx, fields, dark, DRIVING_ENERGY_X, DRIVING_BASELINE)
        if mode == "driving" and not trip:
            animating |= paint_driving_cue(ctx, fields, dark, opd_age)
        if progress < 1 and transition.previous == "welcome":
            ctx.push_group()
            set_color(ctx, bg)
            ctx.paint()
            ctx.translate(0, FADE_OFFSET * transition.departure * progress)
            fade(ctx, transition.departure, paint_welcome, fields, dark)
            ctx.pop_group_to_source()
            ctx.paint_with_alpha(1 - progress)
    fade(ctx, card, paint_trip, transition.trip if transition else fields, dark, offset=20)
    gear_column(ctx, fields.get("gear_selected"), ink, track)
    if fields.get("parking_brake") is True:
        paint_text(ctx, "PARK", GEAR_X + 12, 53, 39, brake, align=1)
    if fields.get("charge_port_connected") is True:
        charge_plug(ctx, ink)
    turn_arrows(ctx, fields.get("turn_signal_lights"), green)
    if message:
        paint_text(ctx, message, 960, 404, 30, secondary, align=0.5)
    ctx.restore()
    return animating
