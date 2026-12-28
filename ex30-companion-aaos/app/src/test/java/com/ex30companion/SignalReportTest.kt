package com.ex30companion

import android.car.Car.PERMISSION_CAR_DRIVING_STATE_3P
import android.car.Car.PERMISSION_POWERTRAIN
import android.car.VehicleIgnitionState
import android.car.VehiclePropertyIds.EV_BRAKE_REGENERATION_LEVEL
import android.car.VehiclePropertyIds.EV_REGENERATIVE_BRAKING_STATE
import android.car.VehiclePropertyIds.IGNITION_STATE
import android.car.VehiclePropertyIds.VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL
import android.view.Display
import com.google.zxing.BinaryBitmap
import com.google.zxing.RGBLuminanceSource
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.qrcode.QRCodeReader
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalTime

class SignalReportTest {
    private val automation = VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL

    @Test fun drivingStateIsSeparateFromPairingAndBluetoothData() {
        assertEquals(PERMISSION_CAR_DRIVING_STATE_3P, PropertyCatalog.permissions[automation])
        assertTrue(PERMISSION_CAR_DRIVING_STATE_3P in PropertyCatalog.runtimePermissions)
        assertFalse(PERMISSION_CAR_DRIVING_STATE_3P in PropertyCatalog.pairingPermissions)
        assertNull(WireFieldMapper.map(automation, 2))
    }

    @Test fun ignitionUsesTheExistingPermissionAndStaysOffBluetooth() {
        assertEquals(PERMISSION_POWERTRAIN, PropertyCatalog.permissions[IGNITION_STATE])
        assertFalse(PERMISSION_POWERTRAIN in PropertyCatalog.runtimePermissions)
        assertNull(WireFieldMapper.map(IGNITION_STATE, VehicleIgnitionState.ON))
    }

    @Test fun ignitionUsesEventTimeAndIgnoresInvalidOrReplayedReadings() {
        val history = SignalHistory()
        val now = LocalTime.of(18, 10, 5)
        fun read(value: Any?, ms: Long) = history.record(ignitionName(value), ms * 1_000_000L, 5_000_000_000L, now)
        for (value in listOf(null, -1, 6, 1f, "1")) read(value, 5000)
        read(VehicleIgnitionState.ON, 0)
        read(VehicleIgnitionState.ON, 6000)
        assertEquals("-", history.summary())
        read(VehicleIgnitionState.ON, 1000)
        read(VehicleIgnitionState.ON, 2000)
        read(VehicleIgnitionState.OFF, 1500)
        read(VehicleIgnitionState.ACC, 3123)
        read(VehicleIgnitionState.ON, 5000)
        assertEquals("18:10:01.000 ON/18:10:03.123 ACC/18:10:05.000 ON", history.summary())
    }

    @Test fun pedalAgeUsesTheCarsTimestampAtEachQuery() {
        val now = LocalTime.of(11, 24, 5)
        val id = EV_REGENERATIVE_BRAKING_STATE
        val cached = OnePedalDrive.Reading(2, 1_500_000_000L)
        assertEquals("11:24:05.000 STATE 2 AGE 3500MS", pedalSnapshot(id, cached, 5_000_000_000L, now))
        assertEquals("11:24:07.000 STATE 2 AGE 5500MS", pedalSnapshot(id, cached, 7_000_000_000L, now.plusSeconds(2)))
        assertEquals("11:24:05.000 STATE - AGE -", pedalSnapshot(id, null, 5_000_000_000L, now))
        for (time in listOf(0L, 6_000_000_000L)) {
            val reading = OnePedalDrive.Reading(0, time)
            assertEquals("11:24:05.000 LEVEL 0 AGE -", pedalSnapshot(EV_BRAKE_REGENERATION_LEVEL, reading, 5_000_000_000L, now))
        }
    }

    @Test fun oneEx30CodeKeepsTenRapidChangesAlongsideAnIndependentReading() {
        val now = LocalTime.of(11, 24, 5)
        val id = EV_REGENERATIVE_BRAKING_STATE
        for (i in 0..10) {
            val event = OnePedalDrive.Reading(i % 3 + 1, (i + 1) * 10_000_000L)
            SignalObservations.pedalEvent(id, event, 110_000_000L, now)
        }
        val fresh = pedalSnapshot(id, OnePedalDrive.Reading(3, 100_000_000L), 110_000_000L, now)
        val ids = (0x11400001..0x11400026).toList() + id
        val report = SignalReport(ids, DrivingAccess.MISSING, null, emptyList(), fresh)
        val text = decode(report.pages(35).single())
        val changes = text.substringAfter(" CHANGES ").substringBefore(" NOW ").split("/")
        assertEquals(10, changes.size)
        assertEquals("11:24:04.910 STATE 2", changes.first())
        assertEquals("11:24:05.000 STATE 2", changes.last())
        assertTrue(text.contains("NOW 11:24:05.000 STATE 3 AGE 10MS"))
        assertTrue(text.contains("COUNT 39 PAGE 1/1"))
    }

    @Test fun onlyDistinctValidLevelsSurviveTheReturnToPark() {
        for (value in listOf(null, -1, 6, 1f, "1", 0, 2, 2, 0)) SignalObservations.automation(value)
        val report = SignalReport(listOf(automation), DrivingAccess.GRANTED, 0, SignalObservations.levels())
        assertEquals(listOf(0, 2), report.seen)
        assertTrue(report.pages(36).single().contains("LEVEL 0 SEEN 0/2"))
    }

    @Test fun noPermissionStillExportsTheInventoryWithoutReadings() {
        for (access in listOf(DrivingAccess.MISSING, DrivingAccess.RESTRICTED, DrivingAccess.UNGRANTED)) {
            val report = SignalReport(listOf(0x21401111, 0x11400103), access, 1, listOf(0, 2))
            assertEquals(1, report.vendorCount)
            val page = report.pages(35).single()
            assertTrue(page.contains("API 35 DRIVING PERMISSION $access LEVEL - SEEN -"))
            assertTrue(page.endsWith("COUNT 2 PAGE 1/1 IDS 11400103 21401111"))
        }
    }

    @Test fun emptyInventoryAndUnavailableReadingsNeverImplyLevelZero() {
        val empty = SignalReport(emptyList(), DrivingAccess.GRANTED, null, emptyList())
        val page = empty.pages(36).single()
        assertTrue(page.contains("LEVEL - SEEN -"))
        assertTrue(page.contains("COUNT 0 PAGE 1/1"))
        val invalid = SignalReport(listOf(automation), DrivingAccess.GRANTED, 9, listOf(1))
        assertTrue(invalid.pages(36).single().contains("LEVEL - SEEN 1"))
    }

    @Test fun phoneCanRecoverEveryIdAcrossPages() {
        SignalObservations.pedalResult(EV_REGENERATIVE_BRAKING_STATE, 2, 3, 3)
        SignalObservations.disconnected(DisplayLink.Waiting, Display.STATE_ON, LocalTime.of(18, 10, 7))
        SignalObservations.connected(LocalTime.of(18, 10, 10, 123_000_000))
        for ((i, state) in listOf(4, 0, 1, 2, 3, 4, 5, 4, 3, 2, 4).withIndex()) {
            SignalObservations.ignition.record(ignitionName(state), i + 1L, i + 1L, LocalTime.of(18, 10, i))
        }
        val ids = (0x21400001..0x21400080).toList() + automation
        val report = SignalReport(ids, DrivingAccess.GRANTED, 0, (0..5).toList())
        val pages = report.pages(36)
        assertTrue(pages.size > 1)
        val recovered = pages.flatMapIndexed { index, page ->
            val text = decode(page)
            assertEquals(page, text)
            assertTrue(text.contains("OPD STATE 2/3/3"))
            assertTrue(text.contains("DROP LOST SCREEN 2 AT 18:10:07.000 RECONNECT 18:10:10.123"))
            assertEquals("18:10:01.000 UNDEFINED/18:10:02.000 LOCK/18:10:03.000 OFF/" +
                "18:10:04.000 ACC/18:10:05.000 ON/18:10:06.000 START/" +
                "18:10:07.000 ON/18:10:08.000 ACC/18:10:09.000 OFF/18:10:10.000 ON",
                text.substringAfter(" IGNITION ").substringBefore(" COUNT "))
            assertTrue(text.contains("COUNT ${ids.size} PAGE ${index + 1}/${pages.size}"))
            text.substringAfter(" IDS ").split(" ").map { it.toInt(16) }
        }
        assertEquals(ids.sorted(), recovered)
    }

    private fun decode(page: String): String {
        val pixels = qrPixels(page, 276)
        val bitmap = BinaryBitmap(HybridBinarizer(RGBLuminanceSource(276, 276, pixels)))
        return QRCodeReader().decode(bitmap).text
    }

    @Test fun eachDropKeepsOnlyItsFirstSuccessfulReconnect() {
        fun details() = SignalObservations.details("-")
        SignalObservations.disconnected(DisplayLink.Waiting, Display.STATE_ON)
        SignalObservations.connected(LocalTime.of(12, 0, 1))
        SignalObservations.connected(LocalTime.of(12, 0, 2))
        assertTrue(details().contains("RECONNECT 12:00:01.000"))
        SignalObservations.disconnected(DisplayLink.Paused, Display.STATE_OFF)
        assertTrue(details().contains("DROP PAUSE SCREEN 1"))
        assertTrue(details().contains("RECONNECT -"))
        SignalObservations.connected(LocalTime.of(12, 0, 5))
        assertTrue(details().contains("RECONNECT 12:00:05.000"))
    }
}
