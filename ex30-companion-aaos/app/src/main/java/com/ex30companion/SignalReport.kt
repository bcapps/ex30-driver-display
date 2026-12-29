package com.ex30companion

import android.car.VehicleIgnitionState
import android.graphics.Color
import com.google.zxing.BarcodeFormat
import com.google.zxing.EncodeHintType
import com.google.zxing.qrcode.QRCodeWriter
import com.google.zxing.qrcode.decoder.ErrorCorrectionLevel
import java.time.LocalTime
import java.time.format.DateTimeFormatter
import java.util.Locale

private val reportTime = DateTimeFormatter.ofPattern("HH:mm:ss.SSS", Locale.ROOT)

internal class IgnitionHistory {
    private val changes = ArrayDeque<Pair<String, LocalTime>>()
    private var latestNs = 0L

    fun record(value: Any?, measuredNs: Long, nowNs: Long, now: LocalTime = LocalTime.now()) {
        val state = when (value) {
            VehicleIgnitionState.UNDEFINED -> "UNDEFINED"
            VehicleIgnitionState.LOCK -> "LOCK"
            VehicleIgnitionState.OFF -> "OFF"
            VehicleIgnitionState.ACC -> "ACC"
            VehicleIgnitionState.ON -> "ON"
            VehicleIgnitionState.START -> "START"
            else -> return
        }
        if (measuredNs <= latestNs || measuredNs > nowNs) return
        latestNs = measuredNs
        if (changes.lastOrNull()?.first == state) return
        // A subscription can replay a cached value. Use the car's event time.
        if (changes.size == 10) changes.removeFirst()
        changes.addLast(state to now.minusNanos(nowNs - measuredNs))
    }

    fun summary() = changes.joinToString("/") { (state, time) -> "${time.format(reportTime)} $state" }.ifEmpty { "-" }
}

/** Keep parked diagnostics in memory across service pauses. */
internal object SignalObservations {
    private data class Drop(val description: String, var reconnect: String? = null)

    val ignition = IgnitionHistory()
    private val seen = sortedSetOf<Int>()
    // Getting back in the car can cause another reconnect before the driver opens the report.
    private val drops = ArrayDeque<Drop>()

    fun automation(value: Any?) {
        if (value is Int && value in 0..5) seen.add(value)
    }

    fun levels() = seen.toList()

    @Synchronized fun disconnected(next: DisplayLink, screen: Int?, now: LocalTime = LocalTime.now()) {
        val reason = when (next) {
            DisplayLink.Paused -> "PAUSE"
            DisplayLink.Connecting -> "SWITCH"
            DisplayLink.RadioOff -> "RADIO"
            else -> "LOST"
        }
        if (drops.size == 3) drops.removeLast()
        drops.addFirst(Drop("$reason SCREEN ${screen ?: "-"} AT ${now.format(reportTime)}"))
    }

    @Synchronized fun connected(screen: Int?, now: LocalTime = LocalTime.now()) {
        if (drops.isEmpty()) drops.addFirst(Drop("-"))
        val drop = drops.first()
        if (drop.reconnect == null) drop.reconnect = "${now.format(reportTime)} SCREEN ${screen ?: "-"}"
    }

    @Synchronized fun details(): String {
        val history = drops.joinToString(" / ") { "DROP ${it.description} RECONNECT ${it.reconnect ?: "-"}" }
        return "${history.ifEmpty { "DROP - RECONNECT -" }} IGNITION ${ignition.summary()}"
    }
}

internal enum class DrivingAccess { MISSING, RESTRICTED, UNGRANTED, GRANTED }

internal class SignalReport(
    private val ids: List<Int>,
    private val access: DrivingAccess,
    current: Int?,
    observations: List<Int>,
) {
    private val level = current?.takeIf { access == DrivingAccess.GRANTED && it in 0..5 }
    private val seen = if (access == DrivingAccess.GRANTED) (observations + listOfNotNull(level)).distinct().sorted() else emptyList()

    // Uppercase text keeps the codes compact and lets a phone copy the report as plain text.
    fun pages(api: Int): List<String> {
        val chunks = ids.sorted().chunked(56).ifEmpty { listOf(emptyList()) }
        val levels = seen.joinToString("/").ifEmpty { "-" }
        val header = "EX30 ${BuildConfig.VERSION_NAME} API $api DRIVING PERMISSION $access LEVEL ${level ?: "-"} " +
            "SEEN $levels ${SignalObservations.details()}"
        return chunks.mapIndexed { index, chunk ->
            val properties = chunk.joinToString(" ") { it.toUInt().toString(16).uppercase() }
            "$header COUNT ${ids.size} PAGE ${index + 1}/${chunks.size} IDS $properties".trimEnd()
        }
    }
}

internal fun qrPixels(text: String, size: Int): IntArray {
    val matrix = QRCodeWriter().encode(text, BarcodeFormat.QR_CODE, size, size,
        mapOf(EncodeHintType.ERROR_CORRECTION to ErrorCorrectionLevel.M))
    return IntArray(size * size) { i ->
        if (matrix[i % size, i / size]) Color.BLACK else Color.WHITE
    }
}
