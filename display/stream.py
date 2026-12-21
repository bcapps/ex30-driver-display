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
        self.deadline = time.monotonic() + 3

    def feed(self, data):
        self.buffer.extend(data)
        while (end := self.buffer.find(b"\n")) >= 0:
            if end > MAX_LINE:
                raise ValueError("Oversized frame")
            frame = json.loads(self.buffer[:end])
            del self.buffer[:end + 1]
            if not isinstance(frame, dict) or frame.get("type") != "state":
                raise ValueError("Expected a vehicle snapshot")
            fields = frame.get("fields")
            if not isinstance(fields, dict) or any(type(v) not in (str, int, float, bool) for v in fields.values()):
                raise ValueError("Invalid vehicle fields")
            self.fields = fields
            if type(fields.get("night_mode")) is bool:
                self.dark = fields["night_mode"]
            self.live = True
            self.deadline = time.monotonic() + 3
        if len(self.buffer) > MAX_LINE:
            raise ValueError("Unterminated frame")
