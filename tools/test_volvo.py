import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import volvo

STAMP = "2026-12-28T09:12:00.123Z"
VIN = "YV100000000000001"


class VolvoTest(unittest.TestCase):
    def test_readings(self):
        item = dict(value=23554, unit="km", timestamp=STAMP)
        self.assertIn("23,554 km (14,635 mi)", volvo.reading(item, odometer=True))
        self.assertIn("0 km (0 mi)", volvo.reading(dict(item, value=0), odometer=True))
        for change in (dict(unit="mi"), dict(value=-1), dict(value=True), dict(value=float("nan")),
                       dict(timestamp=None), dict(timestamp="unknown"), dict(status="ERROR")):
            self.assertIsNone(volvo.reading(dict(item, **change), odometer=True))
        self.assertIsNone(volvo.reading(None))

    @patch("builtins.input", return_value="2")
    @patch("volvo.secret", side_effect=["app-key", "vehicle-token", "energy-token"])
    @patch("volvo.get")
    def test_separate_tokens_and_no_full_vin_in_output(self, get, secret, choose):
        get.side_effect = [
            {"data": [{"vin": "YV100000000000002"}, {"vin": VIN}]},
            {"data": {"odometer": dict(value=8, unit="km", timestamp=STAMP)}},
            volvo.CheckError("Unavailable"),
            {"data": {"averageEnergyConsumptionSinceCharge": dict(value=17, unit="kWh/100km", timestamp=STAMP)}},
            {"data": {}},
            {"chargingStatus": dict(status="OK", value="SCHEDULED", updatedAt=STAMP)},
        ]
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(volvo.check(True, True), 0)
        self.assertIn("SCHEDULED", out.getvalue())
        self.assertIn("17 kWh/100km", out.getvalue())
        self.assertNotIn(VIN, out.getvalue())
        self.assertNotIn("token", out.getvalue())
        self.assertEqual(get.call_args_list[1].args, (f"{volvo.VEHICLES}/{VIN}/odometer", "app-key", "vehicle-token"))
        self.assertEqual(get.call_args.args, (f"/energy/v2/vehicles/{VIN}/state", "app-key", "energy-token"))

    @patch("volvo.http.client.HTTPSConnection")
    def test_read_only_and_no_redirects(self, connect):
        connection = connect.return_value
        response = connection.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"data": [{"vin": VIN}]})
        self.assertEqual(volvo.choose_vehicle(volvo.get(volvo.VEHICLES, "key", "token")["data"]), VIN)
        connect.assert_called_once_with("api.volvocars.com", timeout=12)
        connection.request.assert_called_once_with("GET", volvo.VEHICLES, headers={
            "Accept": "application/json", "vcc-api-key": "key", "Authorization": "Bearer token",
        })
        for status in (302, 401, 403, 429):
            connection.reset_mock()
            response.status = status
            with self.assertRaisesRegex(volvo.CheckError, f"HTTP {status}"):
                volvo.get(volvo.VEHICLES, "key", "token")
            connection.request.assert_called_once()
            response.read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
