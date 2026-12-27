package com.ex30companion

import androidx.annotation.StringRes

internal sealed class DisplayLink(@get:StringRes val label: Int) {
    data object Waiting : DisplayLink(R.string.waiting_for_display)
    data object Connecting : DisplayLink(R.string.connecting)
    data object Paused : DisplayLink(R.string.display_paused)
    data object RadioOff : DisplayLink(R.string.bluetooth_off)
    data object Unpaired : DisplayLink(R.string.repair_saved_display)

    /** Both times start when the bridge first wants a connection, including retries. */
    data class Connected(
        val bluetoothMs: Long,
        val firstSpeedMs: Long? = null,
        val hasSpeed: Boolean = false,
    ) : DisplayLink(R.string.connected) {
        fun sent(speedAvailable: Boolean, elapsedMs: Long): Connected = when {
            speedAvailable == hasSpeed -> this
            speedAvailable -> copy(hasSpeed = true, firstSpeedMs = firstSpeedMs ?: elapsedMs)
            else -> copy(hasSpeed = false)
        }
    }
}
