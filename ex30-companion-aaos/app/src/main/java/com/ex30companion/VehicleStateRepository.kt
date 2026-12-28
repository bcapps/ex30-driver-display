package com.ex30companion

import android.car.VehiclePropertyIds.EV_BATTERY_INSTANTANEOUS_CHARGE_RATE
import android.car.VehiclePropertyIds.EV_CHARGE_PORT_CONNECTED
import android.car.VehiclePropertyIds.EV_CHARGE_STATE
import android.car.VehiclePropertyIds.EV_CHARGE_TIME_REMAINING
import android.car.VehiclePropertyIds.GEAR_SELECTION
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY
import android.car.hardware.property.EvChargeState.STATE_CHARGING
import android.car.hardware.property.EvChargeState.STATE_UNKNOWN

internal const val HOLD_NS = 5_000_000_000L

/** Vehicle timestamps and elapsedRealtimeNanos share the head unit's monotonic clock. */
data class TimedReading(val value: Float, val measuredAtNs: Long) {
    fun freshAt(nowNs: Long) = nowNs - measuredAtNs in 0 until HOLD_NS
}

/** The main thread publishes immutable samples for the Bluetooth writer. */
class VehicleStateRepository {
    // A gap must neither rewind the stream nor extend the last good reading.
    private val lastMeasured = mutableMapOf<Int, Long>()
    private var trips = TripMeter()

    @Volatile var sample = DisplaySample()
        private set

    fun clear() {
        lastMeasured.clear()
        trips = TripMeter()
        sample = DisplaySample()
    }

    fun updateTimed(id: Int, value: Float?, measuredAtNs: Long, nowNs: Long) {
        if (measuredAtNs !in 1..nowNs || measuredAtNs <= (lastMeasured[id] ?: 0L)) return
        lastMeasured[id] = measuredAtNs
        if (value == null || !value.isFinite()) return
        if ((id == PERF_VEHICLE_SPEED || id == PERF_VEHICLE_SPEED_DISPLAY) && value !in -100f..100f) return
        val reading = TimedReading(value, measuredAtNs)
        if (!reading.freshAt(nowNs)) return
        if (id == PERF_VEHICLE_SPEED) return trips.speed(reading)
        if (id == EV_BATTERY_INSTANTANEOUS_CHARGE_RATE) trips.power(reading)
        update(id, reading)
    }

    fun update(id: Int, raw: Any?, measuredAtNs: Long = 0L) {
        if (id == GEAR_SELECTION && measuredAtNs > 0) {
            if (measuredAtNs <= (lastMeasured[id] ?: 0L)) return
            lastMeasured[id] = measuredAtNs
        }
        val value = if (id == EV_CHARGE_STATE && raw == STATE_UNKNOWN) null else raw
        val old = sample.values
        if (old[id] == value) return
        if (id == GEAR_SELECTION) trips.shift(value as? Int, measuredAtNs)
        if (id == EV_CHARGE_PORT_CONNECTED && value == true) trips.pluggedIn()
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
        sample = sample.next(values, trips.summary)
    }
}
