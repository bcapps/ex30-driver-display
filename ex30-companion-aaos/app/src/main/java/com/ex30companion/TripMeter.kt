package com.ex30companion

import android.car.VehicleGear.GEAR_DRIVE
import android.car.VehicleGear.GEAR_PARK
import android.car.VehicleGear.GEAR_REVERSE
import kotlin.math.abs

data class TripSummary(val metres: Double, val seconds: Long, val wattHours: Double?)

/** A trip starts only after we have actually seen Park in this car session. */
internal class TripMeter {
    private var armed = false
    private var drive: Drive? = null
    var summary: TripSummary? = null
        private set

    fun shift(gear: Int?, atNs: Long) {
        if (gear == GEAR_PARK) {
            drive?.let { summary = it.finish(atNs) }
            drive = null
            armed = true
        } else if (gear != null) {
            summary = null
            if (armed && (gear == GEAR_DRIVE || gear == GEAR_REVERSE)) {
                drive = Drive(atNs)
                armed = false
            }
        }
    }

    fun pluggedIn() {
        drive = null
        summary = null
    }

    fun speed(reading: TimedReading) {
        drive?.distance?.add(reading.measuredAtNs, abs(reading.value.toDouble()))
    }

    fun power(reading: TimedReading) {
        // On the EX30 raw power is positive on discharge and negative on regeneration.
        drive?.energy?.add(reading.measuredAtNs, reading.value / 1000.0)
    }

    private class Drive(val startNs: Long) {
        val distance = Integral(startNs)
        val energy = Integral(startNs)

        fun finish(endNs: Long): TripSummary? {
            val metres = distance.total(endNs) ?: return null
            if (metres < 100) return null
            val wh = energy.total(endNs)?.div(3600)?.takeIf { it > 0 }
            return TripSummary(metres, (endNs - startNs) / 1_000_000_000, wh)
        }
    }

    /** Trapezoids between vehicle samples. Never fill an unobserved stretch of the drive. */
    private class Integral(private val startNs: Long) {
        private var lastNs = startNs
        private var previous: Double? = null
        private var sum = 0.0
        private var complete = true

        fun add(atNs: Long, value: Double) {
            val elapsed = atNs - lastNs
            if (elapsed < 0) return
            if (elapsed >= HOLD_NS) complete = false
            previous?.let { sum += (it + value) * 0.5 * elapsed / 1_000_000_000 }
            previous = value
            lastNs = atNs
        }

        // Gear and continuous samples can reach the main thread in either order.
        fun total(endNs: Long): Double? =
            sum.takeIf { complete && endNs > startNs && abs(endNs - lastNs) < HOLD_NS }
    }
}
