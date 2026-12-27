package com.ex30companion

import android.car.VehicleGear.GEAR_DRIVE
import android.car.VehicleGear.GEAR_PARK
import android.car.VehiclePropertyIds.EV_CHARGE_PERCENT_LIMIT
import android.car.VehiclePropertyIds.EV_CHARGE_PORT_CONNECTED
import android.car.VehiclePropertyIds.EV_CHARGE_STATE
import android.car.VehiclePropertyIds.EV_CHARGE_TIME_REMAINING
import android.car.VehiclePropertyIds.GEAR_SELECTION
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY
import android.car.hardware.property.EvChargeState.STATE_CHARGING
import android.car.hardware.property.EvChargeState.STATE_NOT_CHARGING
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class VehicleStateRepositoryTest {
    private val repository = VehicleStateRepository()
    private val remaining get() = repository.sample.values[EV_CHARGE_TIME_REMAINING]

    @Test fun wakingRequiresFreshReadingsAndRearmsWelcome() {
        repository.update(GEAR_SELECTION, GEAR_DRIVE)
        repository.updateSpeed(0f, 1, 1)
        repository.update(GEAR_SELECTION, GEAR_PARK)
        repository.update(EV_CHARGE_PORT_CONNECTED, true)
        repository.update(EV_CHARGE_PORT_CONNECTED, false)
        assertNull(repository.sample.startCue)

        repository.clear()
        assertEquals(emptyMap<Int, Any>(), repository.sample.at(2).values)
        repository.update(GEAR_SELECTION, GEAR_PARK)
        assertNull(repository.sample.startCue)
        repository.updateSpeed(0f, 2, 2)
        assertEquals("welcome", repository.sample.startCue)
    }

    @Test fun onlyNewSpeedSamplesExtendFreshnessEvenWhenCruising() {
        fun frameAt(now: Long) = repository.sample.at(now)
        val second = 1_000_000_000L
        repository.updateSpeed(26f, second, second)
        val original = frameAt(second)
        repository.updateSpeed(26f, 3 * second, 3 * second)
        repository.updateSpeed(5f, 2 * second, 4 * second)
        assertEquals(original, frameAt(5 * second))
        assertEquals(26f, frameAt(5 * second).values[PERF_VEHICLE_SPEED_DISPLAY])
        repository.updateSpeed(26f, 3 * second, 5 * second)
        repository.update(EV_CHARGE_PERCENT_LIMIT, 80f)
        assertNull(frameAt(6 * second).values[PERF_VEHICLE_SPEED_DISPLAY])
        repository.updateSpeed(-2f, 6 * second, 6 * second)
        assertEquals(WireFieldMapper.Wire("speed_display_aaos", -2f),
            WireFieldMapper.map(PERF_VEHICLE_SPEED_DISPLAY, frameAt(6 * second).values[PERF_VEHICLE_SPEED_DISPLAY]))
        repository.update(PERF_VEHICLE_SPEED_DISPLAY, null)
        assertNull(frameAt(6 * second).values[PERF_VEHICLE_SPEED_DISPLAY])
    }

    @Test fun invalidOrAlreadyExpiredSpeedIsUnavailable() {
        for (invalid in listOf(Float.NaN, Float.POSITIVE_INFINITY, 101f, -101f, null)) {
            repository.updateSpeed(0f, 1, 1)
            repository.updateSpeed(invalid, 2, 2)
            assertNull(repository.sample.values[PERF_VEHICLE_SPEED_DISPLAY])
        }
        for (timestamp in listOf(0L, -1L, 1L, 5_000_000_000L)) {
            repository.updateSpeed(10f, timestamp, 4_000_000_000L)
            assertNull(repository.sample.values[PERF_VEHICLE_SPEED_DISPLAY])
        }
    }

    @Test fun unplugClearsTheEstimateAndIgnoresLateUpdates() {
        repository.update(EV_CHARGE_PORT_CONNECTED, true)
        repository.update(EV_CHARGE_TIME_REMAINING, 508)
        repository.update(EV_CHARGE_PERCENT_LIMIT, 80f)
        assertEquals(WireFieldMapper.Wire("charge_minutes_remaining", 508),
            WireFieldMapper.map(EV_CHARGE_TIME_REMAINING, remaining))

        repository.update(EV_CHARGE_PORT_CONNECTED, false)
        assertNull(remaining)
        repository.update(EV_CHARGE_TIME_REMAINING, 507)
        repository.update(EV_CHARGE_PORT_CONNECTED, true)
        assertNull(remaining)
        assertEquals(80f, repository.sample.values[EV_CHARGE_PERCENT_LIMIT])

        repository.update(EV_CHARGE_TIME_REMAINING, 75)
        assertEquals(75, remaining)
    }

    @Test fun anEarlyEstimateSurvivesInitialDiscoveryAndClearsWhenThePortReadingIsLost() {
        repository.update(EV_CHARGE_TIME_REMAINING, 900)
        repository.update(EV_CHARGE_PORT_CONNECTED, null)
        repository.update(EV_CHARGE_PORT_CONNECTED, true)
        assertEquals(900, remaining)

        repository.update(EV_CHARGE_PORT_CONNECTED, null)
        repository.update(EV_CHARGE_PORT_CONNECTED, true)
        assertNull(remaining)
    }

    @Test fun chargeStateAloneCanStartAndEndASession() {
        repository.update(EV_CHARGE_STATE, STATE_CHARGING)
        repository.update(EV_CHARGE_TIME_REMAINING, 900)
        assertEquals(900, remaining)

        repository.update(EV_CHARGE_STATE, STATE_NOT_CHARGING)
        repository.update(EV_CHARGE_TIME_REMAINING, 800)
        repository.update(EV_CHARGE_STATE, STATE_CHARGING)
        assertNull(remaining)
        repository.update(EV_CHARGE_TIME_REMAINING, 600)
        assertEquals(600, remaining)

        repository.update(EV_CHARGE_STATE, null)
        assertNull(remaining)
    }

    @Test fun invalidEstimatesClearAndZeroIsAValidReading() {
        repository.update(EV_CHARGE_PORT_CONNECTED, true)
        for (invalid in listOf(null, -1, 30f)) {
            repository.update(EV_CHARGE_TIME_REMAINING, 60)
            repository.update(EV_CHARGE_TIME_REMAINING, invalid)
            assertNull(remaining)
        }
        repository.update(EV_CHARGE_PORT_CONNECTED, false)
        repository.update(EV_CHARGE_TIME_REMAINING, 0)
        assertEquals(0, remaining)
    }
}
