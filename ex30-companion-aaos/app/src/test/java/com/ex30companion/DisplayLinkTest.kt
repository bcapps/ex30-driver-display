package com.ex30companion

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Test

class DisplayLinkTest {
    @Test fun displayNameMatchesTheIdentifierOnTheDriverDisplay() {
        assertEquals("EX30 Display A1B2", BridgeSettings.displayName("00:11:22:33:A1:B2"))
    }

    @Test fun timingKeepsTheFirstSpeedThroughAStallAndStartsOverOnReconnect() {
        val link = DisplayLink.Connected(1100).sent(false, 1110)
        assertNull(link.firstSpeedMs)
        val live = link.sent(true, 1450)
        assertEquals(1100L, live.bluetoothMs)
        assertEquals(1450L, live.firstSpeedMs)
        assertSame(live, live.sent(false, 7100))
        assertSame(live, live.sent(true, 8000))
        val next = DisplayLink.Connected(240).sent(true, 245)
        assertEquals(245L, next.firstSpeedMs)
    }
}
