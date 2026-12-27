package com.ex30companion

import android.car.VehicleGear.GEAR_PARK
import android.car.VehicleIgnitionState.ACC
import android.car.VehicleIgnitionState.ON
import android.car.VehiclePropertyIds.EV_CHARGE_PORT_CONNECTED
import android.car.VehiclePropertyIds.EV_CHARGE_STATE
import android.car.VehiclePropertyIds.GEAR_SELECTION
import android.car.VehiclePropertyIds.IGNITION_STATE
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY
import android.car.hardware.property.EvChargeState.STATE_CHARGING
import kotlinx.coroutines.delay
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ParkedModeMonitorTest {
    private val charging = mapOf(
        IGNITION_STATE to ACC, GEAR_SELECTION to GEAR_PARK, PERF_VEHICLE_SPEED_DISPLAY to DisplaySpeed(0f, 1),
        EV_CHARGE_PORT_CONNECTED to true, EV_CHARGE_STATE to STATE_CHARGING
    )
    private val unplugged = charging + (EV_CHARGE_PORT_CONNECTED to false)

    @Test fun screenOffPausesEvenWhenPluggedInAndCancelsAnUnplugDelay() = runTest {
        val monitor = ParkedModeMonitor(this)
        monitor.update(charging, screenOn = false)
        assertTrue(monitor.state.value)
        monitor.update(unplugged, screenOn = false)
        monitor.update(charging + (IGNITION_STATE to ON), screenOn = false)
        assertTrue(monitor.state.value)
        monitor.update(charging, screenOn = true)
        assertFalse(monitor.state.value)
        monitor.update(unplugged, screenOn = true)
        monitor.update(unplugged, screenOn = false)
        assertTrue(monitor.state.value)
        monitor.update(charging, screenOn = true)
        delay(11_000)
        assertFalse(monitor.state.value)
    }

    @Test fun unplugBeforeWakeKeepsTheLinkThroughTheWelcomeScreen() = runTest {
        val monitor = ParkedModeMonitor(this)
        monitor.update(charging, screenOn = true)
        monitor.update(unplugged, screenOn = true)
        assertFalse(monitor.sample.pluggedIn)
        assertFalse(monitor.state.value)
        delay(2_000)
        monitor.update(unplugged, screenOn = true)
        assertFalse(monitor.state.value)
        monitor.update(unplugged + (IGNITION_STATE to ON), screenOn = true)
        assertEquals("welcome", monitor.sample.startCue)
        delay(10_000)
        assertFalse(monitor.state.value)

        monitor.update(unplugged, screenOn = true)
        assertTrue(monitor.state.value)
    }

    @Test fun unplugWithoutWakeParksEvenIfMoreSamplesArrive() = runTest {
        val monitor = ParkedModeMonitor(this)
        monitor.update(charging, screenOn = true)
        monitor.update(unplugged, screenOn = true)
        delay(9_000)
        monitor.update(unplugged - EV_CHARGE_STATE, screenOn = true)
        assertFalse(monitor.state.value)
        delay(1_001)
        assertTrue(monitor.state.value)
        monitor.update(unplugged + (IGNITION_STATE to ON), screenOn = true)
        assertFalse(monitor.state.value)
    }

    @Test fun pluggingBackInCancelsSleepEvenWithOnlyChargeStateAvailable() = runTest {
        val monitor = ParkedModeMonitor(this)
        monitor.update(charging, screenOn = true)
        monitor.update(unplugged, screenOn = true)
        monitor.update(charging - EV_CHARGE_PORT_CONNECTED, screenOn = true)
        delay(11_000)
        assertFalse(monitor.state.value)
    }
}
