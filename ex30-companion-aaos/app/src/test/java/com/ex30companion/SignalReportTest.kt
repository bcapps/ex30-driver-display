package com.ex30companion

import android.car.Car.PERMISSION_CAR_DRIVING_STATE_3P
import android.car.VehiclePropertyIds.VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL
import com.google.zxing.BinaryBitmap
import com.google.zxing.RGBLuminanceSource
import com.google.zxing.common.HybridBinarizer
import com.google.zxing.qrcode.QRCodeReader
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SignalReportTest {
    private val automation = VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL

    @Test fun drivingStateIsSeparateFromPairingAndBluetoothData() {
        assertEquals(PERMISSION_CAR_DRIVING_STATE_3P, PropertyCatalog.permissions[automation])
        assertTrue(PERMISSION_CAR_DRIVING_STATE_3P in PropertyCatalog.runtimePermissions)
        assertFalse(PERMISSION_CAR_DRIVING_STATE_3P in PropertyCatalog.pairingPermissions)
        assertNull(WireFieldMapper.map(automation, 2))
    }

    @Test fun onlyDistinctValidLevelsSurviveTheReturnToPark() {
        for (value in listOf(null, -1, 6, 1f, "1", 0, 2, 2, 0)) AutomationLevels.observe(value)
        val report = SignalReport(listOf(automation), DrivingAccess.GRANTED, 0, AutomationLevels.snapshot())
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
        assertTrue(empty.pages(36).single().contains("LEVEL - SEEN - COUNT 0 PAGE 1/1"))
        val invalid = SignalReport(listOf(automation), DrivingAccess.GRANTED, 9, listOf(1))
        assertTrue(invalid.pages(36).single().contains("LEVEL - SEEN 1"))
    }

    @Test fun phoneCanRecoverEveryIdAcrossPages() {
        val ids = (0x21400001..0x21400080).toList() + automation
        val report = SignalReport(ids, DrivingAccess.GRANTED, 0, (0..5).toList())
        val pages = report.pages(36)
        assertTrue(pages.size > 1)
        val recovered = pages.flatMapIndexed { index, page ->
            val pixels = qrPixels(page, 276)
            val bitmap = BinaryBitmap(HybridBinarizer(RGBLuminanceSource(276, 276, pixels)))
            val text = QRCodeReader().decode(bitmap).text
            assertEquals(page, text)
            assertTrue(text.contains("COUNT ${ids.size} PAGE ${index + 1}/${pages.size}"))
            text.substringAfter(" IDS ").split(" ").map { it.toInt(16) }
        }
        assertEquals(ids.sorted(), recovered)
    }
}
