package com.ex30companion

import android.os.Process
import android.os.SystemClock

/** Process age includes suspend. Android uptime and CPU time both stop in deep sleep. */
internal data class AppTime(val elapsedMs: Long, val awakeMs: Long, val cpuMs: Long) {
    operator fun minus(start: AppTime) =
        AppTime(elapsedMs - start.elapsedMs, awakeMs - start.awakeMs, cpuMs - start.cpuMs)

    companion object {
        fun now() = AppTime(
            SystemClock.elapsedRealtime() - Process.getStartElapsedRealtime(),
            SystemClock.uptimeMillis() - Process.getStartUptimeMillis(),
            Process.getElapsedCpuTime()
        )
    }
}

/** Main thread only. Take readings at transitions, without scheduling work during a pause. */
internal class BridgeRuntime {
    private var activeSince: Long? = null
    private var totalActiveMs = 0L
    private var pausedAt: AppTime? = null
    var lastPause: AppTime? = null
        private set

    fun activeMs(now: AppTime) = totalActiveMs + (activeSince?.let { now.awakeMs - it } ?: 0L)

    fun setPaused(paused: Boolean, now: AppTime) {
        if (paused) {
            totalActiveMs = activeMs(now)
            activeSince = null
            if (pausedAt == null) pausedAt = now
        } else if (activeSince == null) {
            activeSince = now.awakeMs
            pausedAt?.let { lastPause = now - it }
            pausedAt = null
        }
    }
}
