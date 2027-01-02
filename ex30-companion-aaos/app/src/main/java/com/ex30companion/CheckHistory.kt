package com.ex30companion

import java.time.LocalTime
import kotlinx.coroutines.flow.MutableStateFlow

// Updated by Android callbacks on the main thread. No notification text, media or IDs.
internal class NotificationHistory(private val elapsedMs: () -> Long) {
    data class Run(
        val start: String,
        val end: String? = null,
        val count: Int = 0,
        val events: List<String> = emptyList(),
    ) {
        val running get() = end == null

        fun lines() = listOf("START $start ${end ?: "RECORDING"} TOTAL $count LAST ${events.size}") + events
    }

    val connected = MutableStateFlow(false)
    val run = MutableStateFlow<Run?>(null)
    private val channels = mutableMapOf<Int, Int>()
    private var deadline = 0L

    fun start(now: LocalTime = LocalTime.now()) {
        if (!connected.value || run.value?.running == true) return
        channels.clear()
        deadline = elapsedMs() + LIMIT_MS
        run.value = Run(now.format(reportTime))
    }

    // Android's delayed UI callbacks pause during deep sleep.
    fun expire() {
        if (run.value?.running == true && elapsedMs() >= deadline) stop("TIMEOUT")
    }

    fun stop(reason: String, now: LocalTime = LocalTime.now()) {
        val current = run.value ?: return
        if (current.running) run.value = current.copy(end = "$reason ${now.format(reportTime)}")
        channels.clear()
    }

    fun disconnect() {
        connected.value = false
        stop("DISCONNECTED")
    }

    fun clear() {
        if (run.value?.running != true) run.value = null
    }

    fun record(source: String, category: String?, channel: String?, posted: Boolean, now: LocalTime = LocalTime.now()) {
        val current = run.value ?: return
        expire()
        if (run.value?.running != true) return
        val kind = when (category) {
            "car_warning" -> "WARNING"
            "car_emergency" -> "EMERGENCY"
            "car_information" -> "INFO"
            "navigation" -> "NAV"
            else -> return
        }
        // Channel IDs can contain user data. Give each a local number for this check.
        val key = 31 * source.hashCode() + channel.hashCode()
        if (channels.size < 64) channels.putIfAbsent(key, channels.size + 1)
        val action = if (posted) "POST" else "REMOVE"
        val event = "${now.format(reportTime)} $action $kind ${source.take(80)} C${channels[key] ?: "-"}"
        run.value = current.copy(count = current.count + 1, events = current.events.takeLast(15) + event)
    }

    companion object {
        const val LIMIT_MS = 3_600_000L
    }
}

internal data class MediaResult(
    val source: String,
    val playback: String,
    val title: Boolean,
    val artist: Boolean,
    val art: String,
    val changes: Int = 0,
    val covers: Int = 0,
) {
    fun line() = "$source $playback TITLE ${if (title) "Y" else "N"} ARTIST ${if (artist) "Y" else "N"} " +
        "ART $art TRACK CHANGES $changes COVER CHANGES $covers"
}

internal class MediaHistory {
    var status: String? = null
    private val latest = linkedMapOf<String, MediaResult>()

    fun record(result: MediaResult, trackChanged: Boolean = false, coverChanged: Boolean = false) {
        val previous = latest.remove(result.source)
        latest[result.source] = result.copy(
            changes = (previous?.changes ?: 0) + (if (trackChanged) 1 else 0),
            covers = (previous?.covers ?: 0) + (if (coverChanged) 1 else 0),
        )
        if (latest.size > 6) latest.remove(latest.keys.first())
    }

    fun lines() = listOfNotNull(status) + latest.values.map { it.line() }

    fun clear() {
        status = null
        latest.clear()
    }
}
