# Vehicle signals

Only supported, permitted, available values enter a snapshot. The app uses the public Android Automotive property manager in the signed-in car user’s process. The upstream project recorded the core driving and energy properties on a retail EX30. The display-unit preferences and usable capacity were also exercised on Google’s Android 15 Automotive image. [Android property reference](https://developer.android.com/reference/android/car/VehiclePropertyIds) · [Upstream EX30 property inventory](https://github.com/ifmeidan/ex-30-driver-display/blob/be10605dd7d427c99effbb98255ca3e31bac33aa/ex30-companion-aaos/docs/properties.md)

| Android property | How the display uses it |
| --- | --- |
| `PERF_VEHICLE_SPEED_DISPLAY` | Calibrated display speed in metres per second. Android accepts finite values from −100 to 100 m/s and holds the last good speed for up to five seconds from measurement. The Pi rounds the magnitude in the selected unit and shows a dash when no reading is available. |
| `PERF_VEHICLE_SPEED` | Raw speed in metres per second. The car app integrates its magnitude for [This drive](#this-drive), counting travel in both directions. |
| `VEHICLE_SPEED_DISPLAY_UNITS`, `DISTANCE_DISPLAY_UNITS` | Independent speed and distance preferences. If absent, US and GB Android locales default to mph and miles, other locales to km/h and kilometres. |
| `RANGE_REMAINING` | Car-estimated remaining distance in metres. The display rounds down after converting to the selected unit. A mile is 1,609.344 m. |
| `PERF_ODOMETER` | Total vehicle distance in kilometres, converted to metres for Bluetooth. The welcome face shows completed whole units in the selected distance unit. Requires the optional third-party mileage permission. |
| `EV_BATTERY_LEVEL` | Remaining energy in Wh. Divide by `EV_CURRENT_BATTERY_CAPACITY` or, when unavailable, `INFO_EV_BATTERY_CAPACITY`. The display rounds down to a whole percentage and uses the full reading for the bar. |
| `FUEL_LEVEL_LOW` | If the car reports low traction-battery energy, the battery icon or charging bolt shows at least amber. The displayed percentage also selects amber at 15%, orange at 10%, and red at 5% and below. |
| `EV_BATTERY_AVERAGE_TEMPERATURE` | A snowflake beside the battery percentage appears below 0°C pack temperature. A reading at or above 0°C, or an unavailable reading, clears it. |
| `GEAR_SELECTION`, `PARKING_BRAKE_ON` | Highlight the selected gear and show the steady engaged parking brake independently. |
| `TURN_SIGNAL_LIGHT_STATE` | Actual right and left lamps. Both green arrows light together when both lamps are on. The car supplies each on and off pulse. Requires the optional exterior-light read permission. |
| `EV_BATTERY_INSTANTANEOUS_CHARGE_RATE` | The app reverses the sign reported by the EX30 so that positive readings mean energy entering the battery. Android holds a valid reading for up to five seconds from measurement. The Pi shows whole kW during charging and filters brief fluctuations. Android’s [AC current limit](https://developer.android.com/reference/android/car/VehiclePropertyIds#EV_CHARGE_CURRENT_DRAW_LIMIT) is a setting and cannot tell us the measured input power. The driving gauge spans 200 kW draw and 100 kW regeneration. Volvo’s available power, regen limits and friction braking require separate inputs. |
| `EV_CHARGE_PORT_CONNECTED` | Cable status for the plug indicator and parked charging views. |
| `EV_CHARGE_STATE` | Charging, full and error select the corresponding parked face. Full means the configured target was reached. Idle with a connected cable shows “Waiting”. A cable alone shows “Plugged in”. If the state is unavailable, Park, a connected cable and at least 100 W into the pack qualify as active charging. Motion, a driving gear or a disconnected cable rules out all charging faces. |
| `EV_CHARGE_PERCENT_LIMIT`, `EV_CHARGE_TIME_REMAINING` | The EX30 reports the charge target as a percentage and its time estimate in [whole minutes](https://github.com/ifmeidan/ex-30-driver-display/blob/880b19598a83dfb958a66d94e3fb4f36231a2e02/ex30-companion-aaos/docs/properties.md#L23). A reading of 508 means 8 h 28 min. Zero or missing estimates stay hidden. An interrupted session clears the estimate until a new one arrives. |
| `NIGHT_MODE` | Cabin-light fallback when Android’s current UI mode is undefined. The service gives an explicit day/night UI configuration precedence. |

The low-energy flag, pack temperature and charging-state transitions were exercised with simulated readings on Google’s Android 15 Automotive image. Their availability to this app on a retail EX30 still needs confirmation.

Setup requests `READ_CAR_EXTERIOR_LIGHTS` and `CAR_MILEAGE_3P` only on builds that offer them as runtime permissions. Each instrument also needs a supported vehicle property and an available reading. Both permissions are feature-gated in Android 15 r36. Retail EX30 support for each is unverified. [Android 15 car permission declarations](https://android.googlesource.com/platform/packages/services/Car/+/refs/tags/android-15.0.0_r36/service/AndroidManifest.xml) · [Lamp state](https://developer.android.com/reference/android/car/VehiclePropertyIds#TURN_SIGNAL_LIGHT_STATE) · [Odometer](https://developer.android.com/reference/android/car/VehiclePropertyIds#PERF_ODOMETER)

There is no verified ordinary-app feed for the EX30’s recognized road-sign speed limit, the automatic rain-sensor indicator or the factory position-lamp status. The Pi leaves these off the display. The red PARK label reports engagement. A flashing fault indication would need its own source.

Raw and displayed speed are requested at 10 Hz, power at 20 Hz and other continuous properties at 1 Hz, within the rate bounds advertised by the vehicle. Other properties are read once or observed on change.

## Parked diagnostics

Open **More info → Vehicle report** in setup for a QR report of the property IDs Android makes [visible to this app](https://developer.android.com/reference/android/car/hardware/property/CarPropertyManager#getPropertyList()). Missing IDs can mean either a permission limit or an unsupported property. The inventory includes manufacturer-specific IDs without reading their values.

If **Include driving state** appears, you can grant access to the [current automation level](https://developer.android.com/reference/android/car/VehiclePropertyIds#VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL). The paired display service remembers the distinct levels it receives while active. Reopen **Vehicle report** after parking, before the app process exits. A level alone cannot identify Pilot Assist.

Scan each QR code and copy the text, or share a clear image of each code. `LEVEL` is the parked reading, `SEEN` lists observed levels and `-` means no reading. `IDS` contains hexadecimal property IDs. Use `PAGE` and `COUNT` to check the report is complete.

To investigate an unexpected wake, note the time and open **Vehicle report** next time you're in Park. Each inventory page shows up to three recent connection records, newest first, with local times (`HH:mm:ss.SSS`). They clear when the app process ends.

- `DROP` records the disconnect. `PAUSE` means the service closed it, `RADIO` means Bluetooth went off, `LOST` means the link failed and `SWITCH` means the target changed. `DROP -` means the app observed no preceding disconnect.
- `RECONNECT` records the first successful Bluetooth snapshot on that connection. A dash means no matching reconnect was observed.
- Each `SCREEN` is the [Android display state](https://developer.android.com/reference/android/view/Display#getState()) at that event. Off is `1`, on is `2`, doze is `3` and a missing display is `-`. For example, `DROP PAUSE SCREEN 3 AT 18:10:07.000 RECONNECT 18:10:10.123 SCREEN 2` means the app paused during doze and sent readings again with the screen on.
- `IGNITION` lists the last ten [ignition states](https://developer.android.com/reference/android/car/VehicleIgnitionState) in time order using the car's measurement times. The app records the first reading and subsequent changes while the service is active. It can miss transitions during sleep.

### Internal test reports

With [diagnostic checks](../../docs/development.md#test-notifications-and-music-in-park) enabled, the same dated report contains additional QR pages. **Next** and **Previous** cycle through a fixed snapshot. Reopen the report to capture new observations. The page number includes all sections. The property count covers only the inventory. An unavailable car service still permits sharing the check results.

- **Drive checks** records whether the listener is connected. A check starts only on request and ends on stop, timeout or listener disconnect. The report distinguishes a check with zero events from one never started. It includes total events and the last 16 posts or removals with local time, source package, category and a channel number local to that check. Android can post an update to an existing notification. Neither a notification nor its removal establishes Pilot Assist status.
- **Media** on those pages lists the six most recent sources by access method, playback state, title and artist availability, artwork type, and counts of observed title and thumbnail changes. Comparison runs only while the media screen is open. A static source icon can appear as artwork. No media history persists after the process exits.
- **Vehicle access** includes outside temperature in °C and pressure in kPa for each visible wheel area. **Include tire pressure** appears only when Android defines an optional permission the app can request. Parked availability checks use public Android property reads. `DENIED` indicates an access refusal, `UNSUPPORTED` a rejected property or area, and `UNAVAILABLE` no usable result. An access refusal alone cannot prove that a sensor exists.
- The permissions list includes the car service’s visible normal and runtime permissions, known third-party permissions and selected privileged ones. `MISSING` means Android could not resolve the permission. `UNGRANTED` identifies a declared runtime permission without a grant. `UNDECLARED_RUNTIME` and `UNDECLARED_NORMAL` are defined permissions outside the app manifest. `RESTRICTED` indicates no ordinary runtime request. `GRANTED` still requires the car to provide the property. Settings availability tells us whether Android can open a settings screen. The switches available there depend on Volvo.

## This drive

The [trip meter](../app/src/main/java/com/ex30companion/TripMeter.kt) starts on a shift into D or R after observing Park. It counts stops and changes of direction until the next Park. Bluetooth reconnects leave the calculation running. Waking mid-drive or travelling less than 100 m skips the summary.

Distance and energy are estimates. Each interval uses the average of consecutive vehicle samples and their timestamps. Regeneration reduces net battery use. A gap of five seconds or more in raw speed skips the summary. A gap in power of that length or zero or negative net consumption hides just the efficiency row.
