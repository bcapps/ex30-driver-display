package com.ex30companion

import android.car.VehicleGear
import android.car.VehiclePropertyIds
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY
import kotlin.math.abs

private const val WALKING_PACE_MPS = 5f / 3.6f

/** Equality describes what the Pi will show, independent of the latest sample time. */
data class DisplayFrame(val values: Map<Int, Any>, val startCue: String?) {
    val hasSpeed get() = PERF_VEHICLE_SPEED_DISPLAY in values
}

class DisplaySample(
    val values: Map<Int, Any> = emptyMap(),
    val startCue: String? = null,
    private val beforeDrive: Boolean = true
) {
    private val speed = values[PERF_VEHICLE_SPEED_DISPLAY] as? DisplaySpeed
    private val frame = DisplayFrame(
        if (speed == null) values else values + (PERF_VEHICLE_SPEED_DISPLAY to speed.mps), startCue
    )

    // Check at send time, even if callbacks have stopped or Bluetooth just reconnected.
    fun at(nowNs: Long): DisplayFrame = if (speed == null || speed.freshAt(nowNs)) frame
        else DisplayFrame(frame.values - PERF_VEHICLE_SPEED_DISPLAY, startCue = null)

    fun next(values: Map<Int, Any>): DisplaySample {
        val gear = values[VehiclePropertyIds.GEAR_SELECTION] as? Int
        val reading = values[PERF_VEHICLE_SPEED_DISPLAY] as? DisplaySpeed
        val moving = reading != null && reading.mps != 0f
        val outOfPark = gear != null && gear != VehicleGear.GEAR_UNKNOWN && gear != VehicleGear.GEAR_PARK
        val before = beforeDrive && !outOfPark && !moving
        val drivingGear = gear == VehicleGear.GEAR_DRIVE || gear == VehicleGear.GEAR_REVERSE
        val cue = when {
            before && gear == VehicleGear.GEAR_PARK && reading?.mps == 0f -> "welcome"
            // An unbroken sequence from welcome through the first low-speed departure.
            startCue != null && drivingGear && reading != null && abs(reading.mps) <= WALKING_PACE_MPS &&
                speed?.freshAt(reading.measuredAtNs) == true -> "ready"
            else -> null
        }
        return DisplaySample(values, cue, before)
    }
}
