package com.ex30companion

import android.car.VehiclePropertyIds.EV_CHARGE_PORT_CONNECTED
import android.car.VehiclePropertyIds.EV_CHARGE_STATE
import android.car.VehiclePropertyIds.EV_CHARGE_TIME_REMAINING
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY
import android.car.hardware.property.EvChargeState.STATE_CHARGING
import android.car.hardware.property.EvChargeState.STATE_UNKNOWN

/** Vehicle timestamps and elapsedRealtimeNanos share the head unit's monotonic clock. */
data class TimedReading(val value: Float, val measuredAtNs: Long) {
    fun freshAt(nowNs: Long) = nowNs - measuredAtNs in 0 until 3_000_000_000L
}

/** The main thread publishes immutable samples for the Bluetooth writer. */
class VehicleStateRepository {
    // Keep the last timestamp even when an unavailable event clears the displayed value.
    private val lastMeasured = mutableMapOf<Int, Long>()

    @Volatile var sample = DisplaySample()
        private set

    fun clear() {
        lastMeasured.clear()
        sample = DisplaySample()
    }

    fun updateTimed(id: Int, value: Float?, measuredAtNs: Long, nowNs: Long) {
        if (measuredAtNs !in 1..nowNs) return update(id, null)
        val last = lastMeasured[id]
        if (last != null && (measuredAtNs < last || (measuredAtNs == last && value != null))) return
        lastMeasured[id] = measuredAtNs
        val reading = value?.takeIf { it.isFinite() && (id != PERF_VEHICLE_SPEED_DISPLAY || it in -100f..100f) }
            ?.let { TimedReading(it, measuredAtNs) }?.takeIf { it.freshAt(nowNs) }
        update(id, reading)
    }

    fun update(id: Int, raw: Any?) {
        val value = if (id == EV_CHARGE_STATE && raw == STATE_UNKNOWN) null else raw
        val old = sample.values
        if (old[id] == value) return
        val next = if (value == null) old - id else old + (id to value)
        val port = next[EV_CHARGE_PORT_CONNECTED]
        val chargeState = next[EV_CHARGE_STATE]
        // An interrupted charge can leave the cable connected. Wait for a new estimate on resume.
        val lostSignal = value == null && (id == EV_CHARGE_PORT_CONNECTED || id == EV_CHARGE_STATE)
        val inactive = port == false || (chargeState != null && chargeState != STATE_CHARGING)
        val minutes = next[EV_CHARGE_TIME_REMAINING]
        val values = if (minutes != null && minutes != 0 && (minutes !is Int || minutes < 0 || inactive || lostSignal)) {
            next - EV_CHARGE_TIME_REMAINING
        } else next
        sample = sample.next(values)
    }
}
