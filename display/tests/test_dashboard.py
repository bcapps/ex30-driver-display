import unittest
from unittest.mock import Mock, patch

import cairo

try:
    import dashboard
except ModuleNotFoundError as error:
    if error.name not in ("dbus", "gi"):
        raise
    dashboard = None


@unittest.skipIf(dashboard is None, "The Pi frontend uses Linux D-Bus and GLib")
class FrameTests(unittest.TestCase):
    def test_panel_rotation_sets_logical_size_and_maps_the_corners(self):
        cases = (
            ("0", (400, 1280), (0, 0), (400, 1280)),
            ("90", (1280, 400), (400, 0), (0, 1280)),
            ("180", (400, 1280), (400, 1280), (0, 0)),
            ("270", (1280, 400), (0, 1280), (400, 0)),
        )
        for angle, size, origin, far_corner in cases:
            with self.subTest(angle=angle), patch.dict("os.environ", EX30_ROTATION=angle), \
                    patch.object(dashboard.GLib, "idle_add"), patch.object(dashboard, "draw") as draw:
                def check(ctx, width, height, *_args, **_options):
                    self.assertEqual((width, height), size)
                    for point, expected in [((0, 0), origin), (size, far_corner)]:
                        self.assertEqual(tuple(round(v) for v in ctx.user_to_device(*point)), expected)
                    return False
                draw.side_effect = check
                paint = dashboard.frame_painter(Mock(), Mock())
                ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 400, 1280))
                paint(ctx, 400, 1280)
                self.assertEqual(tuple(ctx.get_matrix()), (1, 0, 0, 1, 0, 0))

    def test_bluetooth_starts_once_after_a_successful_first_presentation(self):
        with patch.object(dashboard.GLib, "idle_add") as idle, patch.object(dashboard, "draw", return_value=False):
            paint = dashboard.frame_painter(Mock(), Mock())
            ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 32, 16))
            with self.assertRaises(OSError):
                paint(ctx, 32, 16, Mock(side_effect=OSError("display disconnected")))
            idle.assert_not_called()
            paint(ctx, 32, 16, Mock())
            paint(ctx, 32, 16, Mock())
            idle.assert_called_once()

    def test_radio_power_transition_is_retried_before_exporting_the_profile(self):
        import bluez

        manager, properties = Mock(), Mock()
        state = {"Powered": False, "PowerState": "off-enabling"}
        manager.GetManagedObjects.return_value = {"/org/bluez/hci0": {bluez.ADAPTER: state}}
        with patch.object(bluez.dbus, "Interface", side_effect=lambda obj, iface: properties if iface == bluez.PROPS else manager), \
                patch.object(bluez.dbus.service.Object, "__init__") as export:
            def connect():
                bluez.Receiver(Mock(), Mock(), Mock(), Mock())

            with self.assertRaises(bluez.AdapterNotReady):
                connect()
            properties.Set.assert_not_called()
            state["PowerState"] = "off"
            properties.Set.side_effect = bluez.dbus.DBusException("Failed", name="org.bluez.Error.Failed")
            with self.assertRaisesRegex(bluez.AdapterNotReady, "Waiting for Bluetooth power"):
                connect()
            properties.Set.side_effect = bluez.dbus.DBusException("Denied", name="org.bluez.Error.NotAuthorized")
            with self.assertRaises(bluez.dbus.DBusException):
                connect()
            export.assert_not_called()
