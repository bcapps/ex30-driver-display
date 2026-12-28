package com.ex30companion

import android.car.VehicleGear
import android.car.VehiclePropertyIds
import android.car.VehiclePropertyIds.EV_BATTERY_INSTANTANEOUS_CHARGE_RATE
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY
import kotlin.math.abs

private const val WALKING_PACE_MPS = 5f / 3.6f

/** Equality describes what the Pi will show, independent of the latest sample time. */
data class DisplayFrame(val values: Map<Int, Any>, val startCue: String?, val trip: TripSummary?) {
    val hasSpeed get() = PERF_VEHICLE_SPEED_DISPLAY in values
}

class DisplaySample(
    val values: Map<Int, Any> = emptyMap(),
    val startCue: String? = null,
    private val beforeDrive: Boolean = true,
    trip: TripSummary? = null
) {
    private val speed = values[PERF_VEHICLE_SPEED_DISPLAY] as? TimedReading
    private val power = values[EV_BATTERY_INSTANTANEOUS_CHARGE_RATE] as? TimedReading
    private val frame = DisplayFrame(values.mapValues { (_, v) -> if (v is TimedReading) v.value else v }, startCue, trip)

    // Check at send time, even if callbacks have stopped or Bluetooth just reconnected.
    fun at(nowNs: Long): DisplayFrame {
        val staleSpeed = speed?.freshAt(nowNs) == false
        val stalePower = power?.freshAt(nowNs) == false
        if (!staleSpeed && !stalePower) return frame
        var fresh = frame.values
        if (staleSpeed) fresh = fresh - PERF_VEHICLE_SPEED_DISPLAY
        if (stalePower) fresh = fresh - EV_BATTERY_INSTANTANEOUS_CHARGE_RATE
        return frame.copy(values = fresh, startCue = if (staleSpeed) null else startCue)
    }

    fun next(values: Map<Int, Any>, trip: TripSummary? = null): DisplaySample {
        val gear = values[VehiclePropertyIds.GEAR_SELECTION] as? Int
        val reading = values[PERF_VEHICLE_SPEED_DISPLAY] as? TimedReading
        val moving = reading != null && reading.value != 0f
        val outOfPark = gear != null && gear != VehicleGear.GEAR_UNKNOWN && gear != VehicleGear.GEAR_PARK
        val before = beforeDrive && !outOfPark && !moving
        val drivingGear = gear == VehicleGear.GEAR_DRIVE || gear == VehicleGear.GEAR_REVERSE
        val cue = when {
            before && gear == VehicleGear.GEAR_PARK && reading?.value == 0f -> "welcome"
            // An unbroken sequence from welcome through the first low-speed departure.
            startCue != null && drivingGear && reading != null && abs(reading.value) <= WALKING_PACE_MPS &&
                speed?.freshAt(reading.measuredAtNs) == true -> "ready"
            else -> null
        }
        return DisplaySample(values, cue, before, trip)
    }
}
