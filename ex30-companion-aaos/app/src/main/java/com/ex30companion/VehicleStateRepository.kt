package com.ex30companion

import android.car.VehiclePropertyIds.EV_CHARGE_PORT_CONNECTED
import android.car.VehiclePropertyIds.EV_CHARGE_STATE
import android.car.VehiclePropertyIds.EV_CHARGE_TIME_REMAINING
import android.car.hardware.property.EvChargeState.STATE_CHARGING
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

/** Only available vehicle values belong in a full display snapshot. */
object VehicleStateRepository {
    private val values = MutableStateFlow(emptyMap<Int, Any>())
    val state = values.asStateFlow()

    fun clear() {
        values.value = emptyMap()
    }

    fun update(id: Int, value: Any?) {
        values.update { old ->
            val next = when {
                old[id] == value -> old
                value == null -> old - id
                else -> old + (id to value)
            }
            val port = next[EV_CHARGE_PORT_CONNECTED]
            val chargeState = next[EV_CHARGE_STATE]
            // Cars without a port reading can still report the start and end of charging.
            val lostSignal = value == null && old[id] != null &&
                (id == EV_CHARGE_PORT_CONNECTED || (port == null && id == EV_CHARGE_STATE))
            val inactive = port == false || (port == null && chargeState != null && chargeState != STATE_CHARGING)
            val seconds = next[EV_CHARGE_TIME_REMAINING]
            if (seconds != null && seconds != 0 && (seconds !is Int || seconds < 0 || inactive || lostSignal)) {
                next - EV_CHARGE_TIME_REMAINING
            } else next
        }
    }
}
