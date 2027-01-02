"""Check the last readings Volvo has for one vehicle. Requires Python 3.9+."""
import argparse
import getpass
import http.client
import json
import math
import re
import sys
import warnings
from contextlib import closing
from datetime import datetime

VEHICLES = "/connected-vehicle/v2/vehicles"
DETAILS = {
    "diagnostics": ("serviceWarning", "distanceToService", "timeToService"),
    "statistics": ("averageEnergyConsumptionSinceCharge",),
    "tyres": ("frontLeft", "frontRight", "rearLeft", "rearRight"),
}
ENERGY = ("chargingStatus", "chargingType", "chargerConnectionStatus", "chargingPower")
ERRORS = {
    401: "Generate a fresh test token for this API.",
    403: "Check the VCC key, token permissions and vehicle access.",
    404: "This resource was not found for the selected vehicle.",
    429: "Rate limit reached. Try again later.",
}


class CheckError(Exception):
    pass


def secret(prompt):
    # Never fall back to an echoed prompt in an IDE or redirected shell.
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        value = getpass.getpass(prompt).strip()
    if not value or not value.isascii() or not value.isprintable() or " " in value:
        raise CheckError("Paste only the requested credential, without a header or Bearer prefix.")
    return value


def get(path, key, token):
    headers = {"Accept": "application/json", "vcc-api-key": key, "Authorization": f"Bearer {token}"}
    # A fixed HTTPS origin, no redirects, no raw error bodies or request URLs in output.
    try:
        with closing(http.client.HTTPSConnection("api.volvocars.com", timeout=12)) as connection:
            connection.request("GET", path, headers=headers)
            response = connection.getresponse()
            if response.status != 200:
                hint = ERRORS.get(response.status, "Volvo did not return a reading.")
                raise CheckError(f"HTTP {response.status}. {hint}")
            result = json.load(response)
    except (OSError, http.client.HTTPException, ValueError):
        raise CheckError("Could not read a JSON response from Volvo. Check the connection.") from None
    if not isinstance(result, dict):
        raise CheckError("Unexpected response from Volvo.")
    return result


def choose_vehicle(vehicles):
    if not isinstance(vehicles, list) or not vehicles:
        raise CheckError("No vehicles returned. Check the Volvo ID and vehicle access.")
    vins = [vehicle.get("vin") for vehicle in vehicles if isinstance(vehicle, dict)]
    if len(vins) != len(vehicles) or not all(isinstance(v, str) and re.fullmatch("[A-Z0-9]{17}", v) for v in vins):
        raise CheckError("Unexpected vehicle list from Volvo.")
    if len(vins) == 1:
        return vins[0]
    for index, vin in enumerate(vins, 1):
        print(f"{index}. VIN ending in {vin[-4:]}")
    choice = input("Vehicle number? ").strip()
    if choice not in map(str, range(1, len(vins) + 1)):
        raise CheckError("Invalid vehicle number.")
    return vins[int(choice) - 1]


def reading(item, *, odometer=False):
    if not isinstance(item, dict) or item.get("status", "OK") != "OK":
        return None
    value, unit = item.get("value"), item.get("unit", "")
    if type(value) in (int, float):
        if not math.isfinite(value):
            return None
    elif not isinstance(value, str) or not re.fullmatch("[A-Z0-9_]+", value):
        return None
    if odometer:
        if type(value) not in (int, float) or unit != "km" or value < 0:
            return None
        label = f"{value:,} km ({math.floor(value / 1.609344):,} mi)"
    else:
        label = f"{value} {unit}".strip()
    stamp = item.get("timestamp") or item.get("updatedAt")
    try:
        measured = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if measured.tzinfo is None:
            return None
    except (AttributeError, ValueError):
        return None
    return f"{label}  ·  reported {measured.astimezone():%Y-%m-%d %H:%M:%S %Z}"


def check(details, energy):
    key = secret("VCC API key (hidden) ")
    token = secret("Connected Vehicle test token (hidden) ")
    vin = choose_vehicle(get(VEHICLES, key, token).get("data"))
    endpoints = {"odometer": ("odometer",)}
    if details:
        endpoints.update(DETAILS)
    mileage = None
    for name, fields in endpoints.items():
        try:
            data = get(f"{VEHICLES}/{vin}/{name}", key, token).get("data")
        except CheckError as error:
            print(f"{name} · {error}")
            continue
        for field in fields:
            item = data.get(field) if isinstance(data, dict) else None
            result = reading(item, odometer=field == "odometer")
            if field == "odometer":
                mileage = result
            print(f"{field} · {result or 'No timestamped reading'}")
    if energy:
        token = secret("Energy API test token for the same account (hidden) ")
        data = get(f"/energy/v2/vehicles/{vin}/state", key, token)
        for field in ENERGY:
            print(f"{field} · {reading(data.get(field)) or 'No timestamped reading'}")
    return 0 if mileage else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--details", action="store_true", help="Also check service, since-charge efficiency and tyre status")
    parser.add_argument("--energy", action="store_true", help="Also check charging with a separate Energy API token")
    args = parser.parse_args()
    try:
        sys.exit(check(args.details, args.energy))
    except CheckError as error:
        sys.exit(str(error))
    except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
        sys.exit("Cancelled. Run in an interactive terminal with hidden input.")
