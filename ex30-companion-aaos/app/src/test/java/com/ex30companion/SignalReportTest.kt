package com.ex30companion

import android.car.Car.PERMISSION_CAR_DRIVING_STATE_3P
import android.car.Car.PERMISSION_POWERTRAIN
import android.car.VehicleIgnitionState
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
        val history = IgnitionHistory()
        val now = LocalTime.of(18, 10, 5)
        fun read(value: Any?, ms: Long) = history.record(value, ms * 1_000_000L, 5_000_000_000L, now)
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

    @Test fun onlyDistinctValidLevelsSurviveTheReturnToPark() {
        for (value in listOf(null, -1, 6, 1f, "1", 0, 2, 2, 0)) SignalObservations.automation(value)
        val report = SignalReport(listOf(automation), CarAccess.GRANTED, 0, SignalObservations.levels())
        assertTrue(report.pages(36).single().contains("LEVEL 0 SEEN 0/2"))
    }

    @Test fun noPermissionStillExportsTheInventoryWithoutReadings() {
        for (access in listOf(CarAccess.MISSING, CarAccess.RESTRICTED, CarAccess.UNGRANTED)) {
            val report = SignalReport(listOf(0x21401111, 0x11400103), access, 1, listOf(0, 2))
            val page = decode(report.pages(35).single())
            assertTrue(page.contains("API 35 DRIVING PERMISSION $access LEVEL - SEEN - DROP "))
            assertTrue(page.endsWith("COUNT 2 PAGE 1/1 IDS 11400103 21401111"))
        }
    }

    @Test fun emptyInventoryAndUnavailableReadingsNeverImplyLevelZero() {
        val empty = SignalReport(emptyList(), CarAccess.GRANTED, null, emptyList())
        val page = empty.pages(36).single()
        assertTrue(page.contains("LEVEL - SEEN -"))
        assertTrue(page.contains("COUNT 0 PAGE 1/1"))
        val invalid = SignalReport(listOf(automation), CarAccess.GRANTED, 9, listOf(1))
        assertTrue(invalid.pages(36).single().contains("LEVEL - SEEN 1"))
    }

    @Test fun phoneCanRecoverEveryIdAcrossPages() {
        for (second in listOf(1, 4, 7)) {
            SignalObservations.disconnected(DisplayLink.Paused, Display.STATE_DOZE, LocalTime.of(18, 10, second))
            SignalObservations.connected(Display.STATE_ON, LocalTime.of(18, 10, second + 3, 123_000_000))
        }
        for ((i, state) in listOf(4, 0, 1, 2, 3, 4, 5, 4, 3, 2, 4).withIndex()) {
            SignalObservations.ignition.record(state, i + 1L, i + 1L, LocalTime.of(18, 10, i))
        }
        val ids = (0x21400001..0x21400080).toList() + automation
        val report = SignalReport(ids, CarAccess.GRANTED, 0, (0..5).toList())
        val pages = report.pages(36)
        assertTrue(pages.size > 1)
        val recovered = pages.flatMapIndexed { index, page ->
            val text = decode(page)
            assertEquals(page, text)
            assertTrue(text.contains("DROP PAUSE SCREEN 3 AT 18:10:07.000 RECONNECT 18:10:10.123 SCREEN 2"))
            assertTrue(text.contains("DROP PAUSE SCREEN 3 AT 18:10:01.000 RECONNECT 18:10:04.123 SCREEN 2"))
            assertEquals("18:10:01.000 UNDEFINED/18:10:02.000 LOCK/18:10:03.000 OFF/" +
                "18:10:04.000 ACC/18:10:05.000 ON/18:10:06.000 START/" +
                "18:10:07.000 ON/18:10:08.000 ACC/18:10:09.000 OFF/18:10:10.000 ON",
                text.substringAfter(" IGNITION ").substringBefore(" COUNT "))
            assertTrue(text.contains("COUNT ${ids.size} PAGE ${index + 1}/${pages.size}"))
            text.substringAfter(" IDS ").split(" ").map { it.toInt(16) }
        }
        assertEquals(ids.sorted(), recovered)
    }

    @Test fun supplementalCodesFitTheSmallDisplayAndKeepTheFullSnapshotTogether() {
        val lines = List(16) { "18:45:25.002 REMOVE WARNING com.example.${"a".repeat(67)} C$it" }
        val extras = ReportSections()
        extras.add("Drive checks", lines)
        extras.add("Vehicle access", listOf("TIRES NOT VISIBLE", "LANE CENTERING DENIED"))
        val report = SignalReport(null, CarAccess.MISSING, null, emptyList())
        val pages = report.pages(35, extras.pages)
        assertTrue(pages.first().contains("UNAVAILABLE PAGE 1/"))
        assertTrue(pages.size > 3)
        pages.forEachIndexed { index, page ->
            assertEquals(page, decode(page))
            assertTrue(page.contains("PAGE ${index + 1}/${pages.size}"))
            assertEquals(pages.first().substringBefore(" API"), page.substringBefore(" API"))
        }
        assertEquals(lines, pages.drop(1).dropLast(1).flatMap { it.lines().drop(2) })
    }

    private fun decode(page: String): String {
        val pixels = qrPixels(page, 276)
        val bitmap = BinaryBitmap(HybridBinarizer(RGBLuminanceSource(276, 276, pixels)))
        return QRCodeReader().decode(bitmap).text
    }

    @Test fun returningToTheCarPreservesTheFirstSnapshotOfEachRecentReconnect() {
        SignalObservations.disconnected(DisplayLink.Waiting, Display.STATE_ON, LocalTime.NOON)
        SignalObservations.connected(Display.STATE_ON, LocalTime.of(12, 0, 1))
        SignalObservations.connected(Display.STATE_DOZE, LocalTime.of(12, 0, 2))
        SignalObservations.disconnected(DisplayLink.Paused, Display.STATE_OFF, LocalTime.of(12, 0, 3))
        assertTrue(SignalObservations.details().startsWith("DROP PAUSE SCREEN 1 AT 12:00:03.000 RECONNECT -"))
        SignalObservations.connected(null, LocalTime.of(12, 0, 5))
        SignalObservations.disconnected(DisplayLink.RadioOff, null, LocalTime.of(12, 0, 6))
        SignalObservations.connected(Display.STATE_ON, LocalTime.of(12, 0, 7))
        assertEquals("DROP RADIO SCREEN - AT 12:00:06.000 RECONNECT 12:00:07.000 SCREEN 2 / " +
            "DROP PAUSE SCREEN 1 AT 12:00:03.000 RECONNECT 12:00:05.000 SCREEN - / " +
            "DROP LOST SCREEN 2 AT 12:00:00.000 RECONNECT 12:00:01.000 SCREEN 2",
            SignalObservations.details().substringBefore(" IGNITION "))
        SignalObservations.disconnected(DisplayLink.Paused, Display.STATE_DOZE)
        assertFalse(SignalObservations.details().contains("RECONNECT 12:00:01.000"))
    }
}
