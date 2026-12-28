package com.ex30companion

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** A change notification can arrive before the car has finished applying the setting. */
internal class OnePedalDrive(
    private val scope: CoroutineScope,
    private val publish: (Int, Int?) -> Unit,
) {
    data class Reading(val value: Int?, val timeNs: Long)

    private var latestNs = 0L
    private var pending: Job? = null

    fun changed(id: Int, event: Reading, read: suspend () -> Reading?) {
        if (event.timeNs < latestNs) return
        latestNs = event.timeNs
        pending?.cancel()
        if (event.value == null) return publish(id, null)

        pending = scope.launch {
            delay(200)
            // A cached read can also be older than the callback. Publish only once.
            val checked = read()
            val current = checked?.takeIf { it.timeNs >= event.timeNs } ?: event
            SignalObservations.pedalResult(id, event.value, checked?.value, current.value)
            latestNs = current.timeNs
            publish(id, current.value)
        }
    }

    fun clear() {
        pending?.cancel()
        pending = null
        latestNs = 0L
    }
}
