package com.ex30companion

import android.content.pm.PermissionInfo.PROTECTION_DANGEROUS
import android.content.pm.PermissionInfo.PROTECTION_NORMAL
import android.content.pm.PermissionInfo.PROTECTION_SIGNATURE
import java.time.LocalTime
import org.junit.Assert.*
import org.junit.Test

class CheckHistoryTest {
    private val time = LocalTime.of(20, 59, 1, 123_000_000)
    private var elapsed = 0L
    private val history = NotificationHistory { elapsed }

    private fun post(category: String?, channel: String = "sensitive", posted: Boolean = true) =
        history.record("car.ui", category, channel, posted, time)

    @Test fun grantAloneDoesNotStartRecordingAndSilenceIsDifferentFromNoTest() {
        history.start()
        assertNull(history.run.value)
        history.connected.value = true
        post("car_warning")
        assertNull(history.run.value)
        history.start(time)
        for (category in listOf("msg", null, "call", "email", "transport", "status", "warning")) post(category)
        assertEquals("START 20:59:01.123 RECORDING TOTAL 0 LAST 0", history.run.value!!.lines().single())
        history.stop("STOP", time)
        post("car_emergency")
        assertEquals(0, history.run.value!!.count)
    }

    @Test fun onlyAllowedEventsAndAnonymousChannelNumbersReachTheReport() {
        history.connected.value = true
        history.start(time)
        post("car_warning")
        post("car_warning", posted = false)
        post("car_information", "another")
        post("car_emergency")
        post("navigation", "directions")
        history.disconnect()
        history.connected.value = true
        post("navigation")
        val run = history.run.value!!
        assertTrue(run.end!!.startsWith("DISCONNECTED"))
        assertEquals(listOf("POST WARNING car.ui C1", "REMOVE WARNING car.ui C1", "POST INFO car.ui C2",
            "POST EMERGENCY car.ui C1", "POST NAV car.ui C3"), run.events.map { it.substringAfter(' ') })
    }

    @Test fun retainsSixteenRecentEventsUntilRestartOrClear() {
        history.connected.value = true
        history.start()
        repeat(20) { post("car_warning", it.toString()) }
        val run = history.run.value!!
        assertEquals(20, run.count)
        assertEquals(16, run.events.size)
        assertTrue(run.events.first().endsWith(" C5"))
        history.stop("STOP")
        history.start()
        post("car_warning", "other")
        assertTrue(history.run.value!!.events.single().endsWith(" C1"))
        history.stop("STOP")
        history.clear()
        assertNull(history.run.value)
    }

    @Test fun sleepCannotExtendTheRecordingWindow() {
        history.connected.value = true
        history.start()
        elapsed = NotificationHistory.LIMIT_MS
        post("car_warning")
        assertTrue(history.run.value!!.end!!.startsWith("TIMEOUT"))
        assertEquals(0, history.run.value!!.count)
    }

    @Test fun mediaSummarySeparatesCoverChangesFromTrackChangesAndLimitsSourceCount() {
        val media = MediaHistory()
        val player = MediaResult("ALL player", "PLAYING", true, false, "EMBEDDED")
        repeat(7) { media.record(player.copy(source = "ALL $it")) }
        media.record(player)
        media.record(player, trackChanged = true)
        media.record(player.copy(playback = "PAUSED"))
        assertEquals(6, media.lines().size)
        assertEquals("ALL player PAUSED TITLE Y ARTIST N ART EMBEDDED TRACK CHANGES 1 COVER CHANGES 0", media.lines().last())
        media.record(player, coverChanged = true)
        assertTrue(media.lines().last().endsWith("TRACK CHANGES 1 COVER CHANGES 1"))
        media.clear()
        assertTrue(media.lines().isEmpty())
    }

    @Test fun permissionDiscoveryDoesNotTreatUndeclaredAccessAsGrantable() {
        assertEquals(CarAccess.MISSING, carAccess(null, true, false))
        assertEquals(CarAccess.GRANTED, carAccess(PROTECTION_NORMAL, true, true))
        assertEquals(CarAccess.RESTRICTED, carAccess(PROTECTION_SIGNATURE, false, false))
        assertEquals(CarAccess.UNGRANTED, carAccess(PROTECTION_DANGEROUS, true, false))
        assertEquals(CarAccess.UNDECLARED_RUNTIME, carAccess(PROTECTION_DANGEROUS, false, false))
        assertEquals(CarAccess.UNDECLARED_NORMAL, carAccess(PROTECTION_NORMAL, false, false))
        assertEquals(listOf("FL", "FR", "RL", "RR", "AREA 0"), listOf(1, 2, 4, 8, 0).map(::wheelLabel))
    }
}
