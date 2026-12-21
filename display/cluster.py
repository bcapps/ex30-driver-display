"""The Calm instrument face. All coordinates refer to its 1920 × 448 design."""
import base64
import io
import math
import struct
import time
from typing import NamedTuple

import cairo

WIDTH, HEIGHT = 1920, 448
FADE_OFFSET = 4
# In the EX90 artwork, a 64% charge fills about 61% of the panel width.
CHARGE_TRACK_WIDTH = WIDTH - 112
DRIVING_ENERGY_X = 192
PARKED_ENERGY_X = 1450
GEAR_X = 1868
# EX30 daylight palette and the darker EX90 instrument background.
DAY = ("#f0f0f0", "#444444", "#969696", "#d6d6d6", "#c52631", "#22764c")
NIGHT = ("#10141b", "#ffffff", "#99a5b3", "#555b64", "#ff443e", "#69d99b")
DIGITS_AND_GEARS = tuple("0123456789PRND")
READINGS = DIGITS_AND_GEARS + ("km/h", "mph", "m/s", "mi", "km", "m", "%", "–")
WELCOME_LABELS = ("Hello", "Brake and shift D/R to start")
WAITING_FOR_CAR = "Waiting for car"
CHARGE_TITLES = {
    "charging": "Charging", "plugged": "Plugged in", "waiting": "Waiting",
    "full": "Done", "fault": "Charging fault",
}
# Keep the version 4 tile order for cars running the existing companion.
CAPTIONS = (
    ("Charging", 72), ("Done in", 72), ("h", 72), ("min", 72), ("kW", 72), (".", 72),
    ("Hello", 88), ("Press the brake and select D or R to start", 32),
    ("Plugged in", 64), ("Target reached", 64), ("Charging fault", 64), ("READY", 64),
)


def number(fields, key):
    value = fields.get(key)
    if type(value) in (int, float) and -3.403e38 <= value <= 3.403e38:
        return value
    return None


def whole(value):
    return str(math.floor(value + 0.5))


def set_color(ctx, color, alpha=1):
    ctx.set_source_rgba(*(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)), alpha)


class PairingPrompt(NamedTuple):
    device_name: str


class Glyph(NamedTuple):
    x: int
    y: int
    width: int
    height: int
    baseline: int
    em: int
    advance: float


class Lettering:
    """Monochrome text painted by Android. No font software is sent to the Pi."""
    def __init__(self, frame):
        if frame.get("version") != 4:
            raise ValueError("Unsupported lettering")
        instruments = READINGS + DIGITS_AND_GEARS
        advances = frame["advances"]
        if len(advances) != len(instruments) + len(CAPTIONS) or any(
                type(w) not in (int, float) or not 0 < w <= (316 if i < len(instruments) else 636)
                for i, w in enumerate(advances)):
            raise ValueError("Invalid lettering advances")
        caption_top = (len(instruments) + 5) // 6 * 192
        height = caption_top + (len(CAPTIONS) + 2) // 3 * 96
        png = base64.b64decode(frame["png"], validate=True)
        if png[:8] != b"\x89PNG\r\n\x1a\n" or png[12:16] != b"IHDR" or png[16:24] != struct.pack(">II", 1920, height):
            raise ValueError("Unexpected lettering image size")
        self.surface = cairo.ImageSurface.create_from_png(io.BytesIO(png))
        normal, selected = {}, {}
        for i, label in enumerate(instruments):
            face = normal if i < len(READINGS) else selected
            baseline, em = (174, 216) if label.isdigit() else (150, 128)
            face[label] = Glyph(i % 6 * 320, i // 6 * 192, 320, 192, baseline, em, advances[i])
        for i, (label, em) in enumerate(CAPTIONS):
            normal[label] = Glyph(i % 3 * 640, caption_top + i // 3 * 96, 640, 96, 72, em, advances[len(instruments) + i])
        self.faces = (normal, normal | selected)
        self.zero_ink = self.measure_ink(selected["0"])
        _, digit_height, digit_bottom = self.measure_ink(normal["0"])
        _, sign_height, sign_bottom = self.measure_ink(normal["%"])
        self.digit_ink = (digit_height / 216, digit_bottom / 216)
        self.percent_ink = (sign_height / 128, sign_bottom / 128)

    def measure_ink(self, glyph):
        tile = cairo.ImageSurface(cairo.FORMAT_A8, glyph.width, glyph.height)
        ctx = cairo.Context(tile)
        ctx.set_source_surface(self.surface, -glyph.x, -glyph.y)
        ctx.paint()
        tile.flush()
        mask = bytes(tile.get_data()).translate(bytes(128) + b"\xff" * 128)
        rows = [mask[y:y + glyph.width] for y in range(0, len(mask), tile.get_stride())]
        ink = [(y, row.find(b"\xff"), row.rfind(b"\xff")) for y, row in enumerate(rows) if b"\xff" in row]
        if not ink:
            raise ValueError("Empty instrument glyph")
        left = min(left for _, left, _ in ink)
        right = max(right for _, _, right in ink) + 1
        bottom = ink[-1][0] + 1
        return right - left, bottom - ink[0][0], bottom - glyph.baseline

    def glyphs(self, text, weight):
        face = self.faces[weight]
        return [face[text]] if text in face else [face[char] for char in text]

    def draw(self, ctx, text, x, y, size, weight, align, tracking=0):
        glyphs = self.glyphs(text, weight)
        width = sum(g.advance * (size / g.em) for g in glyphs) + tracking * (len(glyphs) - 1)
        ctx.save()
        ctx.translate(x - width * align, y)
        for glyph in glyphs:
            scale = size / glyph.em
            ctx.save()
            ctx.scale(scale, scale)
            ctx.rectangle(-4, -glyph.baseline, glyph.width, glyph.height)
            ctx.clip()
            ctx.mask_surface(self.surface, -4 - glyph.x, -glyph.baseline - glyph.y)
            ctx.restore()
            ctx.translate(glyph.advance * scale + tracking, 0)
        ctx.restore()
        return width


def text_width(ctx, text, size, lettering=None, weight=0):
    if lettering is not None:
        return sum(g.advance * (size / g.em) for g in lettering.glyphs(text, weight))
    ctx.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL,
                         cairo.FONT_WEIGHT_BOLD if weight else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
    return ctx.text_extents(text)[4]


def paint_text(ctx, text, x, y, size, color, lettering=None, weight=0, align=0):
    set_color(ctx, color)
    if lettering is not None:
        return lettering.draw(ctx, text, x, y, size, weight, align)
    # Setup messages and standalone previews use the local font.
    width = text_width(ctx, text, size, weight=weight)
    ctx.move_to(x - width * align, y)
    ctx.show_text(text)
    return width


def paint_speed(ctx, text, face_height, ink, lettering):
    ctx.save()
    if lettering is None:
        ctx.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(216)
        _, top, width, height, _, _ = ctx.text_extents("0")
        descent = top + height
    else:
        width, height, descent = lettering.zero_ink
    # EX90 Calm supplies the size and placement. The EX30 strip's zero is
    # 100 by 139 pixels, with 12 pixels of clear space after the preceding 8.
    ink_height = 0.34 * face_height
    ctx.translate(954, HEIGHT / 2 + 0.148 * face_height)
    ctx.scale(0.72 * ink_height / width, ink_height / height)
    if lettering is None:
        paint_text(ctx, text, 0, -descent, 216, ink, align=0.5)
    else:
        set_color(ctx, ink)
        # The centres of the 8 and 0 are 114 pixels apart for a 100-pixel-wide zero.
        tracking = 1.14 * width - lettering.faces[1]["0"].advance
        lettering.draw(ctx, text, 0, -descent, 216, 1, 0.5, tracking=tracking)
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
    level = math.floor(percent + 0.5) if percent is not None else 100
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


def gear_column(ctx, gear, ink, track, lettering):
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
        paint_text(ctx, letter, GEAR_X, y + 14, 40, ink, lettering, weight=int(chosen), align=0.5)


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
    set_color(ctx, ink)
    ctx.move_to(x - 24, neutral - 21)
    for dx, dy in [(-40, 3), (-30, 3), (-34, 19), (-18, -6), (-28, -6)]:
        ctx.line_to(x + dx, neutral + dy)
    ctx.close_path()
    ctx.fill()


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


def distance_reading(fields, key):
    distance = number(fields, key)
    unit = fields.get("distance_unit", "km")
    divisor = {"mi": 1609.344, "km": 1000, "m": 1}.get(unit)
    if distance is not None and distance >= 0 and divisor:
        return distance / divisor, unit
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
    def __init__(self, ctx, value, size, lettering):
        self.text = whole(value)
        self.size = size
        self.lettering = lettering
        digit_height, digit_bottom = lettering.digit_ink if lettering else (0.72, 0)
        sign_height, sign_bottom = lettering.percent_ink if lettering else (0.72, 0)
        self.sign_size = size * 0.72 * digit_height / sign_height
        self.sign_y = size * digit_bottom - self.sign_size * sign_bottom
        self.sign_x = text_width(ctx, self.text, size, lettering) + size * (2 / 39)
        self.width = self.sign_x + text_width(ctx, "%", self.sign_size, lettering)
        self.baseline_from_center = size * (digit_height / 2 - digit_bottom)

    def paint(self, ctx, x, y, ink):
        paint_text(ctx, self.text, x, y, self.size, ink, self.lettering)
        paint_text(ctx, "%", x + self.sign_x, y + self.sign_y, self.sign_size, ink, self.lettering)


def display_mode(fields):
    gear = fields.get("gear_selected")
    plugged = fields.get("charge_port_connected")
    speed = number(fields, "speed_display_aaos")
    if gear in ("D", "R", "N") or speed not in (None, 0):
        return "driving"
    if plugged is not False:
        state = fields.get("charge_state")
        if state in ("charging", "full", "fault"):
            return state
        if (state is None and plugged is True and gear == "P"
                and (number(fields, "battery_power_mw") or 0) >= 100_000):
            return "charging"
        if plugged is True:
            return "waiting" if state == "idle" else "plugged"
    if fields.get("start_cue") == "welcome" and gear == "P" and speed == 0:
        return "welcome"
    return "driving"


def charging_details(fields):
    remaining = number(fields, "charge_seconds_remaining")
    if remaining is not None and remaining > 0:
        hours, minutes = divmod(math.ceil(remaining / 60), 60)
        duration = ["Done in"]
        if hours:
            duration.extend((str(hours), "h"))
        if minutes:
            duration.extend((str(minutes), "min"))
        yield duration
    power = number(fields, "battery_power_mw")
    if power is not None and power >= 100_000:
        kw = power / 1_000_000
        yield (f"{kw:.1f}".removesuffix(".0") if kw < 10 else whole(kw), "kW")


def paint_parked(ctx, fields, lettering, face_height, dark, mode):
    ink = NIGHT[1] if dark else "#2e2e2e"
    percent = battery_percent(fields)
    bar_top = HEIGHT / 2 - 0.29 * face_height
    bar_height = 0.61 * face_height
    bar_bottom = bar_top + bar_height
    if percent:
        if mode in ("charging", "full"):
            fill = "#2b7e49" if dark else "#3aaa62"
        elif mode == "fault":
            fill = "#d83223" if dark else "#ff8c80"
        else:
            fill = "#444b55" if dark else "#d1d4d5"
        alpha = 0.92 + 0.08 * math.cos(time.monotonic() * math.tau / 4) if mode == "charging" else 1
        set_color(ctx, fill, alpha)
        ctx.rectangle(0, bar_top, CHARGE_TRACK_WIDTH * percent / 100, bar_height)
        ctx.fill()

    if mode == "welcome":
        paint_text(ctx, WELCOME_LABELS[0], 320, 211, 88, ink, lettering, weight=1)
        paint_text(ctx, WELCOME_LABELS[1], 320, 268, 32, ink)
        odometer = distance_reading(fields, "odometer_m")
        if odometer:
            value, unit = odometer
            x = PARKED_ENERGY_X
            for token in f"{int(value):,}".split(",") + [unit]:
                x += paint_text(ctx, token, x, 361, 28, ink, lettering) + 6
        paint_energy(ctx, fields, lettering, dark, mode)
        return

    # New captions use the Pi's installed sans face when absent from the car's atlas.
    title = CHARGE_TITLES[mode]
    title_face = None if mode in ("waiting", "full") else lettering
    paint_text(ctx, title, 320, 211, 88, ink, title_face)
    if mode == "fault":
        paint_text(ctx, "Charging interrupted", 320, 268, 32, ink)
    elif mode == "charging":
        x = 320
        for group in charging_details(fields):
            for token in group:
                x += paint_text(ctx, token, x, 268, 36, ink, lettering) + 7
            x += 22

    target = number(fields, "charge_target_pct")
    if target is not None and 0 <= target <= 100:
        marker = CHARGE_TRACK_WIDTH * target / 100
        tick_height = 0.09 * face_height
        set_color(ctx, ink)
        ctx.rectangle(max(0, marker - 3), bar_bottom - tick_height, 6, tick_height)
        ctx.fill()
        limit = PercentLabel(ctx, target, 36, lettering)
        label_x = marker - 12 - limit.width
        if label_x < 0:
            label_x = marker + 12
        limit.paint(ctx, label_x, bar_bottom - tick_height / 2 + limit.baseline_from_center, ink)


def paint_energy(ctx, fields, lettering, dark, mode):
    left = DRIVING_ENERGY_X if mode == "driving" else PARKED_ENERGY_X
    ink = NIGHT[1] if dark else DAY[1]
    distance = distance_reading(fields, "range_m_aaos")
    if distance:
        value, unit = distance
        digits = whole(value)
        # Metres can take six digits in the same space as three miles or km digits.
        width = text_width(ctx, digits, 88, lettering, weight=1)
        size = 88 * min(1, 200 / width)
        advance = paint_text(ctx, digits, left, 200, size, ink, lettering, weight=1)
        paint_text(ctx, unit, left + advance + 5, 200, 33, ink, lettering)

    percent = battery_percent(fields)
    low = fields.get("battery_low")
    cold = cold_pack(fields)
    if percent is not None or low is True or cold or mode in CHARGE_TITLES:
        battery(ctx, left + 4, 230, percent, battery_ink(percent, low, dark))
        x = left + 69
        if percent is None:
            x += paint_text(ctx, "–", x, 257, 44, ink, lettering)
        else:
            label = PercentLabel(ctx, percent, 44, lettering)
            label.paint(ctx, x, 257, ink)
            x += label.width
        if cold:
            snowflake(ctx, x + 26, 241, 16, ink)


def paint_driving(ctx, fields, lettering, face_height, dark):
    _, ink, _, track, _, regen = NIGHT if dark else DAY
    speed = number(fields, "speed_display_aaos")
    unit = fields.get("speed_unit", "km/h")
    factor = {"mph": 3600 / 1609.344, "km/h": 3.6, "m/s": 1}.get(unit)
    if speed is not None and factor is not None:
        paint_speed(ctx, whole(abs(speed) * factor), face_height, ink, lettering)
        paint_text(ctx, unit, 954, 351, 37, ink, lettering, align=0.5)
    else:
        paint_text(ctx, "–", 954, 291, 210, ink, lettering, align=0.5)

    if fields.get("start_cue") == "ready" and fields.get("gear_selected") in ("D", "R"):
        paint_text(ctx, "READY", DRIVING_ENERGY_X, 302, 26, "#70bd85" if dark else "#208a44", lettering)
    power = number(fields, "battery_power_mw")
    if power is not None:
        power_meter(ctx, power, ink, track, regen)


class FaceTransition:
    def __init__(self):
        self.mode = self.previous = None
        self.started = 0
        self.departure = 0

    def progress(self, mode):
        now = time.monotonic()
        elapsed = min(1, (now - self.started) / 0.32)
        progress = elapsed * elapsed * (3 - 2 * elapsed)
        if mode != self.mode:
            self.departure = progress
            self.previous, self.mode = self.mode, mode
            self.started = now
            progress = 0
        if mode is None or (mode == "driving" and self.previous is None):
            return 1
        return progress


def fade(ctx, opacity, painter, *args):
    if opacity >= 1:
        painter(ctx, *args)
    elif opacity > 0:
        ctx.save()
        ctx.translate(0, FADE_OFFSET * (1 - opacity))
        ctx.push_group()
        painter(ctx, *args)
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(opacity)
        ctx.restore()


def draw(ctx, width, height, fields, lettering=None, *, dark=False, message="", transition=None):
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
        paint_text(ctx, message.device_name, WIDTH / 2, HEIGHT / 2 + 64, 72, ink, weight=1, align=0.5)
        ctx.restore()
        return False
    if message == WAITING_FOR_CAR:
        x, y, radius = WIDTH / 2, HEIGHT / 2 - 32, 28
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
        paint_text(ctx, WAITING_FOR_CAR, x, HEIGHT / 2 + 64, 44, ink, align=0.5)
        ctx.restore()
        return True
    face_height = min(height / scale, WIDTH / 4)
    if mode != "driving":
        fade(ctx, progress, paint_parked, fields, lettering, face_height, dark, mode)
        if mode in CHARGE_TITLES:
            paint_energy(ctx, fields, lettering, dark, mode)
    else:
        paint_driving(ctx, fields, lettering, face_height, dark)
        paint_energy(ctx, fields, lettering, dark, mode)
        if progress < 1 and transition.previous == "welcome":
            ctx.push_group()
            set_color(ctx, bg)
            ctx.paint()
            ctx.translate(0, FADE_OFFSET * transition.departure * progress)
            fade(ctx, transition.departure, paint_parked, fields, lettering, face_height, dark, "welcome")
            ctx.pop_group_to_source()
            ctx.paint_with_alpha(1 - progress)
    gear_column(ctx, fields.get("gear_selected"), ink, track, lettering)
    if fields.get("parking_brake") is True:
        paint_text(ctx, "PARK", GEAR_X + 12, 53, 39, brake, align=1)
    if fields.get("charge_port_connected") is True:
        charge_plug(ctx, ink)
    turn_arrows(ctx, fields.get("turn_signal_lights"), green)
    if message:
        paint_text(ctx, message, 960, 404, 30, secondary, align=0.5)
    ctx.restore()
    return progress < 1
