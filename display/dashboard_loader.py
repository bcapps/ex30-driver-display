"""Load verified dashboard modules only in the unprivileged display process."""
import json
import os
import sys
import time
from pathlib import Path
from types import ModuleType

import bundle
from bundle import APP, HEADER, LIMIT, MODULES, SIGNATURE, verify

active = saved = 0
available = start_failed = False


def pending(build):
    return Path(os.environ["RUNTIME_DIRECTORY"]) / f"pending-{build}"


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
    global active, saved, available, start_failed
    active = saved = 0
    available = start_failed = False
    if not bundle.KEY.is_file():
        return
    try:
        from protect_storage import boot_partition

        # The packed HDMI launcher can start before systemd mounts the FAT volume.
        deadline = time.monotonic() + 3
        while True:
            path = boot_partition() / bundle.UPDATE
            if path.parent.is_dir():
                break
            if time.monotonic() >= deadline:
                return
            time.sleep(0.05)
        saved, data = bundle.read_dashboard(path)
        available = True
        if not saved or pending(saved).exists():
            return
        # Limit a crashing dashboard to one launch per boot.
        marker = Path(os.environ["RUNTIME_DIRECTORY"]) / f"dashboard-{saved}"
        if marker.exists():
            start_failed = True
            return
        marker.touch()
        try:
            load(data)
            active = saved
        except Exception as error:
            print("Dashboard failed to load:", error, flush=True)
            # A failed import can leave partial modules in sys.modules.
            os.execv(sys.executable, [sys.executable, "-B", *sys.argv])
    except Exception as error:
        print("Dashboard unavailable:", error, flush=True)


def smoke_test(data):
    load(data)
    import cairo
    import cluster
    import dashboard
    from stream import Stream

    if not callable(dashboard.frame_painter):
        raise ValueError("No frame painter")
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 400)
    context = cairo.Context(surface)
    stream = Stream()
    transition = cluster.FaceTransition()
    for gear, speed in (("P", 0), ("D", 22), ("R", -1)):
        fields = dict(speed_unit="mph", distance_unit="mi", gear_selected=gear, speed_display_aaos=speed)
        observed = []
        stream.feed(json.dumps(fields).encode() + b"\n", observed.append)
        if stream.fields != fields or observed != [fields]:
            raise ValueError("Invalid snapshot")
        cluster.draw(context, 1280, 400, stream.fields, dark=gear == "D", transition=transition)


if __name__ == "__main__":
    smoke_test(sys.stdin.buffer.read(LIMIT + 1))
