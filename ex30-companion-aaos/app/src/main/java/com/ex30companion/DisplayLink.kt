package com.ex30companion

import androidx.annotation.StringRes

internal sealed class DisplayLink(@get:StringRes val label: Int, @get:StringRes val shortLabel: Int = label) {
    data object Waiting : DisplayLink(R.string.waiting_for_display, R.string.link_waiting)
    data object Connecting : DisplayLink(R.string.connecting, R.string.link_connecting)
    data object Paused : DisplayLink(R.string.display_paused, R.string.link_asleep)
    data object RadioOff : DisplayLink(R.string.bluetooth_off, R.string.link_radio_off)
    data object Unpaired : DisplayLink(R.string.repair_saved_display, R.string.link_unpaired)

    /** Both times start when the bridge first wants a connection, including retries. */
    data class Connected(
        val bluetoothMs: Long,
        val firstSpeedMs: Long? = null,
        val update: DashboardUpdate = DashboardUpdate(),
    ) : DisplayLink(R.string.connected) {
        fun sent(hasSpeed: Boolean, elapsedMs: Long): Connected =
            if (hasSpeed && firstSpeedMs == null) copy(firstSpeedMs = elapsedMs) else this
    }
}
