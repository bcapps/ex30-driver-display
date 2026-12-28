package com.ex30companion

import android.car.VehicleGear.GEAR_DRIVE
import android.car.VehicleGear.GEAR_NEUTRAL
import android.car.VehicleGear.GEAR_PARK
import android.car.VehicleGear.GEAR_REVERSE
import android.car.VehiclePropertyIds.EV_BATTERY_INSTANTANEOUS_CHARGE_RATE
import android.car.VehiclePropertyIds.EV_CHARGE_PORT_CONNECTED
import android.car.VehiclePropertyIds.GEAR_SELECTION
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Test

class TripMeterTest {
    private val car = VehicleStateRepository()
    private val second = 1_000_000_000L

    private fun shift(gear: Int, at: Int) = car.update(GEAR_SELECTION, gear, at * second)

    private fun read(id: Int, value: Float, at: Int) =
        car.updateTimed(id, value, at * second, at * second)

    private fun drive(seconds: Int = 20, sample: (Int) -> Unit) {
        car.clear()
        shift(GEAR_PARK, 1)
        shift(GEAR_DRIVE, 2)
        for (t in 2..2 + seconds) sample(t)
        shift(GEAR_PARK, 2 + seconds)
    }

    @Test fun oneDriveIncludesReverseNeutralStopsAndRecoveredEnergy() {
        shift(GEAR_PARK, 1)
        shift(GEAR_REVERSE, 2)
        for (t in 2..22) {
            if (t == 5) shift(GEAR_NEUTRAL, t)
            if (t == 7) shift(GEAR_DRIVE, t)
            val speed = when {
                t < 5 -> -4f
                t < 7 -> 0f
                else -> 10f
            }
            read(PERF_VEHICLE_SPEED, speed, t)
            read(PERF_VEHICLE_SPEED_DISPLAY, 15f, t)
            read(EV_BATTERY_INSTANTANEOUS_CHARGE_RATE, if (t in 13..17) -3_600_000f else 7_200_000f, t)
        }
        assertNull(car.sample.at(22 * second).trip)
        shift(GEAR_PARK, 22)
        val parked = car.sample.at(22 * second)
        assertEquals(TripSummary(165.0, 20, 25.0), parked.trip)
        assertFalse(PERF_VEHICLE_SPEED in parked.values)
        assertEquals(15f, parked.values[PERF_VEHICLE_SPEED_DISPLAY])
        // A later snapshot or reconnect must not count parked power or lose the result.
        read(EV_BATTERY_INSTANTANEOUS_CHARGE_RATE, 400_000f, 23)
        assertEquals(parked.trip, car.sample.at(90 * second).trip)
        shift(GEAR_DRIVE, 91)
        assertNull(car.sample.at(91 * second).trip)
    }

    @Test fun parkingMovesAreIgnoredAndPluggingInClearsTheSummary() {
        drive(9) { read(PERF_VEHICLE_SPEED, 10f, it) }
        assertNull(car.sample.at(11 * second).trip)
        drive(10) { read(PERF_VEHICLE_SPEED, 10f, it) }
        assertEquals(TripSummary(100.0, 10, null), car.sample.at(12 * second).trip)
        car.update(EV_CHARGE_PORT_CONNECTED, true)
        car.update(EV_CHARGE_PORT_CONNECTED, false)
        assertNull(car.sample.at(13 * second).trip)
    }

    @Test fun wakingMidDriveOrLosingTheVehicleSessionCannotProduceAPartialTrip() {
        shift(GEAR_DRIVE, 1)
        for (t in 1..20) read(PERF_VEHICLE_SPEED, 20f, t)
        shift(GEAR_PARK, 20)
        assertNull(car.sample.at(20 * second).trip)
        drive(40) {
            if (it == 21) car.clear()
            read(PERF_VEHICLE_SPEED, 20f, it)
        }
        assertNull(car.sample.at(42 * second).trip)
    }

    @Test fun incompleteOrNonPositiveNetPowerHidesOnlyEfficiency() {
        for (gap in listOf(true, false)) {
            drive { t ->
                read(PERF_VEHICLE_SPEED, 10f, t)
                if (!gap || t !in 5..8) {
                    read(EV_BATTERY_INSTANTANEOUS_CHARGE_RATE, if (gap) 500_000f else -500_000f, t)
                }
            }
            assertEquals(TripSummary(200.0, 20, null), car.sample.at(22 * second).trip)
        }
    }

    @Test fun missingRawSpeedCannotBeFilledFromDisplaySpeedOrReplayedSamples() {
        for (gap in listOf(2..6, 10..13, 17..22)) {
            drive { t ->
                read(PERF_VEHICLE_SPEED_DISPLAY, 30f, t)
                read(PERF_VEHICLE_SPEED, if (t in gap) Float.NaN else 30f, t)
                read(PERF_VEHICLE_SPEED, 30f, t)
            }
            assertNull(car.sample.at(22 * second).trip)
        }
    }

    @Test fun callbacksAcrossSensorsMayArriveOutOfOrder() {
        drive { t ->
            read(PERF_VEHICLE_SPEED, 10f, t)
            if (t == 22) car.updateTimed(PERF_VEHICLE_SPEED, 0f, 22 * second + 50_000_000L, 23 * second)
        }
        shift(GEAR_REVERSE, 20)
        assertEquals(200.25, car.sample.at(23 * second).trip!!.metres, 0.0001)
    }
}
