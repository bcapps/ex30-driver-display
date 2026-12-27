"""Read complete snapshots from the currently connected car."""
import json
import time

MAX_LINE = 4096


class Stream:
    def __init__(self):
        self.dark = False
        self.reset()

    def reset(self):
        self.buffer = bytearray()
        self.fields = {}
        self.live = False
        self.started = time.monotonic()
        self.deadline = self.started + 3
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
            self.fields = fields
            if type(fields.get("night_mode")) is bool:
                self.dark = fields["night_mode"]
            self.live = True
            self.deadline = now + 3
        if len(self.buffer) > MAX_LINE:
            raise ValueError("Unterminated frame")
