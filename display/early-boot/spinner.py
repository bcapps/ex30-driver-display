"""Rasterize the installed waiting screen for the Pi's native RGB565 framebuffer."""
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import cairo

sys.path.insert(0, "/opt/ex30-display")
import cluster


def render(phase):
    screen = cairo.ImageSurface(cairo.FORMAT_RGB16_565, 400, 1280)
    ctx = cairo.Context(screen)
    ctx.translate(400, 0)
    ctx.rotate(math.pi / 2)
    cluster.time = SimpleNamespace(monotonic=lambda: phase * 1.4)
    assert cluster.draw(ctx, 1280, 400, {}, dark=False, message=cluster.WAITING_FOR_CAR)
    screen.flush()
    return bytes(screen.get_data())


out = Path(sys.argv[1])
frames = [render(i / 16) for i in range(16)]
first = frames[0]
assert len(first) == 800 * 1280
rows = [y for y in range(1280) if any(frame[y*800:(y+1)*800] != first[y*800:(y+1)*800]
                                       for frame in frames[1:])]
start, end = min(rows), max(rows) + 1
assert 1 < end - start < 96
(out / "first").write_bytes(first)
(out / "row").write_text(f"{start}\n")
for i, frame in enumerate(frames):
    strip = frame[start*800:end*800]
    assert first[:start*800] + strip + first[end*800:] == frame
    (out / f"f{i:02}").write_bytes(strip)
