# Calm display Bluetooth stream

The Pi advertises a bonded RFCOMM service with UUID `9e457bc1-0291-4dcb-8427-919da22db81f`. Android discovers the RFCOMM channel via SDP. One socket carries UTF-8 JSON with one object per newline in each direction. [Android RFCOMM sockets](https://developer.android.com/reference/android/bluetooth/BluetoothDevice#createRfcommSocketToServiceRecord(java.util.UUID)) · [BlueZ profile API](https://bluez.readthedocs.io/en/latest/profile-api/)

Every line from Android is one complete, flat snapshot, limited to 4096 bytes before the newline. All values are scalars. The required fields are `speed_unit` (`mph`, `km/h`, `m/s`) and `distance_unit` (`mi`, `km`, `m`). This sample describes 60 mph and 100 miles of range.

```json
{"speed_display_aaos":26.8224,"speed_unit":"mph","range_m_aaos":160934.4,"distance_unit":"mi","night_mode":false}
```

Missing fields clear the previous value. The property table lists the vehicle readings and their units. The selected gear is a letter. Switches are booleans. A positive normalized power value means charging or regeneration. [Field sources](../docs/properties.md) · [Android wire mapping](../app/src/main/java/com/ex30companion/WireFieldMapper.kt)

`charge_state` carries `idle`, `charging`, `full` or `fault` when the car reports a known state. `charge_port_connected` reports the cable independently, `charge_target_pct` is the selected limit, and `charge_minutes_remaining` is the EX30’s estimate in whole minutes until the target is reached. Each field is optional. Unplugging or leaving the charging state clears the estimate, even if the cable stays connected. Resuming requires a fresh estimate.

`pack_temp_c` is the average traction-battery temperature in degrees Celsius. `battery_low` carries the vehicle’s low-energy flag. Each field is omitted when its reading is unavailable.

`turn_signal_lights` carries the instantaneous AAOS lamp bits. Values are 0 for off, 1 for right, 2 for left and 3 for both. `odometer_m` is the car’s total distance in metres. These fields are independent and optional. Zero is a valid reading for either.

In Park, `trip_m` and `trip_seconds` carry the [completed drive](../docs/properties.md#this-drive) in metres and whole seconds. Optional `trip_wh` is net energy used in watt-hours, positive for consumption. The Pi converts these totals using `distance_unit`. Charging takes precedence over the trip card.

Android sends `start_cue: "welcome"` for the initial stationary Park reading and `start_cue: "ready"` during the following shift into D or R at up to 5 km/h in either direction. Once that departure ends the field is omitted, including at later stops and on Bluetooth reconnects. The car app tracks the cue even while the Pi is disconnected.

Android sends changed readings up to 20 times a second and a current snapshot at least once per second while connected. The Pi closes a silent connection after five seconds without a valid snapshot, including while waiting for the first snapshot.

Android holds speed and battery power independently for five seconds from the last valid measurement. Newer measurements refresh an unchanged value. Replayed timestamps and temporary gaps do not restart the timer. A missing speed also clears `start_cue`.

After a driving disconnect the Pi holds the instruments until five seconds after the last snapshot. It drops turn pulses and the starting cue on disconnect. It retains the range and battery until the next snapshot or standby. A parked disconnect goes straight to standby.

## Dashboard updates

An optional `update` field carries one command on a normal snapshot. The Pi replies with a separate JSON line under 256 bytes. The [standard installer](../../SETUP.md#set-up-the-pi) sets up the receiver and its public verification key. Only the saved car can use it.

| Android `update` | Pi `update` and fields |
| --- | --- |
| `slots` on connection and before each retry | `info` with integer `active` and `saved` builds. Zero means built-in. `start_failed` carries the same fields after a failed launch. `rejected` means the Pi could not verify the result of a previous save. |
| `part` with byte `offset` and base64 `data` of up to 1536 decoded bytes | `next` with the expected byte `offset`, or `ready` with the lowercase SHA-256 `digest` of the verified, test-rendered package. |
| `save` with the matching `digest` | `info` after read-back. Android rechecks the version if the receipt is lost. |
| `cancel` | Discard pending bytes. An authorized write finishes independently. |

The Bluetooth service automatically sends a bundled build higher than `saved`. It waits for each acknowledgement while live readings continue. Every part and the final save require Park and zero raw and displayed speeds measured within the last two seconds. Losing any of those conditions cancels the transfer. The next eligible snapshot starts over at byte zero.

If the app has a bundled dashboard, Android waits five seconds after a rejection or timeout and retries once per connection. Each subsequent **Try again** tap requests one more attempt. Every retry checks the slots first. Leaving Park does not count as a failure.

The Pi checks every intervening snapshot for `gear_selected` equal to `P` and numeric `speed_display_aaos` equal to zero. A rejection returns `rejected`. The matching save must arrive within five seconds of `ready`. A disconnect discards uncommitted bytes. After authorization, the Pi finishes the write even if the car moves or disconnects. A reconnect queries the slots again.

The signed package is at most 65,536 bytes. Its 12-byte header contains ASCII `EXD1`, build 1–2,147,483,647 and total length including signature. Both numbers are unsigned big-endian 32-bit integers. The UTF-8 JSON body maps exactly `stream`, `cluster` and `dashboard` to source text. A 64-byte Ed25519 signature covers the header and body.

Before replying `ready`, the Pi renders the signed dashboard in an isolated process. The waiting screen must leave the build unconfirmed. The first simulated live reading must confirm it.

The privileged writer rechecks the signature and build number, writes and flushes the preallocated spare [dashboard slot](../../docs/dashboard-storage.md), then verifies the bytes after restoring read-only protection. A receipt in the slot binds the launch result to the exact signed package. A new build can start only on the next boot. A failed build still counts toward `saved` so the app won’t keep sending it.
