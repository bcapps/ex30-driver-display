import json
import unittest
from unittest.mock import patch

import cairo
import cluster
from stream import MAX_LINE, Stream


def canvas():
    return cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 240))


def labels(fields, transition=None):
    with patch("cluster.paint_text", wraps=cluster.paint_text) as text:
        cluster.draw(canvas(), 960, 240, fields, transition=transition)
    return [call.args[1] for call in text.call_args_list]


class InstrumentTests(unittest.TestCase):
    def test_trip_uses_distance_preference_and_net_energy(self):
        parked = dict(gear_selected="P", trip_m=36050, trip_seconds=2280, trip_wh=6580,
                      distance_unit="mi", speed_unit="km/h", parking_brake=True)
        self.assertEqual(labels(parked), ["This drive", "Distance", "22.4", "mi", "Time", "38", "min",
                                          "Efficiency", "3.4", "mi/kWh", *"RPD", "PARK"])
        metric = dict(parked, distance_unit="km", trip_m=200000, trip_seconds=9960, trip_wh=35600)
        self.assertEqual(labels(metric)[1:12],
                         ["Distance", "200.0", "km", "Time", "2", "h", "46", "min", "Efficiency", "17.8", "kWh/100 km"])
        for power in (None, 0, -10, True, float("nan")):
            short = dict(parked, trip_wh=power, trip_m=120, trip_seconds=29, distance_unit="m")
            self.assertEqual(labels(short)[:8], ["This drive", "Distance", "120", "m", "Time", "29", "s", "R"])

    def test_trip_only_in_park_and_yields_to_charging(self):
        parked = dict(gear_selected="P", speed_display_aaos=0, trip_m=1000, trip_seconds=60)
        self.assertEqual(cluster.display_mode(parked), "trip")
        self.assertEqual(cluster.display_mode(dict(parked, charge_port_connected=True)), "plugged")
        self.assertEqual(cluster.display_mode(dict(parked, charge_state="charging")), "charging")
        for changes in (dict(gear_selected="D"), dict(gear_selected=None), dict(speed_display_aaos=-0.1),
                        dict(trip_m=True), dict(trip_m=float("inf")), dict(trip_seconds=0)):
            self.assertEqual(cluster.display_mode(dict(parked, **changes)), "driving")

    @patch("cluster.time.monotonic")
    def test_trip_animates_both_ways_without_covering_live_speed(self, clock):
        stopped = dict(gear_selected="D", speed_display_aaos=0, range_m_aaos=200000)
        parked = dict(stopped, gear_selected="P", trip_m=20000, trip_seconds=1200)
        transition = cluster.FaceTransition()

        def frame(now, fields):
            clock.return_value = now
            result = labels(fields, transition)
            self.assertIn("200", result)
            self.assertFalse("This drive" in result and "km/h" in result)
            return result

        frame(1, stopped)
        self.assertNotIn("This drive", frame(2, parked))
        self.assertIn("This drive", frame(2.2, parked))
        self.assertIn("This drive", frame(30, parked))
        self.assertIn("This drive", frame(31.0, stopped))
        self.assertIn("This drive", frame(31.1, stopped))
        self.assertIn("km/h", frame(31.4, stopped))
        frame(32, parked)
        frame(33, parked)
        self.assertIn("18", frame(34, dict(stopped, speed_display_aaos=5)))
        self.assertIn("km/h", frame(34.1, stopped))
        self.assertIsNone(transition.trip)

    @patch("cluster.time.monotonic")
    def test_trip_to_charging_handoff_keeps_the_plug_live(self, clock):
        transition = cluster.FaceTransition()
        parked = dict(gear_selected="P", trip_m=1000, trip_seconds=60)
        plugged = dict(gear_selected="P", charge_port_connected=True, charge_state="charging", range_m_aaos=100000)
        clock.return_value = 1
        labels(parked, transition)
        with patch("cluster.charge_plug") as plug:
            for now in (2, 2.1, 2.16, 2.22, 2.4):
                clock.return_value = now
                text = labels(plugged, transition)
                plug.assert_called_once()
                plug.reset_mock()
                self.assertNotEqual("This drive" in text, "Charging" in text)
                self.assertEqual("100" in text, "This drive" in text)
            self.assertIn("Charging", text)

    def test_waiting_animates_only_the_spinner_until_live_data(self):
        for dark in (True, False):
            ctx = canvas()
            frames = []
            for now in (0, 0.7):
                with patch("cluster.time.monotonic", return_value=now), patch("cluster.paint_text", wraps=cluster.paint_text) as text:
                    self.assertTrue(cluster.draw(ctx, 960, 240, {}, dark=dark, message=cluster.WAITING_FOR_CAR))
                    self.assertEqual([call.args[1] for call in text.call_args_list], ["Waiting for car"])
                surface = ctx.get_target()
                surface.flush()
                frames.append(bytes(surface.get_data()))
            label_start = 140 * surface.get_stride()
            self.assertNotEqual(frames[0][:label_start], frames[1][:label_start])
            self.assertEqual(frames[0][label_start:], frames[1][label_start:])
            self.assertFalse(cluster.draw(ctx, 960, 240, {"speed_display_aaos": 0}, dark=dark))

    def test_pairing_shows_only_the_instruction_and_advertised_name(self):
        for dark in (True, False):
            with self.subTest(dark=dark), patch("cluster.paint_text", wraps=cluster.paint_text) as paint:
                cluster.draw(canvas(), 960, 240, {}, dark=dark, message=cluster.PairingPrompt("EX30 Display A1B2"))
                instruction, name = paint.call_args_list
                self.assertEqual(instruction.args[1], "In the car, select")
                self.assertEqual(name.args[1], "EX30 Display A1B2")
                self.assertGreater(name.args[4], instruction.args[4])
                self.assertEqual(name.kwargs["weight"], cluster.MEDIUM)

    def test_speed_ink_on_wide_and_tall_screens(self):
        pair = cairo.ImageSurface(cairo.FORMAT_A8, 400, 350)
        ctx = cairo.Context(pair)
        ctx.translate(-754, 0)
        cluster.paint_speed(ctx, "00", 480, cluster.DAY[1])
        pair.flush()
        scan = bytes(pair.get_data())[220 * pair.get_stride():220 * pair.get_stride() + 400]
        starts = [x for x in range(1, 400) if scan[x - 1] < 128 <= scan[x]]
        self.assertEqual(len(starts), 4)
        self.assertAlmostEqual(starts[2] - starts[0], 0.34 * 480 * 0.72 * 1.14, delta=1)
        for width, height in ((1920, 480), (1920, 448), (1280, 720)):
            with self.subTest(size=(width, height)):
                surface = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
                cluster.draw(cairo.Context(surface), width, height, {"speed_display_aaos": 0})
                surface.flush()
                pixels = memoryview(surface.get_data()).cast("I")
                face_height = min(height, width / 4)
                center = height / 2
                ink = [(x, y) for y in range(int(center - face_height / 4), int(center + face_height / 6))
                       for x in range(width * 2 // 5, width * 3 // 5) if pixels[y * width + x] & 255 < 154]
                xs, ys = zip(*ink)
                ink_height = max(ys) - min(ys) + 1
                self.assertAlmostEqual(ink_height, 0.34 * face_height, delta=2)
                self.assertAlmostEqual(max(xs) - min(xs) + 1, 0.72 * ink_height, delta=2)
                self.assertAlmostEqual(max(ys) + 1, center + 0.148 * face_height, delta=2)

    def test_left_readings_and_percent_ink(self):
        for dark in (False, True):
            with self.subTest(dark=dark):
                surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 1920, 448)
                fields = {"range_m_aaos": 0, "soc_aaos": 0, "usable_capacity_wh": 100}
                cluster.draw(cairo.Context(surface), 1920, 448, fields, dark=dark)
                surface.flush()
                pixels = memoryview(surface.get_data()).cast("I")
                bg = pixels[0] & 255

                def ink_rows(left, right, top=245, bottom=300):
                    return [y for y in range(top, bottom) if any(
                        abs((pixels[y * 1920 + x] & 255) - bg) > 30 for x in range(left, right))]

                distance = ink_rows(192, 242, 145, 240)
                digit = ink_rows(261, 287)
                sign = ink_rows(288, 322)
                self.assertAlmostEqual((distance[0] + digit[-1] + 1) / 2, surface.get_height() / 2, delta=1)
                self.assertAlmostEqual(len(distance), 63, delta=1)
                self.assertAlmostEqual(len(digit), 31, delta=1)
                self.assertAlmostEqual(len(sign) / len(digit), 0.72, delta=0.06)
                self.assertAlmostEqual(digit[-1], sign[-1], delta=1)
                self.assertFalse(ink_rows(1450, 1658, 145, 280))

    def test_independent_units_and_reverse_speed(self):
        self.assertEqual(labels({"speed_display_aaos": -26.8224, "speed_unit": "mph",
                                 "range_m_aaos": 160934.4, "distance_unit": "km"}),
                         ["60", "mph", "160", "km"])
        self.assertEqual(labels({"range_m_aaos": 160934.4, "distance_unit": "mi"}), ["–", "100", "mi"])

    def test_ready_right_of_speed_only_during_a_reported_departure(self):
        fields = {"speed_display_aaos": 0, "soc_aaos": 90, "usable_capacity_wh": 100, "range_m_aaos": 305000}
        for dark in (False, True):
            for gear in ("P", "N", "D", "R"):
                for cue in (None, "welcome", "ready"):
                    with self.subTest(dark=dark, gear=gear, cue=cue), patch("cluster.paint_text", wraps=cluster.paint_text) as text:
                        cluster.draw(canvas(), 960, 240, dict(fields, gear_selected=gear, start_cue=cue), dark=dark)
                        calls = {call.args[1]: call.args for call in text.call_args_list}
                        expected = cue == "ready" and gear in ("D", "R")
                        self.assertEqual("READY" in calls, expected)
                        if expected:
                            _, _, x, y, size, color = calls["READY"]
                            half_width = cluster.text_width("READY", size) / 2
                            self.assertGreater(x - half_width, cluster.WIDTH / 2)
                            self.assertLess(x + half_width, cluster.WELCOME_ENERGY_X)
                            self.assertEqual(y, calls["305"][3])
                            ready = next(call for call in text.call_args_list if call.args[1] == "READY")
                            self.assertEqual(ready.kwargs["align"], 0.5)
                            self.assertFalse(ready.kwargs.get("weight"))
                            self.assertGreater(int(color[3:5], 16), max(int(color[1:3], 16), int(color[5:], 16)))

    def test_usable_capacity_and_unknown_signals(self):
        self.assertEqual(labels({"soc_aaos": 45, "usable_capacity_wh": 50, "pack_capacity_wh": 100}), ["–", "90", "%"])
        self.assertEqual(labels({"soc_aaos": 45, "usable_capacity_wh": 0, "pack_capacity_wh": 100}), ["–", "45", "%"])
        self.assertEqual(labels({"soc_aaos": 110, "usable_capacity_wh": 100}), ["–", "100", "%"])
        self.assertEqual(labels({"soc_aaos": 45, "gear_selected": "UNKNOWN", "speed_display_aaos": float("nan")}), ["–"])
        self.assertEqual(labels({"speed_display_aaos": 0}), ["0", "km/h"])

    def test_selected_gear_and_independent_brake_on_all_faces(self):
        parked = {"gear_selected": "P", "speed_display_aaos": 0}
        faces = [parked, dict(parked, start_cue="welcome"), *({"gear_selected": g} for g in "RND")]
        for state in (None, "idle", "charging", "full", "fault"):
            faces.append(dict(parked, charge_state=state, charge_port_connected=True))
        for fields in faces:
            gear = fields["gear_selected"]
            for dark in (True, False):
                for brake in (True, False):
                    with self.subTest(fields=fields, dark=dark, brake=brake), patch(
                            "cluster.paint_text", wraps=cluster.paint_text) as text:
                        ctx = canvas()
                        cluster.draw(ctx, 960, 240, dict(fields, parking_brake=brake), dark=dark)
                        calls = {call.args[1]: call for call in text.call_args_list}
                        self.assertEqual("PARK" in calls, brake)
                        if brake:
                            self.assertEqual(calls["PARK"].args[5], (cluster.NIGHT if dark else cluster.DAY)[4])
                            self.assertLess(calls["PARK"].args[3], calls["R"].args[3])
                            self.assertFalse(calls["PARK"].kwargs.get("weight"))
                        column = [letter for letter in calls if letter in ("P", "R", "N", "D")]
                        self.assertEqual("".join(column), "RPD" if gear == "P" else "RND")
                        self.assertEqual([g for g in column if calls[g].kwargs["weight"] == cluster.MEDIUM], [gear])
                        surface = ctx.get_target()
                        surface.flush()
                        pixels = memoryview(surface.get_data()).cast("I")
                        # Sample the highlight just to the right of each letter.
                        for i, letter in enumerate(column):
                            self.assertEqual(pixels[(82 + 30 * i) * 960 + 945] != pixels[0], gear == letter)
                        plug = any(pixels[y * 960 + 934] != pixels[0] for y in range(200, 225))
                        self.assertEqual(plug, fields.get("charge_port_connected", False))
        self.assertEqual(labels({"parking_brake": True}), ["–", "PARK"])

    def test_turn_arrows_follow_each_reported_lamp_on_every_face(self):
        parked = {"gear_selected": "P", "speed_display_aaos": 0, "start_cue": "welcome"}
        for fields in ({"gear_selected": "D"}, parked, dict(parked, charge_state="charging")):
            for dark in (False, True):
                green = int((cluster.NIGHT if dark else cluster.DAY)[5][1:], 16)
                ctx = canvas()
                surface = ctx.get_target()
                for mask, expected in [(2, (True, False)), (1, (False, True)), (3, (True, True)),
                                       (0, (False, False)), (3, (True, True)), (None, (False, False)),
                                       (-1, (False, False)), (5, (False, False)), (True, (False, False)),
                                       (2.0, (False, False))]:
                    with self.subTest(fields=fields, dark=dark, mask=mask):
                        sample = fields if mask is None else dict(fields, turn_signal_lights=mask)
                        cluster.draw(ctx, 960, 240, sample, dark=dark)
                        surface.flush()
                        pixels = memoryview(surface.get_data()).cast("I")
                        # Sample the upper part of each arrowhead on its outward-facing side.
                        lit = tuple(pixels[23 * 960 + x] & 0xffffff == green for x in (316, 644))
                        self.assertEqual(lit, expected)
                        for x in (324, 636):
                            self.assertNotEqual(pixels[23 * 960 + x] & 0xffffff, green)

    def test_odometer_is_optional_and_uses_whole_distance_units_only_on_welcome(self):
        parked = {"gear_selected": "P", "speed_display_aaos": 0, "start_cue": "welcome", "speed_unit": "mph"}
        for metres, unit, expected in [
            (1_897_750, "km", ["1", "897", "km"]), (1_609_343.9, "mi", ["999", "mi"]),
            (1_000_000.75, "m", ["1", "000", "000", "m"]), (0, "mi", ["0", "mi"]),
            (-1, "km", []), (float("nan"), "mi", []), (float("inf"), "km", []), (True, "mi", []),
            ("1897", "km", []), (None, "km", []), (1000, "unknown", []),
        ]:
            with self.subTest(metres=metres, unit=unit):
                fields = dict(parked, distance_unit=unit)
                if metres is not None:
                    fields["odometer_m"] = metres
                self.assertEqual(labels(fields), [*cluster.WELCOME_LABELS, *expected, *"RPD"])
        for changes in ({"gear_selected": "D"}, {"start_cue": "ready", "gear_selected": "R"},
                        {"charge_state": "charging"}, {"charge_port_connected": True}):
            with self.subTest(changes=changes):
                self.assertNotIn("897", labels(dict(parked, odometer_m=897_000, **changes)))

    def test_unplug_returns_to_welcome_without_a_charge_bar(self):
        fields = {"charge_state": "charging", "charge_port_connected": True, "start_cue": "welcome",
                  "gear_selected": "P", "speed_display_aaos": 0, "soc_aaos": 80, "usable_capacity_wh": 100}
        for dark in (False, True):
            ctx = canvas()
            cluster.draw(ctx, 960, 240, fields, dark=dark)
            unplugged = dict(fields, charge_port_connected=False)
            self.assertEqual(cluster.display_mode(unplugged), "welcome")
            cluster.draw(ctx, 960, 240, unplugged, dark=dark)
            surface = ctx.get_target()
            surface.flush()
            pixels = memoryview(surface.get_data()).cast("I")
            self.assertEqual(pixels[120 * 960 + 10], pixels[0])
            self.assertEqual(labels(unplugged), [*cluster.WELCOME_LABELS, "80", "%", *"RPD"])

    def test_charge_bar_follows_charge_and_only_active_charging_pulses(self):
        parked = {"gear_selected": "P", "speed_display_aaos": 0, "usable_capacity_wh": 100}
        for dark in (True, False):
            for state in ("plugged", "idle", "charging", "full", "fault"):
                fields = dict(parked, start_cue="welcome", charge_port_connected=True)
                if state != "plugged":
                    fields["charge_state"] = state

                def sample(value, now):
                    ctx = canvas()
                    with patch("cluster.time.monotonic", return_value=now):
                        cluster.draw(ctx, 960, 240, dict(fields, soc_aaos=value), dark=dark)
                    surface = ctx.get_target()
                    surface.flush()
                    pixels = memoryview(surface.get_data()).cast("I")
                    return tuple(pixels[65 * 960 + x] for x in (10, 450, 455))

                with self.subTest(state=state, dark=dark):
                    fill, before, after = sample(50, 0)
                    self.assertEqual(before, fill)
                    self.assertNotEqual(after, fill)
                    self.assertEqual(sample(None, 0), (after,) * 3)
                    self.assertEqual(sample(0, 0), (after,) * 3)
                    self.assertEqual(sample(50, 2)[0] != fill, state == "charging")

    def test_charging_from_vehicle_state_or_parked_power_reading(self):
        plugged = {"charge_port_connected": True, "gear_selected": "P", "speed_display_aaos": 0}
        self.assertEqual(cluster.display_mode(plugged), "plugged")
        self.assertEqual(cluster.display_mode(dict(plugged, battery_power_mw=4_000)), "plugged")
        self.assertEqual(cluster.display_mode(dict(plugged, battery_power_mw=1_400_000)), "charging")
        self.assertEqual(cluster.display_mode({"charge_state": "charging"}), "charging")
        self.assertEqual(cluster.display_mode({"battery_power_mw": 22_000_000}), "driving")
        self.assertEqual(cluster.display_mode({"charge_state": "idle", "gear_selected": "P"}), "driving")
        for state, mode in (("idle", "waiting"), ("charging", "charging"), ("full", "full"), ("fault", "fault")):
            fields = dict(plugged, charge_state=state, battery_power_mw=22_000_000)
            self.assertEqual(cluster.display_mode(fields), mode)
            for change in ({"charge_port_connected": False}, {"gear_selected": "D"}, {"gear_selected": "R"},
                           {"gear_selected": "N"}, {"speed_display_aaos": -0.5}):
                with self.subTest(state=state, change=change):
                    self.assertEqual(cluster.display_mode(dict(fields, **change)), "driving")

    def test_welcome_requires_confirmed_stationary_park_before_driving(self):
        parked = {"start_cue": "welcome", "gear_selected": "P", "speed_display_aaos": 0}
        self.assertEqual(cluster.display_mode(parked), "welcome")
        for changes in ({"start_cue": None}, {"gear_selected": "D"}, {"gear_selected": "R"},
                        {"gear_selected": "N"}, {"gear_selected": "UNKNOWN"}, {"speed_display_aaos": -0.1},
                        {"speed_display_aaos": None}):
            with self.subTest(changes=changes):
                self.assertEqual(cluster.display_mode(dict(parked, **changes)), "driving")
        self.assertEqual(cluster.display_mode({"gear_selected": "P", "speed_display_aaos": 0}), "driving")
        self.assertEqual(cluster.display_mode(dict(parked, charge_state="charging")), "charging")
        self.assertEqual(cluster.display_mode(dict(parked, charge_port_connected=True)), "plugged")
        self.assertEqual(labels(parked), [*cluster.WELCOME_LABELS, *"RPD"])
        self.assertEqual(labels(dict(parked, soc_aaos=64, usable_capacity_wh=100,
                                     range_m_aaos=160934.4, distance_unit="mi")),
                         [*cluster.WELCOME_LABELS, "100", "mi", "64", "%", *"RPD"])

    @patch("cluster.time.monotonic")
    def test_welcome_entrance_and_interrupted_handoff(self, clock):
        parked = {"start_cue": "welcome", "gear_selected": "P", "speed_display_aaos": 0}
        moving = dict(parked, gear_selected="R", speed_display_aaos=-5)
        transition = cluster.FaceTransition()

        def frame(now, fields):
            clock.return_value = now
            with patch("cluster.paint_text", wraps=cluster.paint_text) as text:
                animating = cluster.draw(canvas(), 960, 240, fields, transition=transition)
            return animating, [call.args[1] for call in text.call_args_list]

        self.assertEqual(frame(1, parked), (True, list("RPD")))
        self.assertEqual(frame(1.12, parked), (True, [*cluster.WELCOME_LABELS, *"RPD"]))
        self.assertEqual(frame(2, parked), (False, [*cluster.WELCOME_LABELS, *"RPD"]))
        self.assertTrue(frame(3, moving)[0])
        self.assertFalse(frame(4, moving)[0])
        transition.progress(None)  # Lost the connection while driving.
        self.assertFalse(frame(5, moving)[0])
        frame(6, parked)
        self.assertNotIn("Hello", frame(6, moving)[1])  # Shift before the greeting ever became visible.
        with_mileage = dict(parked, odometer_m=897_000)
        frame(7, with_mileage)
        self.assertIn("897", frame(8, with_mileage)[1])
        self.assertNotIn("897", frame(9, moving)[1])  # A withdrawn reading also clears during the fade.

    @patch("cluster.time.monotonic")
    def test_welcome_crossfades_energy_from_right_to_left_while_gear_stays_live(self, clock):
        parked = {"start_cue": "welcome", "gear_selected": "P", "speed_display_aaos": 0,
                  "range_m_aaos": 128_000, "soc_aaos": 31, "usable_capacity_wh": 100, "odometer_m": 1_897_000}
        selected = dict(parked, gear_selected="D", range_m_aaos=127_000)
        moving = dict(selected, speed_display_aaos=5, battery_power_mw=-12_000_000)

        def render(fields, transition=None):
            ctx = canvas()
            cluster.draw(ctx, 960, 240, fields, dark=dark, transition=transition)
            return ctx.get_target()

        def pixels(surface, left, right):
            surface.flush()
            data = bytes(surface.get_data())
            stride = surface.get_stride()
            return b"".join(data[row + left * 4:row + right * 4] for row in range(0, len(data), stride))

        for dark in (False, True):
            with self.subTest(dark=dark):
                transition = cluster.FaceTransition()
                clock.return_value = 0
                render(parked, transition)
                welcome = render(dict(parked, range_m_aaos=127_000))
                clock.return_value = 1
                start = render(selected, transition)
                self.assertTrue(pixels(start, 0, 900) == pixels(welcome, 0, 900))
                self.assertTrue(pixels(start, 920, 960) == pixels(render(selected), 920, 960))

                clock.return_value = 1.16
                actual = render(moving, transition)
                expected = render(moving)
                # The shared instruments stay sharp over the fading backdrop.
                self.assertTrue(pixels(actual, 920, 960) == pixels(expected, 920, 960))
                ctx = cairo.Context(expected)
                ctx.set_source_surface(welcome, 0, 1)
                ctx.paint_with_alpha(0.5)
                self.assertTrue(all(abs(a - b) <= 1 for a, b in zip(
                    pixels(actual, 0, 855), pixels(expected, 0, 855))))

                clock.return_value = 1.33
                self.assertTrue(pixels(render(moving, transition), 0, 960) == pixels(render(moving), 0, 960))
                clock.return_value = 2
                render(parked, transition)
                clock.return_value = 2.08
                partial_welcome = pixels(render(parked, transition), 0, 700)
                self.assertTrue(pixels(render(moving, transition), 0, 700) == partial_welcome)

    def test_local_novum_faces_and_tabular_digits(self):
        for weight in (cluster.LIGHT, cluster.REGULAR, cluster.MEDIUM):
            with self.subTest(weight=weight):
                layout = cluster.layout("0123456789", 216, weight)
                font = cluster.FONTS.load_font(layout.get_font_description()).describe()
                self.assertEqual(font.get_family(), "Volvo Novum")
                self.assertEqual(font.get_weight(), weight)
                self.assertEqual(layout.get_unknown_glyphs_count(), 0)
                self.assertEqual(len({cluster.text_width(digit, 216, weight) for digit in "0123456789"}), 1)

    def test_charging_uses_whole_charge_and_range_and_ex30_minutes(self):
        fields = {"charge_state": "charging", "soc_aaos": 28_000, "usable_capacity_wh": 64_000,
                  "range_m_aaos": 172_000, "distance_unit": "mi", "battery_power_mw": 1_200_000,
                  "charge_target_pct": 60, "charge_minutes_remaining": 508}
        self.assertEqual(labels(fields), ["43", "%", "Range", "106 mi", "Charging", "Done in", "8 h 28 min",
                                          "Power", "1 kW", "60", "%"])
        self.assertEqual(cluster.battery_percent(fields), 43.75)
        self.assertEqual(labels(dict(fields, gear_selected="D"))[:5], ["–", "106", "mi", "43", "%"])
        fields.update(soc_aaos=38_887.2, usable_capacity_wh=64_812, range_m_aaos=172_199.808)
        self.assertEqual(labels(fields)[:4], ["60", "%", "Range", "107 mi"])

    def test_charging_uses_only_available_readings(self):
        fields = {"charge_state": "charging", "soc_aaos": 32_000, "usable_capacity_wh": 50_000,
                  "range_m_aaos": 160934.4, "distance_unit": "mi", "battery_power_mw": 7_200_000,
                  "charge_target_pct": 90, "charge_minutes_remaining": 75}
        self.assertEqual(labels(fields), ["64", "%", "Range", "100 mi", "Charging", "Done in", "1 h 15 min",
                                          "Power", "7 kW", "90", "%"])
        self.assertEqual(labels({"charge_state": "charging", "battery_power_mw": -1_000_000,
                                 "charge_target_pct": 150, "charge_minutes_remaining": 0}), ["–", "Charging"])
        for minutes, expected in ((1, "1 min"), (60, "1 h"), (126, "2 h 6 min")):
            self.assertEqual(labels({"charge_state": "charging", "charge_minutes_remaining": minutes})[-2:],
                             ["Done in", expected])
        for invalid in (-1, True, 0.5, "60"):
            self.assertNotIn("Done in", labels({"charge_state": "charging", "charge_minutes_remaining": invalid}))

    def test_charging_columns_stay_put_and_plug_uses_instrument_ink(self):
        fields = dict(charge_state="charging", charge_port_connected=True, soc_aaos=49, usable_capacity_wh=100,
                      range_m_aaos=195000, distance_unit="mi", battery_power_mw=3000000)
        for dark in (True, False):
            for minutes in (75, None):
                ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 1280, 400))
                with patch("cluster.charge_plug") as plug, patch("cluster.paint_text", wraps=cluster.paint_text) as text:
                    cluster.draw(ctx, 1280, 400, dict(fields, charge_minutes_remaining=minutes), dark=dark)
                plug.assert_called_once_with(ctx, (cluster.NIGHT if dark else cluster.DAY)[1])
                positions = {call.args[1]: call.args[2:4] for call in text.call_args_list}
                self.assertEqual(positions["121 mi"], (192, 343))
                self.assertEqual(positions["3 kW"], (450, 343))
                self.assertEqual(positions["Charging"], (1076, 214))
                self.assertEqual(positions.get("Done in"), (1076, 282) if minutes else None)

    @patch("cluster.time.monotonic")
    def test_charge_power_ignores_noise_and_spikes_but_follows_sustained_changes(self, clock):
        transition = cluster.FaceTransition()
        fields = {"charge_state": "charging"}

        def frame(now, mw):
            clock.return_value = now
            return labels(dict(fields, battery_power_mw=mw), transition)

        frame(0, 1_200_000)
        for now, power in ((1, 1_500_000), (2, 1_200_000), (9, 1_500_000), (10, 7_000_000),
                           (11, 1_400_000), (12, 5_100_000), (14.9, 4_900_000)):
            self.assertEqual(frame(now, power)[-2:], ["Power", "1 kW"])
        self.assertEqual(frame(15, 4_900_000)[-1], "5 kW")
        self.assertNotIn("Power", frame(16, None))
        self.assertEqual(frame(17, 300_000)[-1], "<1 kW")
        transition.progress(None)
        frame(20, 11_000_000)
        self.assertEqual(frame(21, 11_000_000)[-1], "11 kW")
        labels(dict(fields, charge_port_connected=False), transition)
        frame(22, 2_000_000)
        self.assertEqual(frame(23, 2_000_000)[-1], "2 kW")

    def test_parked_charge_labels(self):
        fields = dict(charge_port_connected=True, charge_target_pct=80, soc_aaos=80, usable_capacity_wh=100,
                      charge_minutes_remaining=70, battery_power_mw=7_000_000)
        for state, titles in (("idle", ["Waiting"]), ("full", ["Done"]),
                              ("fault", ["Charging fault", "Charging interrupted"])):
            sample = dict(fields, charge_state=state)
            self.assertEqual(labels(sample), ["80", "%", *titles, "80", "%"])
        self.assertEqual(labels({"charge_port_connected": True}), ["–", "Plugged in"])
        self.assertEqual(labels({"charge_state": "fault"}), ["–", "Charging fault", "Charging interrupted"])

    def test_battery_warning_bands_and_vehicle_flag(self):
        for dark in (False, True):
            colors = [cluster.battery_ink(p, False, dark) for p in (16, 15, 10, 5)]
            self.assertEqual(len(set(colors)), 4)
            self.assertEqual(cluster.battery_ink(80, True, dark), colors[1])
            self.assertEqual(cluster.battery_ink(5, True, dark), colors[3])
            self.assertEqual(cluster.battery_ink(0, False, dark), colors[3])
        self.assertEqual(labels({"battery_low": True}), ["–", "–"])

    def test_snowflake_follows_pack_temperature_on_each_face(self):
        faces = (
            {"gear_selected": "D"},
            {"start_cue": "welcome", "gear_selected": "P", "speed_display_aaos": 0},
            {"charge_port_connected": True},
            {"charge_state": "charging"},
            {"charge_state": "full"},
            {"charge_state": "fault"},
        )
        for face in faces:
            for pack, visible in ((-0.1, True), (0, False), (8, False), (None, False), (float("nan"), False)):
                fields = dict(face, soc_aaos=45, usable_capacity_wh=100)
                if pack is not None:
                    fields["pack_temp_c"] = pack
                with self.subTest(face=face, pack=pack), patch("cluster.snowflake") as flake:
                    cluster.draw(canvas(), 960, 240, fields)
                    self.assertEqual(flake.call_count, int(visible))

    @patch("cluster.time.monotonic", lambda: 0)
    def test_solid_charging_band_and_limit_use_one_scale(self):
        for width, height in ((1920, 480), (1920, 448), (1280, 720), (1280, 400)):
            scale = width / 1920
            top = round(height / 2 - 154 * scale)
            bottom = round(height / 2 + 177 * scale)
            for dark in (False, True):
                for charge, limit in ((64, 90), (90, 90), (75, 50), (100, 100)):
                    with self.subTest(size=(width, height), dark=dark, charge=charge, limit=limit):
                        fields = {"charge_state": "charging", "usable_capacity_wh": 100,
                                  "soc_aaos": charge, "charge_target_pct": limit}
                        surface = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
                        cluster.draw(cairo.Context(surface), width, height, fields, dark=dark)
                        surface.flush()
                        pixels = memoryview(surface.get_data()).cast("I")

                        def pixel(x, y):
                            return pixels[y * width + x] & 0xffffff

                        bg = pixel(0, 0)
                        green = 0x237d49 if dark else 0x55b97c
                        track = 0x242931 if dark else 0xe4e7e6
                        end = int(1808 / 1920 * width * charge / 100)
                        marker = int(1808 / 1920 * width * limit / 100)
                        for y in (top + 2, bottom - 4):
                            self.assertEqual(pixel(0, y), green)
                            self.assertEqual(pixel(end - 5, y), green)
                        self.assertEqual(pixel(end - 1, top + 2), green)
                        self.assertEqual(pixel(end + 1, top + 2), track if charge < 100 else bg)
                        self.assertEqual(pixel(0, top - 2), bg)
                        self.assertEqual(pixel(0, bottom + 1), bg)
                        self.assertEqual(pixel(marker, bottom - 4), 0xffffff if dark else 0x202926)
                        self.assertEqual(pixel(marker, bottom + 1), bg)

    @patch("cluster.time.monotonic", lambda: 0)
    def test_changing_limit_only_moves_the_marker_and_its_label(self):
        def above_marker(charge, limit):
            ctx = canvas()
            fields = {"charge_state": "charging", "soc_aaos": charge, "usable_capacity_wh": 100,
                      "range_m_aaos": 384_000, "battery_power_mw": 22_000_000,
                      "charge_minutes_remaining": 75, "charge_target_pct": limit}
            cluster.draw(ctx, 960, 240, fields)
            surface = ctx.get_target()
            surface.flush()
            # At this size the limit marker starts on row 185.
            return bytes(surface.get_data()[:185 * surface.get_stride()])

        for charge in (64, None):
            reference = above_marker(charge, 90)
            for limit in (0, 50, 100, None):
                with self.subTest(charge=charge, limit=limit):
                    self.assertTrue(above_marker(charge, limit) == reference,
                                    "Changing the charge limit altered the display above the marker")

    def test_charging_percent_and_limit_label_placement(self):
        for limit in (0, 50, 90, 100):
            with self.subTest(limit=limit):
                fields = {"charge_state": "charging", "soc_aaos": 0, "usable_capacity_wh": 100,
                          "charge_target_pct": limit}
                surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 1920, 480)
                cluster.draw(cairo.Context(surface), 1920, 480, fields)
                surface.flush()
                pixels = memoryview(surface.get_data()).cast("I")
                marker = round(1808 * limit / 100)

                def ink(left, right, top, bottom):
                    return [(x, y) for y in range(top, bottom) for x in range(left, right)
                            if pixels[y * 1920 + x] & 255 < 128]

                digit = [y for _, y in ink(192, 305, 100, 265)]
                sign = [y for _, y in ink(306, 460, 100, 265)]
                self.assertAlmostEqual(max(digit) - min(digit) + 1, 129, delta=2)
                self.assertAlmostEqual(max(sign) - min(sign) + 1, 93, delta=2)
                self.assertAlmostEqual(max(digit), max(sign), delta=1)
                left = ink(max(0, marker - 112), marker - 4, 370, 417)
                right = ink(marker + 6, marker + 112, 370, 417)
                self.assertFalse(right if limit == 100 else left)
                xs, ys = zip(*(left if limit == 100 else right))
                self.assertGreaterEqual(min(abs(x - marker) for x in xs), 10)
                self.assertAlmostEqual((min(ys) + max(ys)) / 2, 393, delta=2)


class StreamTests(unittest.TestCase):
    units = {"speed_unit": "mph", "distance_unit": "mi"}

    @patch("stream.time.monotonic", return_value=10)
    def test_opd_needs_a_change_in_the_same_connection(self, clock):
        def frame(level):
            fields = dict(self.units, one_pedal_drive=level) if level else self.units
            return json.dumps(fields).encode() + b"\n"

        stream = Stream()
        stream.feed(frame("low"))
        self.assertIsNone(stream.opd_changed_at)
        stream.feed(frame("off") + frame("off"))
        self.assertEqual(stream.opd_changed_at, 10)
        clock.return_value = 11
        stream.feed(frame("off"))
        self.assertEqual(stream.opd_changed_at, 10)
        stream.feed(frame("high"))
        self.assertEqual(stream.opd_changed_at, 11)
        for invalid in (None, "unknown", True, 1):
            stream.feed(frame(invalid) + frame("low"))
            self.assertIsNone(stream.opd_changed_at)
        stream.reset()
        stream.feed(frame("high"))
        self.assertIsNone(stream.opd_changed_at)

    def test_startup_logs_once_per_connection_even_if_speed_stalls(self):
        waiting = json.dumps(self.units).encode() + b"\n"
        stopped = json.dumps(dict(self.units, speed_display_aaos=0)).encode() + b"\n"
        with patch("stream.time.monotonic", side_effect=[10, 10.25, 11, 14, 15, 20, 20.5]), patch("builtins.print") as log:
            stream = Stream()
            stream.feed(waiting + stopped + waiting)
            self.assertTrue(stream.live)
            self.assertNotIn("speed_display_aaos", stream.fields)
            stream.feed(stopped)
            stream.reset()
            stream.feed(stopped)
        self.assertEqual([call.args[0] for call in log.call_args_list], [
            "First snapshot received after 250 ms", "First speed received after 1000 ms",
            "First snapshot received after 500 ms", "First speed received after 500 ms",
        ])

    def test_partial_line_full_replacement_and_stale_reset(self):
        frames = [dict(self.units, night_mode=False, speed_display_aaos=20, turn_signal_lights=3, odometer_m=1_897_750),
                  dict(self.units, night_mode=True)]
        data = b"".join(json.dumps(f).encode() + b"\n" for f in frames)
        with patch("stream.time.monotonic", return_value=100):
            stream = Stream()
            self.assertTrue(stream.dark)
            for i in range(0, len(data), 7):
                stream.feed(data[i:i + 7])
        self.assertTrue(stream.live)
        self.assertEqual(stream.fields, frames[-1])
        self.assertEqual(stream.deadline, 105)
        stream.reset()
        self.assertFalse(stream.live)
        self.assertTrue(stream.dark)
        self.assertEqual(stream.fields, frames[-1])
        stream.feed(b'{"speed_unit":"mph","distance_unit":"mi","speed_display_aaos":13}\n')
        self.assertTrue(stream.live)
        self.assertEqual(stream.fields, dict(self.units, speed_display_aaos=13))

    def test_reject_invalid_frames(self):
        for speed in (True, "0", -101, float("nan")):
            with self.subTest(speed=speed), self.assertRaises(ValueError):
                Stream().feed(json.dumps(dict(self.units, speed_display_aaos=speed)).encode() + b"\n")
        for wire in (b'{}\n', b'{"speed_unit":"mph"}\n', b'{"speed_unit":"mi","distance_unit":"km"}\n',
                     b'{"speed_unit":"mph","distance_unit":"mi","gear_selected":{}}\n', b"[]\n", b"invalid\n",
                     b"X" * (MAX_LINE + 1), b"X" * (MAX_LINE + 1) + b"\n"):
            with self.subTest(wire=wire[:20]), self.assertRaises(ValueError):
                Stream().feed(wire)

    def test_first_snapshot_is_live_as_soon_as_the_line_ends(self):
        stream = Stream()
        stream.feed(b'{"speed_unit":"mph","distance_unit":"mi","speed_display_aaos":0,"gear_selected":"P"}')
        self.assertFalse(stream.live)
        stream.feed(b"\n")
        self.assertTrue(stream.live)
        self.assertEqual(stream.fields["gear_selected"], "P")
