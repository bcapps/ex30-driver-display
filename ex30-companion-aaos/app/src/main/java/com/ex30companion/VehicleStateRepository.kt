package com.ex30companion

import android.car.VehiclePropertyIds.EV_CHARGE_PORT_CONNECTED
import android.car.VehiclePropertyIds.EV_CHARGE_STATE
import android.car.VehiclePropertyIds.EV_CHARGE_TIME_REMAINING
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY
import android.car.hardware.property.EvChargeState.STATE_CHARGING

/** Vehicle timestamps and elapsedRealtimeNanos share the head unit's monotonic clock. */
data class DisplaySpeed(val mps: Float, val measuredAtNs: Long) {
    fun freshAt(nowNs: Long) = nowNs - measuredAtNs in 0 until 3_000_000_000L
}

/** The main thread publishes immutable samples for the Bluetooth writer. */
class VehicleStateRepository {
    @Volatile var sample = DisplaySample()
        private set

    fun clear() {
        sample = DisplaySample()
    }

    fun updateSpeed(mps: Float?, measuredAtNs: Long, nowNs: Long) {
        val previous = sample.values[PERF_VEHICLE_SPEED_DISPLAY] as? DisplaySpeed
        if (previous != null && measuredAtNs in 1..previous.measuredAtNs) return
        val speed = mps?.takeIf { it in -100f..100f && measuredAtNs > 0 }
            ?.let { DisplaySpeed(it, measuredAtNs) }?.takeIf { it.freshAt(nowNs) }
        update(PERF_VEHICLE_SPEED_DISPLAY, speed)
    }

    fun update(id: Int, value: Any?) {
        val old = sample.values
        if (old[id] == value) return
        val next = if (value == null) old - id else old + (id to value)
        val port = next[EV_CHARGE_PORT_CONNECTED]
        val chargeState = next[EV_CHARGE_STATE]
        // Cars without a port reading can still report the start and end of charging.
        val lostSignal = value == null && old[id] != null &&
            (id == EV_CHARGE_PORT_CONNECTED || (port == null && id == EV_CHARGE_STATE))
        val inactive = port == false || (port == null && chargeState != null && chargeState != STATE_CHARGING)
        val minutes = next[EV_CHARGE_TIME_REMAINING]
        val values = if (minutes != null && minutes != 0 && (minutes !is Int || minutes < 0 || inactive || lostSignal)) {
            next - EV_CHARGE_TIME_REMAINING
        } else next
        sample = sample.next(values)
    }
}
