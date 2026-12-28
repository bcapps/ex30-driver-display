package com.ex30companion

import android.car.Car
import android.car.VehiclePropertyIds.EV_BRAKE_REGENERATION_LEVEL
import android.car.VehiclePropertyIds.EV_REGENERATIVE_BRAKING_STATE
import android.car.VehiclePropertyIds.PERF_ODOMETER
import android.car.VehiclePropertyIds.TURN_SIGNAL_LIGHT_STATE
import com.ex30companion.OnePedalDrive.Reading
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class OptionalInstrumentsTest {
    @Test fun previousSettingNeverFlashesBeforeTheConfirmedChange() = runBlocking {
        val id = EV_REGENERATIVE_BRAKING_STATE
        val sent = mutableListOf<Any?>()
        for ((previous, current) in listOf(1, 2, 3, 1).zipWithNext()) {
            coroutineScope {
                val opd = OnePedalDrive(this) { key, value -> sent.add(WireFieldMapper.map(key, value)?.value) }
                opd.changed(id, Reading(previous, 10)) { error("Superseded") }
                opd.changed(id, Reading(previous, 12)) { Reading(current, 13) }
                opd.changed(id, Reading(previous, 11)) { error("Late callback") }
            }
        }
        assertEquals(listOf("low", "high", "off"), sent)
    }

    @Test fun anOlderReadCannotRewindTheSettingAndSleepCancelsPendingChanges() = runBlocking {
        val id = EV_BRAKE_REGENERATION_LEVEL
        val sent = mutableListOf<Int?>()
        coroutineScope {
            val opd = OnePedalDrive(this) { _, value -> sent.add(value) }
            opd.changed(id, Reading(2, 10)) { error("Asleep") }
            opd.clear()
            opd.changed(id, Reading(1, 3)) { Reading(0, 2) }
        }
        assertEquals(listOf(1), sent)
    }

    @Test fun onePedalDriveMapsOnlyKnownSettings() {
        assertEquals(Car.PERMISSION_POWERTRAIN, PropertyCatalog.permissions[EV_BRAKE_REGENERATION_LEVEL])
        assertEquals(Car.PERMISSION_ENERGY, PropertyCatalog.permissions[EV_REGENERATIVE_BRAKING_STATE])
        for ((level, name) in listOf("off", "low", "high").withIndex()) {
            val wire = WireFieldMapper.Wire("one_pedal_drive", name)
            assertEquals(wire, WireFieldMapper.map(EV_BRAKE_REGENERATION_LEVEL, level))
            assertEquals(wire, WireFieldMapper.map(EV_REGENERATIVE_BRAKING_STATE, level + 1))
        }
        assertNull(WireFieldMapper.map(EV_REGENERATIVE_BRAKING_STATE, 0))
        assertNull(WireFieldMapper.map(EV_BRAKE_REGENERATION_LEVEL, 3))
        for (invalid in listOf(null, -1, 4, 1f, true)) {
            assertNull(WireFieldMapper.map(EV_BRAKE_REGENERATION_LEVEL, invalid))
            assertNull(WireFieldMapper.map(EV_REGENERATIVE_BRAKING_STATE, invalid))
        }
    }

    @Test fun lampReportsPreserveBothBitsAndTheOffPulse() {
        assertEquals(Car.PERMISSION_READ_EXTERIOR_LIGHTS, PropertyCatalog.permissions[TURN_SIGNAL_LIGHT_STATE])
        for (mask in listOf(1, 0, 2, 0, 3, 0)) {
            assertEquals(WireFieldMapper.Wire("turn_signal_lights", mask), WireFieldMapper.map(TURN_SIGNAL_LIGHT_STATE, mask))
        }
        for (invalid in listOf(null, -1, 4, 5, 1f, true)) {
            assertNull(WireFieldMapper.map(TURN_SIGNAL_LIGHT_STATE, invalid))
        }
    }

    @Test fun odometerReportsVehicleKilometresInWireMetresIncludingZero() {
        assertEquals(Car.PERMISSION_MILEAGE_3P, PropertyCatalog.permissions[PERF_ODOMETER])
        assertEquals(WireFieldMapper.Wire("odometer_m", 0.0), WireFieldMapper.map(PERF_ODOMETER, 0f))
        assertEquals(WireFieldMapper.Wire("odometer_m", 1_897_750.0), WireFieldMapper.map(PERF_ODOMETER, 1897.75f))
        for (invalid in listOf(null, -1f, Float.NaN, Float.POSITIVE_INFINITY, "1897", true)) {
            assertNull(WireFieldMapper.map(PERF_ODOMETER, invalid))
        }
    }
}
