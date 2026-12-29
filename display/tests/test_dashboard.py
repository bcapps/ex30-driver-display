import unittest
from unittest.mock import MagicMock, Mock, patch

import cairo

import dashboard_loader

try:
    import cluster
    import dashboard
except ModuleNotFoundError as error:
    if error.name not in ("dbus", "gi"):
        raise
    dashboard = None


@unittest.skipIf(dashboard is None, "The Pi frontend uses Linux D-Bus and GLib")
class FrameTests(unittest.TestCase):
    @patch("dashboard.GLib")
    def test_only_a_successfully_presented_live_frame_can_confirm_a_trial(self, glib):
        stream = dashboard.Stream()
        presented = Mock()
        with patch.object(dashboard, "draw", return_value=False):
            paint = dashboard.frame_painter(Mock(), Mock(), stream=stream, on_live=presented)
            ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 96, 24))
            paint(ctx, 96, 24, Mock())
            stream.feed(b'{"speed_unit":"mph","distance_unit":"mi","gear_selected":"P"}\n')
            with self.assertRaises(OSError):
                paint(ctx, 96, 24, Mock(side_effect=OSError("display disconnected")))
            presented.assert_not_called()
            paint(ctx, 96, 24, Mock())
            presented.assert_called_once()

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

    @patch("dashboard.GLib")
    @patch("dashboard.dbus.SystemBus", Mock())
    @patch("dashboard.Receiver")
    def test_bluetooth_startup_failure_preserves_the_launch_marker(self, receiver, glib):
        quit_loop = Mock()
        ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 96, 24))
        receiver.side_effect = [dashboard.AdapterNotReady(), TypeError("receiver startup")]
        with patch.object(dashboard_loader, "activate"), patch.object(dashboard_loader, "active", 8), \
                patch.object(dashboard_loader, "attempt") as attempt:
            with self.assertRaisesRegex(TypeError, "receiver startup"):
                with dashboard_loader.session(Mock(), quit_loop) as draw:
                    draw(ctx, 96, 24)
                    glib.idle_add.call_args.args[0]()
                    quit_loop.assert_not_called()
                    glib.timeout_add.call_args.args[1]()
            quit_loop.assert_called_once()
            attempt.return_value.unlink.assert_not_called()

            receiver.side_effect = None
            with dashboard_loader.session(Mock(), quit_loop) as draw:
                draw(ctx, 96, 24)
                glib.idle_add.call_args.args[0]()
                receiver.call_args.args[3]()  # BlueZ daemon restart
            attempt.assert_called_once_with(8)
            attempt.return_value.unlink.assert_called_once_with(missing_ok=True)

    @patch("dashboard.GLib")
    def test_parked_disconnect_sleeps_until_a_snapshot_or_repair_prompt(self, glib):
        stream = dashboard.Stream()
        present = Mock()
        ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 96, 24))
        with patch.object(dashboard, "Receiver") as receiver, patch.object(dashboard.dbus, "SystemBus"):
            paint = dashboard.frame_painter(Mock(), Mock(), stream=stream)
            paint(ctx, 96, 24, present)
            glib.idle_add.call_args.args[0]()
            receiver.return_value.waiting = dashboard.WAITING_FOR_CAR
            for field in (b'"gear_selected":"P"', b'"charge_state":"charging"'):
                stream.feed(b'{"speed_unit":"mph","distance_unit":"mi",' + field + b'}\n')
                paint(ctx, 96, 24, present)
                present.assert_called_with(True)
                stream.reset()
                glib.timeout_add.reset_mock()
                paint(ctx, 96, 24, present)
                present.assert_called_with(False)
                glib.timeout_add.assert_not_called()
                pixels = memoryview(ctx.get_target().get_data()).cast("I")
                self.assertFalse(any(pixel & 0xffffff for pixel in pixels))

            receiver.return_value.waiting = "Re-pair code  123456"
            paint(ctx, 96, 24, present)
            present.assert_called_with(True)

    @patch("dashboard.time.monotonic", return_value=0)
    @patch("dashboard.GLib")
    def test_startup_delays_text_but_immediately_follows_the_car_theme(self, glib, clock):
        stream = dashboard.Stream()
        ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 400))
        paint = dashboard.frame_painter(Mock(), Mock(), stream=stream)
        with patch("cluster.paint_text") as text:
            for clock.return_value in (0, dashboard.QUIET_SECONDS - 0.1):
                paint(ctx, 1280, 400)
                text.assert_not_called()
                self.assertEqual(memoryview(ctx.get_target().get_data()).cast("I")[0] & 0xffffff, 0x10141b)
            clock.return_value = dashboard.QUIET_SECONDS
            paint(ctx, 1280, 400)
            self.assertEqual(text.call_args.args[1], "Waiting for car")

        stream.feed(b'{"speed_unit":"mph","distance_unit":"mi","night_mode":false,"speed_display_aaos":0}\n')
        paint(ctx, 1280, 400)
        self.assertEqual(memoryview(ctx.get_target().get_data()).cast("I")[0] & 0xffffff, 0xf0f0f0)

    @patch("dashboard.time.monotonic", return_value=0)
    @patch("dashboard.GLib")
    def test_partial_snapshots_do_not_turn_a_driving_disconnect_into_park(self, glib, clock):
        stream = dashboard.Stream()
        present = Mock()
        ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 400))
        paint = dashboard.frame_painter(Mock(), Mock(), stream=stream)
        for driving in (b'"gear_selected":"D"', b'"gear_selected":"R"', b'"gear_selected":"N"',
                        b'"gear_selected":"P","speed_display_aaos":2'):
            # The final partial snapshot may arrive in the same socket read.
            stream.feed(b'{"speed_unit":"mph","distance_unit":"mi",' + driving + b'}\n'
                        b'{"speed_unit":"mph","distance_unit":"mi","battery_power_mw":500000}\n')
            paint(ctx, 1280, 400, present)
            stream.reset()
            glib.timeout_add.reset_mock()
            with patch("cluster.paint_text") as text:
                paint(ctx, 1280, 400, present)
            present.assert_called_with(True)
            self.assertEqual([call.args[1] for call in text.call_args_list], ["–"])
            clock.return_value += dashboard.WAIT_SECONDS
            paint(ctx, 1280, 400, present)
            present.assert_called_with(False)
            stream.feed(b'{"speed_unit":"mph","distance_unit":"mi","gear_selected":"P"}\n')
            stream.reset()
            paint(ctx, 1280, 400, present)
            present.assert_called_with(False)

    @patch("dashboard.time.monotonic", return_value=0)
    @patch("dashboard.GLib")
    def test_driving_reconnect_holds_the_face_without_a_status_message(self, glib, clock):
        stream = dashboard.Stream()
        ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 400))
        paint = dashboard.frame_painter(Mock(), Mock(), stream=stream)
        stream.feed(b'{"speed_unit":"mph","distance_unit":"mi","gear_selected":"D","speed_display_aaos":18,'
                    b'"range_m_aaos":195000,"soc_aaos":49,"usable_capacity_wh":100,"battery_power_mw":-1700000}\n')
        paint(ctx, 1280, 400)
        before = bytes(ctx.get_target().get_data())
        stream.reset()
        clock.return_value = 4
        paint(ctx, 1280, 400)
        self.assertEqual(bytes(ctx.get_target().get_data()), before)
        self.assertEqual(glib.timeout_add.call_args.args[0], 1000)

        stream.reset()  # A new socket alone cannot extend the hold.
        clock.return_value = 5
        with patch("cluster.paint_text", wraps=cluster.paint_text) as text:
            paint(ctx, 1280, 400)
        labels = [call.args[1] for call in text.call_args_list]
        self.assertEqual(labels, ["–", "121", "mi", "49", "%"])
        self.assertEqual(glib.timeout_add.call_args.args[0], 25000)
        stream.feed(b'{"speed_unit":"mph","distance_unit":"mi","gear_selected":"D","speed_display_aaos":2}\n')
        with patch("cluster.paint_speed") as speed:
            paint(ctx, 1280, 400)
        self.assertEqual(speed.call_args.args[1], "4")

    @patch("dashboard.time.monotonic", return_value=0)
    @patch("dashboard.GLib")
    def test_late_charging_snapshot_wakes_the_panel_after_the_spinner_times_out(self, glib, clock):
        stream = dashboard.Stream()
        present = Mock()
        ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 96, 24))
        paint = dashboard.frame_painter(Mock(), Mock(), stream=stream)
        for start in (0, 100):
            clock.return_value = start
            if start:
                stream.feed(b'{"speed_unit":"mph","distance_unit":"mi","gear_selected":"D","speed_display_aaos":12}\n')
                paint(ctx, 96, 24, present)
                stream.reset()
            glib.timeout_add.reset_mock()
            paint(ctx, 96, 24, present)
            present.assert_called_with(True)
            glib.timeout_add.assert_called_once()
            clock.return_value += dashboard.WAIT_SECONDS
            paint(ctx, 96, 24, present)
            present.assert_called_with(False)

            # A new connection can arrive after standby, before any speed reading.
            clock.return_value += 8
            stream.reset()
            stream.feed(b'{"speed_unit":"mph","distance_unit":"mi","charge_port_connected":true,'
                        b'"charge_state":"charging","soc_aaos":61500,"usable_capacity_wh":150000}\n')
            paint(ctx, 96, 24, present)
            present.assert_called_with(True)

    @patch("dashboard.GLib")
    def test_hdmi_failure_leaves_the_same_dashboard_eligible_for_wayland(self, glib):
        with patch.dict("sys.modules", pykms=Mock()):
            import native
        with patch.object(native, "Screen") as screen, patch.object(native, "GLib", glib), \
                patch.object(dashboard_loader, "activate"), patch.object(dashboard_loader, "active", 8), \
                patch.object(dashboard_loader, "attempt") as attempt:
            screen.return_value.surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 96, 24)
            screen.return_value.width, screen.return_value.height = 96, 24
            screen.return_value.present.side_effect = RuntimeError("KMS display commit failed")
            glib.MainLoop.return_value.run.side_effect = lambda: glib.idle_add.call_args.args[0]()
            with self.assertRaisesRegex(RuntimeError, "KMS display commit failed"):
                native.main()
            attempt.assert_called_once_with(8)
            attempt.return_value.unlink.assert_called_once_with(missing_ok=True)

    def test_hdmi_standby_and_wake_use_modesets(self):
        kms = MagicMock()
        mode = kms.ResourceManager.return_value.reserve_connector.return_value.get_default_mode.return_value
        mode.hdisplay, mode.vdisplay = 96, 24
        kms.DumbFramebuffer.return_value.stride.return_value = 96 * 4
        request = kms.AtomicReq.return_value
        request.commit_sync.return_value = 0
        with patch.dict("sys.modules", pykms=kms):
            import native
            with patch.object(native, "connected_panel", return_value=("card0", "HDMI-A-1")):
                screen = native.Screen()
            screen.present(True)
            request.reset_mock()
            screen.present(False)
            screen.present(False)
            request.add.assert_called_once_with(screen.crtc, "ACTIVE", 0)
            request.commit_sync.assert_called_once_with(allow_modeset=True)
            screen.present(True)
            request.add_crtc.assert_called_once_with(screen.crtc, screen.mode)
            request.commit_sync.assert_called_with(allow_modeset=True)
            screen.present(True)
            request.commit_sync.assert_called_with(allow_modeset=False)

            # If the panel rejects standby, still present the black frame.
            request.reset_mock()
            request.commit_sync.side_effect = [-1, 0]
            screen.present(False)
            self.assertEqual(request.commit_sync.call_count, 2)
            request.commit_sync.assert_called_with(allow_modeset=False)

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
