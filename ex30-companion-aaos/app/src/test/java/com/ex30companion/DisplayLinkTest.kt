package com.ex30companion

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DisplayLinkTest {
    @Test fun timingKeepsTheFirstSpeedThroughAStallAndStartsOverOnReconnect() {
        val link = DisplayLink.Connected(1100).sent(false, 1110)
        assertNull(link.firstSpeedMs)
        val live = link.sent(true, 1450)
        assertTrue(live.hasSpeed)
        assertEquals(1100L, live.bluetoothMs)
        assertEquals(1450L, live.firstSpeedMs)
        val stale = live.sent(false, 4450)
        assertFalse(stale.hasSpeed)
        assertEquals(live, stale.sent(true, 8000))
        val next = DisplayLink.Connected(240).sent(true, 245)
        assertEquals(245L, next.firstSpeedMs)
    }
}
