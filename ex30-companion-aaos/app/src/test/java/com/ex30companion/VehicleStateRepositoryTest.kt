package com.ex30companion

import android.car.VehicleGear.GEAR_DRIVE
import android.car.VehicleGear.GEAR_PARK
import android.car.VehiclePropertyIds.EV_BATTERY_INSTANTANEOUS_CHARGE_RATE
import android.car.VehiclePropertyIds.EV_CHARGE_PERCENT_LIMIT
import android.car.VehiclePropertyIds.EV_CHARGE_PORT_CONNECTED
import android.car.VehiclePropertyIds.EV_CHARGE_STATE
import android.car.VehiclePropertyIds.EV_CHARGE_TIME_REMAINING
import android.car.VehiclePropertyIds.GEAR_SELECTION
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY
import android.car.hardware.property.EvChargeState.STATE_CHARGING
import android.car.hardware.property.EvChargeState.STATE_ERROR
import android.car.hardware.property.EvChargeState.STATE_FULLY_CHARGED
import android.car.hardware.property.EvChargeState.STATE_NOT_CHARGING
import android.car.hardware.property.EvChargeState.STATE_UNKNOWN
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class VehicleStateRepositoryTest {
    private val repository = VehicleStateRepository()
    private val remaining get() = repository.sample.values[EV_CHARGE_TIME_REMAINING]

    @Test fun wakingRequiresFreshReadingsAndRearmsWelcome() {
        repository.update(GEAR_SELECTION, GEAR_DRIVE)
        repository.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, 0f, 1, 1)
        repository.update(GEAR_SELECTION, GEAR_PARK)
        repository.update(EV_CHARGE_PORT_CONNECTED, true)
        repository.update(EV_CHARGE_PORT_CONNECTED, false)
        assertNull(repository.sample.startCue)

        repository.clear()
        assertEquals(emptyMap<Int, Any>(), repository.sample.at(2).values)
        repository.update(GEAR_SELECTION, GEAR_PARK)
        assertNull(repository.sample.startCue)
        repository.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, 0f, 2, 2)
        assertEquals("welcome", repository.sample.startCue)
    }

    @Test fun onlyNewSpeedSamplesExtendFreshnessEvenWhenCruising() {
        fun frameAt(now: Long) = repository.sample.at(now)
        val second = 1_000_000_000L
        repository.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, 26f, second, second)
        val original = frameAt(second)
        repository.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, 26f, 3 * second, 3 * second)
        repository.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, 5f, 2 * second, 4 * second)
        assertEquals(original, frameAt(5 * second))
        assertEquals(26f, frameAt(5 * second).values[PERF_VEHICLE_SPEED_DISPLAY])
        repository.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, 26f, 3 * second, 5 * second)
        repository.update(EV_CHARGE_PERCENT_LIMIT, 80f)
        assertEquals(26f, frameAt(7 * second).values[PERF_VEHICLE_SPEED_DISPLAY])
        assertNull(frameAt(8 * second).values[PERF_VEHICLE_SPEED_DISPLAY])
        repository.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, -2f, 8 * second, 8 * second)
        assertEquals(WireFieldMapper.Wire("speed_display_aaos", -2f),
            WireFieldMapper.map(PERF_VEHICLE_SPEED_DISPLAY, frameAt(8 * second).values[PERF_VEHICLE_SPEED_DISPLAY]))
        repository.update(PERF_VEHICLE_SPEED_DISPLAY, null)
        assertNull(frameAt(8 * second).values[PERF_VEHICLE_SPEED_DISPLAY])
    }

    @Test fun invalidReadingsCannotReplaceOrExtendTheLastGoodSpeed() {
        for (invalid in listOf(Float.NaN, Float.POSITIVE_INFINITY, 101f, -101f, null)) {
            repository.clear()
            repository.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, 0f, 1, 1)
            repository.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, invalid, 2, 2)
            assertEquals(0f, repository.sample.at(4_000_000_000L).values[PERF_VEHICLE_SPEED_DISPLAY])
            assertNull(repository.sample.at(5_000_000_001L).values[PERF_VEHICLE_SPEED_DISPLAY])
        }
        for (timestamp in listOf(0L, -1L, 1L, 7_000_000_000L)) {
            repository.clear()
            repository.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, 10f, timestamp, 6_000_000_000L)
            assertNull(repository.sample.values[PERF_VEHICLE_SPEED_DISPLAY])
        }
    }

    @Test fun unavailableReadingKeepsItsTimestampUntilTheSubscriptionResets() {
        for (id in listOf(PERF_VEHICLE_SPEED_DISPLAY, EV_BATTERY_INSTANTANEOUS_CHARGE_RATE)) {
            repository.updateTimed(id, 24f, 10, 10)
            repository.updateTimed(id, null, 12, 12)
            repository.updateTimed(id, 16f, 11, 13)
            repository.updateTimed(id, 10f, 12, 13)
            assertEquals(24f, repository.sample.at(13).values[id])
            repository.updateTimed(id, 25f, 14, 14)
            assertEquals(25f, repository.sample.at(14).values[id])
            repository.clear()
            repository.updateTimed(id, 8f, 10, 15)
            assertEquals(8f, repository.sample.at(15).values[id])
        }
    }

    @Test fun powerAndSpeedExpireIndependentlyEvenWhenTheWriterKeepsSending() {
        val power = EV_BATTERY_INSTANTANEOUS_CHARGE_RATE
        val second = 1_000_000_000L
        repository.update(GEAR_SELECTION, GEAR_PARK)
        repository.updateTimed(power, -18_000_000f, second, second)
        repository.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, 0f, 3 * second, 3 * second)
        val first = repository.sample.at(3 * second)
        assertEquals(WireFieldMapper.Wire("battery_power_mw", 18_000_000f), WireFieldMapper.map(power, first.values[power]))
        repository.updateTimed(power, null, 4 * second, 4 * second)
        assertEquals(first, repository.sample.at(5 * second))
        val expired = repository.sample.at(6 * second)
        assertNull(expired.values[power])
        assertEquals("welcome", expired.startCue)
        assertEquals(0f, expired.values[PERF_VEHICLE_SPEED_DISPLAY])

        repository.updateTimed(power, -18_000_000f, 6 * second, 6 * second)
        assertEquals(first, repository.sample.at(6 * second))
        repository.updateTimed(power, -18_000_000f, 8 * second, 8 * second)
        val charging = repository.sample.at(12 * second)
        assertEquals(-18_000_000f, charging.values[power])
        assertNull(charging.values[PERF_VEHICLE_SPEED_DISPLAY])
        assertNull(charging.startCue)
        repository.updateTimed(power, 0f, 8 * second, 12 * second)
        assertEquals(mapOf(GEAR_SELECTION to GEAR_PARK), repository.sample.at(13 * second).values)
    }

    @Test fun interruptedChargeWithCableAttachedRequiresANewEstimate() {
        repository.update(EV_CHARGE_PORT_CONNECTED, true)
        for (state in listOf(STATE_NOT_CHARGING, STATE_FULLY_CHARGED, STATE_ERROR, null)) {
            repository.update(EV_CHARGE_STATE, STATE_CHARGING)
            repository.update(EV_CHARGE_TIME_REMAINING, 75)
            assertEquals(75, remaining)
            repository.update(EV_CHARGE_STATE, state)
            if (state != null) repository.update(EV_CHARGE_TIME_REMAINING, 74)
            repository.update(EV_CHARGE_STATE, STATE_CHARGING)
            assertNull(remaining)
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
        repository.update(EV_CHARGE_STATE, STATE_UNKNOWN)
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
