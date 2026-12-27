package com.ex30companion

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class BridgeRuntimeTest {
    @Test fun activeTimeExcludesPausesAndDeepSleepAndTracksCpuDuringTheLastPause() {
        val runtime = BridgeRuntime()
        runtime.setParked(false, AppTime(100, 100, 10))
        val lock = AppTime(5_100, 1_100, 120)
        runtime.setParked(true, lock)
        runtime.setParked(true, AppTime(5_300, 1_300, 125))
        val wake = AppTime(65_100, 1_600, 130)
        assertEquals(1_000L, runtime.activeMs(wake))
        assertNull(runtime.lastPause)
        runtime.setParked(false, wake)
        assertEquals(AppTime(60_000, 500, 10), runtime.lastPause)
        assertEquals(3_000L, runtime.activeMs(AppTime(67_100, 3_600, 150)))
    }
}
