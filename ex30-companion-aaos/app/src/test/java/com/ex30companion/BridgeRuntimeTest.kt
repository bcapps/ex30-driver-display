package com.ex30companion

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class BridgeRuntimeTest {
    @Test fun restartWithTheScreenOffCountsNoActiveTimeUntilWake() {
        val runtime = BridgeRuntime()
        runtime.setPaused(true, AppTime(100, 100, 10))
        val wake = AppTime(60_100, 600, 15)
        runtime.setPaused(false, wake)
        assertEquals(0L, runtime.activeMs(wake))
        assertEquals(AppTime(60_000, 500, 5), runtime.lastPause)
    }

    @Test fun activeTimeExcludesPausesAndDeepSleepAndTracksCpuDuringTheLastPause() {
        val runtime = BridgeRuntime()
        runtime.setPaused(false, AppTime(100, 100, 10))
        runtime.setPaused(true, AppTime(5_100, 1_100, 120))
        runtime.setPaused(true, AppTime(5_300, 1_300, 125))
        val wake = AppTime(65_100, 1_600, 130)
        assertEquals(1_000L, runtime.activeMs(wake))
        assertNull(runtime.lastPause)
        runtime.setPaused(false, wake)
        assertEquals(AppTime(60_000, 500, 10), runtime.lastPause)
        assertEquals(3_000L, runtime.activeMs(AppTime(67_100, 3_600, 150)))
    }
}
