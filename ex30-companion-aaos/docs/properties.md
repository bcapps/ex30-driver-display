# Vehicle signals

Only supported, permitted, available values enter a snapshot. The app uses the public Android Automotive property manager in the signed-in car user’s process. The upstream project recorded the core driving and energy properties on a retail EX30. The display-unit preferences and usable capacity were also exercised on Google’s Android 15 Automotive image. [Android property reference](https://developer.android.com/reference/android/car/VehiclePropertyIds) · [Upstream EX30 property inventory](https://github.com/ifmeidan/ex-30-driver-display/blob/be10605dd7d427c99effbb98255ca3e31bac33aa/ex30-companion-aaos/docs/properties.md)

| Android property | How the display uses it |
| --- | --- |
| `PERF_VEHICLE_SPEED_DISPLAY` | Calibrated display speed in metres per second. Android accepts finite values from −100 to 100 m/s with a vehicle timestamp less than three seconds old. The Pi rounds the magnitude in the selected unit and shows a dash when speed is unavailable. |
| `VEHICLE_SPEED_DISPLAY_UNITS`, `DISTANCE_DISPLAY_UNITS` | Independent speed and distance preferences. If absent, US and GB Android locales default to mph and miles, other locales to km/h and kilometres. |
| `RANGE_REMAINING` | Car-estimated remaining distance in metres. The display rounds down after converting to the selected unit. A mile is 1,609.344 m. |
| `PERF_ODOMETER` | Total vehicle distance in kilometres, converted to metres for Bluetooth. The welcome face shows completed whole units in the selected distance unit. Requires the optional third-party mileage permission. |
| `EV_BATTERY_LEVEL` | Remaining energy in Wh. Divide by `EV_CURRENT_BATTERY_CAPACITY` or, when unavailable, `INFO_EV_BATTERY_CAPACITY`. The display rounds down to a whole percentage and uses the full reading for the bar. |
| `FUEL_LEVEL_LOW` | If the car reports low traction-battery energy, the battery icon or charging bolt shows at least amber. The displayed percentage also selects amber at 15%, orange at 10%, and red at 5% and below. |
| `EV_BATTERY_AVERAGE_TEMPERATURE` | A snowflake beside the battery percentage appears below 0°C pack temperature. A reading at or above 0°C, or an unavailable reading, clears it. |
| `GEAR_SELECTION`, `PARKING_BRAKE_ON` | Highlight the selected gear and show the steady engaged parking brake independently. |
| `TURN_SIGNAL_LIGHT_STATE` | Actual right and left lamps. Both green arrows light together when both lamps are on. The car supplies each on and off pulse. Requires the optional exterior-light read permission. |
| `EV_BATTERY_INSTANTANEOUS_CHARGE_RATE` | Upstream observed the EX30 reports the opposite sign to Android’s specification. The app preserves its EX30 sign correction. During charging the Pi shows whole kW going into the battery. Android’s [AC current limit](https://developer.android.com/reference/android/car/VehiclePropertyIds#EV_CHARGE_CURRENT_DRAW_LIMIT) is a setting and cannot tell us the measured input power. The driving gauge spans 200 kW draw and 100 kW regeneration. Those are drawing scales. Volvo’s exact available power, regen limits and friction braking require separate inputs. |
| `EV_CHARGE_PORT_CONNECTED` | Cable status for the plug indicator and parked charging views. |
| `EV_CHARGE_STATE` | Charging, full and error select the corresponding parked face. Full means the configured target was reached. Idle with a connected cable shows “Waiting”. A cable alone shows “Plugged in”. If the state is unavailable, Park, a connected cable and at least 100 W into the pack qualify as active charging. Motion, a driving gear or a disconnected cable rules out all charging faces. |
| `EV_CHARGE_PERCENT_LIMIT`, `EV_CHARGE_TIME_REMAINING` | The EX30 reports the charge target as a percentage and its time estimate in [whole minutes](https://github.com/ifmeidan/ex-30-driver-display/blob/880b19598a83dfb958a66d94e3fb4f36231a2e02/ex30-companion-runner/docs/aaos_bridge.md#L38). A reading of 508 means 8 h 28 min. Zero or missing estimates stay hidden. |
| `NIGHT_MODE` | Cabin-light fallback when Android’s current UI mode is undefined. The service gives an explicit day/night UI configuration precedence. |

The low-energy flag, pack temperature and charging-state transitions were exercised with simulated readings on Google’s Android 15 Automotive image. Their availability to this app on a retail EX30 still needs confirmation.

Setup requests `READ_CAR_EXTERIOR_LIGHTS` and `CAR_MILEAGE_3P` only on builds that offer them as runtime permissions. Each instrument also needs a supported vehicle property and an available reading. Both permissions are feature-gated in Android 15 r36. Retail EX30 support for each is unverified. [Android 15 car permission declarations](https://android.googlesource.com/platform/packages/services/Car/+/refs/tags/android-15.0.0_r36/service/AndroidManifest.xml) · [Lamp state](https://developer.android.com/reference/android/car/VehiclePropertyIds#TURN_SIGNAL_LIGHT_STATE) · [Odometer](https://developer.android.com/reference/android/car/VehiclePropertyIds#PERF_ODOMETER)

There is no verified ordinary-app feed for the EX30’s recognized road-sign speed limit, the automatic rain-sensor indicator or the factory position-lamp status. The Pi leaves these off the display. The red PARK label reports engagement. A flashing fault indication would need its own source.

Display speed is requested at up to 10 Hz, power at 20 Hz, and other continuous properties at 1 Hz, within the rate bounds advertised by the vehicle. Other properties are read once or observed on change.
