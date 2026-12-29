"""Load verified dashboard modules only in the unprivileged display process."""
import json
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType

import bundle
import slots
from bundle import APP, HEADER, LIMIT, MODULES, SIGNATURE, verify

active = saved = 0
available = start_failed = has_presented = False
outcome = None


def pending(build):
    return Path(os.environ["RUNTIME_DIRECTORY"]) / f"pending-{build}"


def attempt(build):
    return Path(os.environ["RUNTIME_DIRECTORY"]) / f"dashboard-{build}"


def stopped():
    # A normal exit (e.g. BlueZ restarting) isn't a failed dashboard.
    if active:
        attempt(active).unlink(missing_ok=True)


@contextmanager
def session(redraw, quit_loop):
    """Propagate callback failures out of either display loop before clearing the launch marker."""
    activate()
    from dashboard import frame_painter
    from stream import Stream
    from updates import presented

    failure = None

    def stop(error=None):
        nonlocal failure
        if error is not None:
            failure = error
        quit_loop()

    # Require the same live-frame callback from installed slots as from incoming builds.
    paint = frame_painter(redraw, stop, stream=Stream(), on_live=presented)

    def draw(*args):
        try:
            paint(*args)
        except Exception as error:
            stop(error)
        return False

    yield draw
    if failure is not None:
        raise failure
    stopped()


def load(data):
    if os.geteuid() == 0:
        raise PermissionError("Dashboard code must run as the display user")
    verify(data)
    sources = json.loads(data[HEADER.size:-SIGNATURE])
    if not isinstance(sources, dict) or set(sources) != set(MODULES):
        raise ValueError("Unexpected dashboard files")
    for name in MODULES:
        module = ModuleType(name)
        # Keep the bundled font lookup relative to the installed application.
        module.__file__ = str(APP / f"{name}.py")
        sys.modules[name] = module
        exec(compile(sources[name], module.__file__, "exec"), vars(module))


def activate():
    global active, saved, available, start_failed, has_presented, outcome
    active = saved = 0
    available = start_failed = has_presented = False
    outcome = None
    if not bundle.KEY.is_file() or not slots.DEVICE.is_symlink():
        return
    try:
        # The early HDMI launcher can start before the data mount.
        deadline = time.monotonic() + 3
        while not slots.mounted():
            if time.monotonic() >= deadline:
                return
            time.sleep(0.05)
        choices = slots.read()
        if not choices:
            return
        saved = choices[0].build
        available = len(choices) == 2
        for slot in choices:
            if not slot.build or pending(slot.build).exists():
                continue
            marker = attempt(slot.build)
            if slot.status == "failed" or marker.exists():
                if slot.build == saved:
                    start_failed = True
                    if slot.status != "failed":
                        outcome = slot.result("failed")
                continue
            marker.touch()
            try:
                load(slot.data)
            except Exception as error:
                print("Dashboard failed to load:", error, flush=True)
                # Retry the other slot in a clean interpreter after a partial import.
                os.execv(sys.executable, [sys.executable, "-B", *sys.argv])
            active = slot.build
            if slot.status == "new" and active == saved:
                outcome = slot.result("good")
            return
    except Exception as error:
        print("Dashboard unavailable:", error, flush=True)


def smoke_test(data):
    load(data)
    import cairo
    import dashboard
    from stream import Stream

    confirmed = False

    def on_live():
        nonlocal confirmed
        confirmed = True

    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 400)
    context = cairo.Context(surface)
    stream = Stream()
    # Exercise the real painter without running the GLib loop or starting Bluetooth.
    paint = dashboard.frame_painter(lambda: None, lambda: None, stream=stream, on_live=on_live)
    paint(context, 1280, 400)
    if confirmed:
        raise ValueError("Dashboard confirmed before a live frame")
    for gear, speed in (("P", 0), ("D", 22), ("R", -1)):
        fields = dict(speed_unit="mph", distance_unit="mi", gear_selected=gear,
                      speed_display_aaos=speed, night_mode=gear == "D")
        observed = []
        stream.feed(json.dumps(fields).encode() + b"\n", observed.append)
        if stream.fields != fields or observed != [fields]:
            raise ValueError("Invalid snapshot")
        paint(context, 1280, 400)
        if not confirmed:
            raise ValueError("Dashboard did not confirm a live frame")


if __name__ == "__main__":
    smoke_test(sys.stdin.buffer.read(LIMIT + 1))
