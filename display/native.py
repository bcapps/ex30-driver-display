"""Present the dashboard directly on a single HDMI panel using Linux KMS."""
import time
from pathlib import Path

import cairo
from gi.repository import GLib

try:
    import pykms
except ImportError as error:
    raise SystemExit(f"Native display bindings unavailable: {error}")

import dashboard_loader


def connected_panel():
    deadline = time.monotonic() + 5
    while True:
        ports = [status.parent for status in sorted(Path("/sys/class/drm").glob("card*-*/status"))
                 if "-Writeback-" not in status.parent.name and status.read_text().strip() == "connected"]
        if len(ports) == 1 and "-HDMI-" in ports[0].name:
            return ports[0].name.split("-", 1)
        if ports or time.monotonic() >= deadline:
            raise RuntimeError("Native display requires one connected HDMI panel")
        time.sleep(0.05)


class Screen:
    def __init__(self):
        device, connector = connected_panel()
        self.card = pykms.Card("/dev/dri/" + device)
        if not self.card.has_atomic:
            raise RuntimeError("The display driver lacks atomic modesetting")
        resources = pykms.ResourceManager(self.card)
        self.connector = resources.reserve_connector(connector)
        if self.connector is None:
            raise RuntimeError(f"HDMI connector {connector} is unavailable")
        self.crtc = resources.reserve_crtc(self.connector)
        if self.crtc is None:
            raise RuntimeError(f"No display controller available for {connector}")
        self.plane = resources.reserve_primary_plane(self.crtc, pykms.PixelFormat.XRGB8888)
        if self.plane is None:
            raise RuntimeError("No full-color primary display plane")
        mode = self.connector.get_default_mode()
        self.mode = mode.to_blob(self.card)
        self.width, self.height = mode.hdisplay, mode.vdisplay
        self.buffers = [pykms.DumbFramebuffer(self.card, self.width, self.height, "XR24") for _ in range(2)]
        stride = self.buffers[0].stride(0)
        self.pixels = bytearray(stride * self.height)
        self.surface = cairo.ImageSurface.create_for_data(self.pixels, cairo.FORMAT_RGB24,
                                                          self.width, self.height, stride)
        self.maps = [buffer.map(0).cast("B") for buffer in self.buffers]
        self.next = 0
        self.active = False

    def present(self, active):
        if not active:
            if not self.active:
                return
            request = pykms.AtomicReq(self.card)
            request.add(self.crtc, "ACTIVE", 0)
            result = request.commit_sync(allow_modeset=True)
            if not result:
                self.active = False
                return
            print(f"HDMI standby failed ({result}). Showing black.", flush=True)

        self.surface.flush()
        self.maps[self.next][:] = self.pixels
        fb = self.buffers[self.next]
        request = pykms.AtomicReq(self.card)
        if self.active:
            request.add(self.plane, "FB_ID", fb.id)
        else:
            request.add_connector(self.connector, self.crtc)
            request.add_crtc(self.crtc, self.mode)
            request.add_plane(self.plane, fb, self.crtc)
        result = request.commit_sync(allow_modeset=not self.active)
        if result:
            raise RuntimeError(f"KMS display commit failed ({result})")
        if not self.active:
            print(f"Native HDMI active at {self.width}x{self.height}", flush=True)
        self.active = True
        self.next ^= 1


def main():
    screen = Screen()
    dashboard_loader.activate()
    from dashboard import frame_painter

    loop = GLib.MainLoop()
    pending = False
    failure = None

    def frame():
        nonlocal pending, failure
        pending = False
        try:
            paint(cairo.Context(screen.surface), screen.width, screen.height, screen.present)
        except Exception as error:
            failure = error
            loop.quit()
        return False

    def redraw():
        nonlocal pending
        if not pending:
            pending = True
            GLib.idle_add(frame)

    paint = frame_painter(redraw, loop.quit)
    redraw()
    loop.run()
    if failure:
        raise failure
    dashboard_loader.stopped()


if __name__ == "__main__":
    main()
