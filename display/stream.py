"""Read complete snapshots from the currently connected car."""
import json
import time

MAX_LINE = 4096
HOLD_SECONDS = 5
OPD_LEVELS = ("off", "low", "high")


def parking_state(fields):
    """Unknown gear and speed give no new evidence about parking."""
    gear = fields.get("gear_selected")
    if gear in ("D", "R", "N") or fields.get("speed_display_aaos") not in (None, 0):
        return False
    plugged = fields.get("charge_port_connected")
    if gear == "P" or plugged is True:
        return True
    if plugged is not False and fields.get("charge_state") in ("charging", "full", "fault"):
        return True
    return None


class Stream:
    def __init__(self):
        self.dark = True
        self.parked = None
        self.fields = {}
        self.reset()
        self.last_frame = self.started

    def reset(self):
        self.buffer = bytearray()
        # Keep the instruments steady during a brief reconnect, without freezing a lamp pulse.
        if self.parked:
            self.fields = {}
        self.fields.pop("turn_signal_lights", None)
        self.fields.pop("start_cue", None)
        self.live = False
        self.opd_changed_at = None
        self.started = time.monotonic()
        self.deadline = self.started + HOLD_SECONDS
        self.awaiting_speed = True

    def feed(self, data):
        self.buffer.extend(data)
        while (end := self.buffer.find(b"\n")) >= 0:
            if end > MAX_LINE:
                raise ValueError("Oversized frame")
            fields = json.loads(self.buffer[:end])
            del self.buffer[:end + 1]
            if (not isinstance(fields, dict) or fields.get("speed_unit") not in ("km/h", "mph", "m/s")
                    or fields.get("distance_unit") not in ("km", "mi", "m")
                    or any(type(v) not in (str, int, float, bool) for v in fields.values())):
                raise ValueError("Invalid vehicle fields")
            speed = fields.get("speed_display_aaos")
            if speed is not None and (type(speed) not in (int, float) or not -100 <= speed <= 100):
                raise ValueError("Invalid display speed")
            now = time.monotonic()
            if not self.live:
                print(f"First snapshot received after {(now - self.started) * 1000:.0f} ms", flush=True)
            if self.awaiting_speed and speed is not None:
                print(f"First speed received after {(now - self.started) * 1000:.0f} ms", flush=True)
                self.awaiting_speed = False
            # A first reading or a restored signal establishes the setting silently.
            previous = self.fields.get("one_pedal_drive")
            level = fields.get("one_pedal_drive")
            if not self.live or previous not in OPD_LEVELS or level not in OPD_LEVELS:
                self.opd_changed_at = None
            elif level != previous:
                self.opd_changed_at = now
            self.fields = fields
            # Track every snapshot, even when several arrive before the next paint.
            parked = parking_state(fields)
            if parked is not None:
                self.parked = parked
            self.last_frame = now
            if type(fields.get("night_mode")) is bool:
                self.dark = fields["night_mode"]
            self.live = True
            self.deadline = now + HOLD_SECONDS
        if len(self.buffer) > MAX_LINE:
            raise ValueError("Unterminated frame")
