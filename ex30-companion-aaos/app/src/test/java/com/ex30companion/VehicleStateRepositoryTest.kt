package com.ex30companion

import android.car.VehiclePropertyIds.EV_CHARGE_PERCENT_LIMIT
import android.car.VehiclePropertyIds.EV_CHARGE_PORT_CONNECTED
import android.car.VehiclePropertyIds.EV_CHARGE_STATE
import android.car.VehiclePropertyIds.EV_CHARGE_TIME_REMAINING
import android.car.hardware.property.EvChargeState.STATE_CHARGING
import android.car.hardware.property.EvChargeState.STATE_NOT_CHARGING
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class VehicleStateRepositoryTest {
    private val repository = VehicleStateRepository
    private val remaining get() = repository.state.value[EV_CHARGE_TIME_REMAINING]

    @After fun clear() = repository.clear()

    @Test fun unplugClearsTheEstimateAndIgnoresLateUpdates() {
        repository.update(EV_CHARGE_PORT_CONNECTED, true)
        repository.update(EV_CHARGE_TIME_REMAINING, 3600)
        repository.update(EV_CHARGE_PERCENT_LIMIT, 80f)
        assertEquals(3600, remaining)

        repository.update(EV_CHARGE_PORT_CONNECTED, false)
        assertNull(remaining)
        repository.update(EV_CHARGE_TIME_REMAINING, 3500)
        repository.update(EV_CHARGE_PORT_CONNECTED, true)
        assertNull(remaining)
        assertEquals(80f, repository.state.value[EV_CHARGE_PERCENT_LIMIT])

        repository.update(EV_CHARGE_TIME_REMAINING, 1200)
        assertEquals(1200, remaining)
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
