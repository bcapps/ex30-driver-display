# App permissions

| Android permission | Purpose |
| --- | --- |
| `BLUETOOTH_SCAN`, `BLUETOOTH_CONNECT` | Find the named Pi during parked setup, pair through Android and connect to its bonded RFCOMM service. The scan is declared `neverForLocation`. |
| `BLUETOOTH_ADVERTISE` | Send the re-pairing request and code confirmation over Bluetooth LE during parked recovery. |
| `READ_CAR_EXTERIOR_LIGHTS`, `CAR_MILEAGE_3P` | Read turn-signal lamp pulses and the odometer where Android offers those permissions. |
| `CAR_DRIVING_STATE_3P` | Optional access to the current automation level. Only **Vehicle signals** offers this request, and only when Android lets the driver grant it. |
| `CAR_SPEED`, `CAR_ENERGY` | Runtime permissions for raw and displayed speed, energy, range, pack power, battery temperature and regenerative braking state. Android controls their prompt wording. |
| `READ_CAR_DISPLAY_UNITS`, `CAR_POWERTRAIN`, `CAR_EXTERIOR_ENVIRONMENT`, `CAR_ENERGY_PORTS`, `CAR_INFO` | Display preferences, selected gear, parking brake, regeneration level, ignition state for diagnostics, night fallback, charge-port state and nominal battery capacity. |
| `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_CONNECTED_DEVICE`, `RECEIVE_BOOT_COMPLETED` | Keep the selected display connected in the background and resume after boot. |

The manifest contains the namespaced car permissions. Android decides which properties are available to this app on each vehicle. [Manifest](../app/src/main/AndroidManifest.xml)
