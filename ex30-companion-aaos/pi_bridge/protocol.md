# Calm display Bluetooth stream

The Pi advertises a bonded RFCOMM service with UUID `9e457bc1-0291-4dcb-8427-919da22db81f`. Android discovers the RFCOMM channel via SDP. There is one car-to-Pi stream, UTF-8 JSON with one object per newline. [Android RFCOMM sockets](https://developer.android.com/reference/android/bluetooth/BluetoothDevice#createRfcommSocketToServiceRecord(java.util.UUID)) · [BlueZ profile API](https://bluez.readthedocs.io/en/latest/profile-api/)

Every line is one complete, flat snapshot, limited to 4096 bytes before the newline. All values are scalars. The required fields are `speed_unit` (`mph`, `km/h`, `m/s`) and `distance_unit` (`mi`, `km`, `m`). This sample describes 60 mph and 100 miles of range.

```json
{"speed_display_aaos":26.8224,"speed_unit":"mph","range_m_aaos":160934.4,"distance_unit":"mi","night_mode":false}
```

Missing fields clear the previous value. The property table lists the vehicle readings and their units. The selected gear is a letter. Switches are booleans. A positive normalized power value means charging or regeneration. [Field sources](../docs/properties.md) · [Android wire mapping](../app/src/main/java/com/ex30companion/WireFieldMapper.kt)

`charge_state` carries `idle`, `charging`, `full` or `fault` when the car reports a known state. `charge_port_connected` reports the cable independently, `charge_target_pct` is the selected limit, and `charge_minutes_remaining` is the EX30’s estimate in whole minutes until the target is reached. Each field is optional. Unplugging or leaving the charging state clears the estimate, even if the cable stays connected. Resuming requires a fresh estimate.

`pack_temp_c` is the average traction-battery temperature in degrees Celsius. `battery_low` carries the vehicle’s low-energy flag. Each field is omitted when its reading is unavailable.

`turn_signal_lights` carries the instantaneous AAOS lamp bits. Values are 0 for off, 1 for right, 2 for left and 3 for both. `odometer_m` is the car’s total distance in metres. These fields are independent and optional. Zero is a valid reading for either.

`one_pedal_drive` carries the current setting as `off`, `low` or `high`. The Pi shows a change only between two known readings on the same connection. A missing value clears the baseline.

In Park, `trip_m` and `trip_seconds` carry the [completed drive](../docs/properties.md#this-drive) in metres and whole seconds. Optional `trip_wh` is net energy used in watt-hours, positive for consumption. The Pi converts these totals using `distance_unit`. Charging takes precedence over the trip card.

Android sends `start_cue: "welcome"` for the initial stationary Park reading and `start_cue: "ready"` during the following shift into D or R at up to 5 km/h in either direction. Once that departure ends the field is omitted, including at later stops and on Bluetooth reconnects. The car app tracks the cue even while the Pi is disconnected.

Android sends changed readings up to 20 times a second and a current snapshot at least once per second while connected. The Pi closes a silent connection after five seconds without a valid snapshot, including while waiting for the first snapshot.

Android holds speed and battery power independently for five seconds from the last valid measurement. Newer measurements refresh an unchanged value. Replayed timestamps and temporary gaps do not restart the timer. A missing speed also clears `start_cue`.

After a driving disconnect the Pi holds the instruments until five seconds after the last snapshot. It drops turn pulses and the starting cue on disconnect. It retains the range and battery until the next snapshot or standby. A parked disconnect goes straight to standby.
