package com.ex30companion

import android.car.VehicleGear.GEAR_DRIVE
import android.car.VehicleGear.GEAR_PARK
import android.car.VehiclePropertyIds.GEAR_SELECTION
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.util.Base64
import org.junit.Assert.*
import org.junit.Test

class DashboardUpdateTest {
    private val bytes = ByteArray(3300) { it.toByte() }.apply {
        ByteBuffer.wrap(this).putInt(0x45584431).putInt(7).putInt(size)
    }
    private val hash = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
    private val session = DashboardUpdate.from(bytes)!!
    private val phase get() = session.status.value.phase

    private fun receive(kind: String, active: Int = 0, saved: Int = 0, offset: Int = -1,
                        digest: String = "", now: Long = 0) =
        session.reply(kind, active, saved, offset, digest, now)

    private fun start() {
        assertEquals("slots", session.next(false, 0)!!["update"])
        receive("info")
        assertNull(session.next(false, 10))
        assertEquals(DashboardUpdate.Phase.ParkRequired, phase)
    }

    private fun sendAll() {
        start()
        val parts = mutableListOf<Byte>()
        for (offset in listOf(0, 1536, 3072)) {
            val block = session.next(true, 30)!!
            assertEquals("part", block["update"])
            assertEquals(offset, block["offset"])
            parts.addAll(Base64.getDecoder().decode(block["data"] as String).toList())
            assertNull(session.next(true, 40))
            receive("next", offset = parts.size + 1)
            assertNull(session.next(true, 50))
            receive("next", offset = parts.size)
        }
        assertArrayEquals(bytes, parts.toByteArray())
        assertEquals(DashboardUpdate.Phase.Checking, phase)
    }

    @Test fun onlySaveTheIntendedPackageAndWaitForConfirmation() {
        sendAll()
        receive("ready", digest = "wrong")
        assertNull(session.next(true, 60))
        receive("ready", digest = hash)
        assertEquals(mapOf("update" to "save", "digest" to hash), session.next(true, 70))
        assertNull(session.next(false, 80))
        assertEquals(DashboardUpdate.Phase.Saving, phase)
        receive("info", saved = 7)
        assertEquals(DashboardUpdate.Phase.Saved, phase)
        assertEquals(0, session.status.value.activeBuild)
        assertNull(session.next(true, 90))
    }

    @Test fun movingAfterVerificationStillPreventsTheWrite() {
        sendAll()
        receive("ready", digest = hash)
        assertEquals("cancel", session.next(false, 70)!!["update"])
        receive("ready", digest = hash)
        assertNull(session.next(false, 75))
        assertEquals(0, session.next(true, 80)!!["offset"])
        assertNull(session.next(true, 85))
    }

    @Test fun leavingParkCancelsAndTheNextParkRestartsFromZero() {
        start()
        session.next(true, 40)
        assertEquals("cancel", session.next(false, 50)!!["update"])
        receive("next", offset = 1536)
        assertNull(session.next(false, 60))
        assertEquals(0, session.next(true, 70)!!["offset"])
        assertNull(session.next(true, 75))
        assertEquals("cancel", session.next(true, 5070)!!["update"])
        assertEquals(DashboardUpdate.Phase.Retrying, phase)
        assertEquals("slots", session.next(true, 10070)!!["update"])
        receive("info")
        assertEquals(0, session.next(true, 10080)!!["offset"])
        assertEquals("cancel", session.next(true, 15080)!!["update"])
        assertEquals(DashboardUpdate.Phase.Failed, phase)
        assertNull(session.next(true, 30000))
    }

    @Test fun lostSaveReceiptChecksTheVersionWithoutRepeatingTheWrite() {
        sendAll()
        receive("ready", digest = hash)
        session.next(true, 60)
        assertEquals("slots", session.next(true, 33000)!!["update"])
        assertEquals(DashboardUpdate.Phase.Confirming, phase)
        assertNull(session.next(false, 34000))
        receive("info", active = 7, saved = 7)
        assertEquals(DashboardUpdate.Phase.Current, phase)
        assertEquals(7, session.status.value.activeBuild)
        assertNull(session.next(true, 38050))
    }

    @Test fun lateReceiptAfterTimeoutCannotStartASecondTransfer() {
        sendAll()
        receive("ready", digest = hash)
        assertEquals("save", session.next(true, 60)!!["update"])
        assertEquals("slots", session.next(false, 33000)!!["update"])
        assertNull(session.next(true, 38000))
        assertEquals(DashboardUpdate.Phase.Retrying, phase)
        receive("info", active = 5, saved = 5)
        assertNull(session.next(true, 39000))
        receive("info", active = 5, saved = 7)
        assertEquals(DashboardUpdate.Phase.Saved, phase)
        assertNull(session.next(true, 44000))
    }

    @Test fun staleRawSpeedAloneCancelsTheFinalSave() {
        val readings = VehicleStateRepository()
        val now = 3_000_000_000L
        readings.update(GEAR_SELECTION, GEAR_PARK)
        readings.updateTimed(PERF_VEHICLE_SPEED, 0f, 1_000_000_000L, now)
        readings.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, 0f, now, now)
        sendAll()
        receive("ready", digest = hash)
        assertEquals("cancel", session.next(readings.parkedForUpdate(now), 60)!!["update"])
        readings.updateTimed(PERF_VEHICLE_SPEED, 0f, now, now)
        assertEquals(0, session.next(readings.parkedForUpdate(now), 70)!!["offset"])
    }

    @Test fun aFailedLaunchIsDistinctFromAnUpdateWaitingToStart() {
        session.next(true, 0)
        receive("info", active = 7, saved = 6)
        assertEquals(DashboardUpdate.Phase.Probing, phase)
        assertNull(session.status.value.activeBuild)
        receive("start_failed", active = 0, saved = 7)
        assertEquals(DashboardUpdate.Phase.StartFailed, phase)
        assertEquals(0, session.status.value.activeBuild)
        assertFalse(session.status.value.canRetry)
        session.retry()
        assertNull(session.next(true, 60000))
    }

    @Test fun aNewerBuildCanReplaceAFailedOne() {
        session.next(false, 0)
        receive("start_failed", active = 5, saved = 6)
        assertNull(session.next(false, 10))
        assertEquals("part", session.next(true, 20)!!["update"])
        assertEquals(5, session.status.value.activeBuild)
    }

    @Test fun rejectionRetriesOnceAfterFiveSecondsAndStillRequiresPark() {
        sendAll()
        receive("rejected", now = 60)
        assertFalse(session.status.value.canRetry)
        session.retry()
        receive("ready", digest = hash)
        assertNull(session.next(true, 5059))
        assertEquals("slots", session.next(false, 5060)!!["update"])
        receive("info")
        assertNull(session.next(false, 5070))
        assertEquals(0, session.next(true, 5080)!!["offset"])
        receive("rejected", now = 5090)
        assertEquals(DashboardUpdate.Phase.Failed, phase)
        assertTrue(session.status.value.canRetry)
        assertNull(session.next(true, 60000))
    }

    @Test fun rejectedProbeRetriesFiveSecondsFromTheReply() {
        receive("rejected") // No request in flight yet.
        assertEquals("slots", session.next(false, 0)!!["update"])
        receive("rejected", now = 250)
        assertEquals(DashboardUpdate.Phase.Retrying, phase)
        assertNull(session.next(true, 5249))
        assertEquals("slots", session.next(true, 5250)!!["update"])
        receive("rejected", now = 5500)
        assertEquals(DashboardUpdate.Phase.Unavailable, phase)
        assertTrue(session.status.value.canRetry)
        assertNull(session.next(true, 15000))
        session.retry()
        assertEquals("slots", session.next(true, 15010)!!["update"])
        receive("info", saved = 7)
        assertEquals(DashboardUpdate.Phase.Saved, phase)
    }

    @Test fun rejectedProbeWithoutAPackageDoesNotOfferARetry() {
        val check = DashboardUpdate()
        check.next(false, 0)
        check.reply("rejected", -1, -1, -1, "", 250)
        assertEquals(DashboardUpdate.Phase.NoPackage, check.status.value.phase)
        assertNull(check.next(true, 5250))
    }

    private fun timeOutBothVersionChecks() {
        assertEquals("slots", session.next(true, 0)!!["update"])
        assertNull(session.next(true, 5000))
        assertEquals(DashboardUpdate.Phase.Retrying, phase)
        assertEquals("slots", session.next(true, 10000)!!["update"])
        assertNull(session.next(true, 15000))
        assertEquals(DashboardUpdate.Phase.Unavailable, phase)
        assertTrue(session.status.value.canRetry)
    }

    @Test fun eachTapRequestsOneFreshCheckAndCannotQueueAnotherAttempt() {
        timeOutBothVersionChecks()
        session.retry()
        assertFalse(session.status.value.canRetry)
        assertEquals("slots", session.next(true, 15010)!!["update"])
        session.retry()
        assertNull(session.next(true, 15020))
        receive("info")
        assertNull(session.next(false, 15030))
        assertEquals(0, session.next(true, 15040)!!["offset"])
        receive("rejected", now = 15050)
        assertTrue(session.status.value.canRetry)
        assertNull(session.next(true, 21000))
        session.retry()
        assertEquals("slots", session.next(true, 21010)!!["update"])
        receive("info", saved = 7)
        assertEquals(DashboardUpdate.Phase.Saved, phase)
        assertNull(session.next(true, 21020))
    }

    @Test fun retryAfterAnUnconfirmedSaveChecksForTheSavedBuild() {
        sendAll()
        receive("ready", digest = hash)
        assertEquals("save", session.next(true, 60)!!["update"])
        session.retry()
        assertNull(session.next(false, 100))
        assertEquals("slots", session.next(false, 33000)!!["update"])
        receive("info", now = 33010)
        assertEquals(DashboardUpdate.Phase.Retrying, phase)
        assertEquals("slots", session.next(true, 38010)!!["update"])
        receive("info", saved = 7)
        assertEquals(DashboardUpdate.Phase.Saved, phase)
        assertNull(session.next(true, 39000))
    }

    @Test fun aSavedBuildIsNeverResentAfterReconnecting() {
        session.next(true, 0)
        receive("info", active = 5, saved = 7)
        assertEquals(DashboardUpdate.Phase.Saved, phase)
        assertNull(session.next(true, 10))
        assertNull(session.next(false, 20))
        assertNull(session.next(true, 30))
    }

    @Test fun silentDisplayOrNewerDashboardDoesNotReceiveData() {
        timeOutBothVersionChecks()
        assertNull(session.next(true, 20000))
        receive("info")
        assertNull(session.next(true, 21000))
        receive("info", active = 9, saved = 9)
        assertEquals(DashboardUpdate.Phase.Current, phase)
        assertEquals(9, session.status.value.activeBuild)
        assertFalse(session.status.value.canRetry)
        assertNull(session.next(true, 22000))
    }

    @Test fun runningBuildSurvivesTransferAndRejection() {
        session.next(true, 0)
        receive("info", active = 5, saved = 5)
        session.next(true, 1)
        assertEquals(5, session.status.value.activeBuild)
        receive("rejected", now = 2)
        assertEquals(DashboardUpdate.Phase.Retrying, phase)
        assertEquals("slots", session.next(true, 5002)!!["update"])
        assertEquals(5, session.status.value.activeBuild)
    }

    @Test fun appWithoutAPackageCanReadTheRunningBuildButNeverStartAnUpdate() {
        val check = DashboardUpdate()
        assertNull(check.status.value.activeBuild)
        assertEquals(mapOf("update" to "slots"), check.next(true, 0))
        assertNull(check.next(true, 5000))
        assertNull(check.status.value.activeBuild)
        check.reply("info", 5, 7, -1, "", 5010)
        assertEquals(5, check.status.value.activeBuild)
        assertEquals(DashboardUpdate.Phase.NoPackage, check.status.value.phase)
        assertNull(check.next(true, 6000))
    }

    @Test fun invalidAssetsAreNeverOffered() {
        assertNull(DashboardUpdate.from(bytes.copyOf(10)))
        assertNull(DashboardUpdate.from(bytes.copyOf(bytes.size - 1)))
        assertNull(DashboardUpdate.from(bytes.copyOf(65537)))
        assertNull(DashboardUpdate.from(bytes.clone().apply { this[0] = 0 }))
        assertNull(DashboardUpdate.from(bytes.clone().apply { this[7] = 0 }))
    }

    @Test fun requireParkAndBothFreshSpeedsEvenWhenTheInstrumentsHoldZero() {
        val readings = VehicleStateRepository()
        val second = 1_000_000_000L
        fun speed(value: Float?, time: Long) {
            readings.updateTimed(PERF_VEHICLE_SPEED, value, time, time)
            readings.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, value, time, time)
        }
        speed(0f, second)
        assertFalse(readings.parkedForUpdate(second))
        readings.update(GEAR_SELECTION, GEAR_PARK)
        assertTrue(readings.parkedForUpdate(second))
        readings.update(GEAR_SELECTION, GEAR_DRIVE)
        assertFalse(readings.parkedForUpdate(second))
        readings.update(GEAR_SELECTION, GEAR_PARK)
        assertFalse(readings.parkedForUpdate(3 * second))
        assertTrue(readings.sample.at(3 * second).hasSpeed)
        speed(0f, 4 * second)
        readings.updateTimed(PERF_VEHICLE_SPEED, -0.1f, 4 * second + 1, 4 * second + 1)
        assertFalse(readings.parkedForUpdate(4 * second + 1))
        speed(0f, 5 * second)
        readings.update(PERF_VEHICLE_SPEED, null)
        assertFalse(readings.parkedForUpdate(5 * second))
        speed(0f, 6 * second)
        speed(null, 6 * second + 1)
        assertFalse(readings.parkedForUpdate(6 * second + 1))
        speed(0f, 7 * second)
        readings.clear()
        assertFalse(readings.parkedForUpdate(7 * second))
    }

    @Test fun gearUnavailableAtThePreviousTimestampRevokesPermission() {
        val readings = VehicleStateRepository()
        readings.updateTimed(PERF_VEHICLE_SPEED, 0f, 10, 10)
        readings.updateTimed(PERF_VEHICLE_SPEED_DISPLAY, 0f, 10, 10)
        readings.update(GEAR_SELECTION, GEAR_PARK, 10)
        assertTrue(readings.parkedForUpdate(10))
        readings.update(GEAR_SELECTION, null, 10)
        readings.update(GEAR_SELECTION, GEAR_PARK, 10)
        assertFalse(readings.parkedForUpdate(11))
    }
}
