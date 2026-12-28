package com.ex30companion

import android.car.VehicleIgnitionState
import android.car.VehiclePropertyIds.EV_BRAKE_REGENERATION_LEVEL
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
    private data class Drop(val description: String, val reconnect: String? = null)

    val ignition = IgnitionHistory()
    private val seen = sortedSetOf<Int>()
    private var opd = "-"
    @Volatile private var lastDrop: Drop? = null

    fun automation(value: Any?) {
        if (value is Int && value in 0..5) seen.add(value)
    }

    fun levels() = seen.toList()

    fun pedal(id: Int, event: Int?, read: Int?, selected: Int?) {
        val source = if (id == EV_BRAKE_REGENERATION_LEVEL) "LEVEL" else "STATE"
        opd = "$source ${event ?: "-"}/${read ?: "-"}/${selected ?: "-"}"
    }

    fun disconnected(next: DisplayLink, screen: Int?, now: LocalTime = LocalTime.now()) {
        val reason = when (next) {
            DisplayLink.Paused -> "PAUSE"
            DisplayLink.Connecting -> "SWITCH"
            DisplayLink.RadioOff -> "RADIO"
            else -> "LOST"
        }
        lastDrop = Drop("$reason SCREEN ${screen ?: "-"} AT ${now.format(reportTime)}")
    }

    fun connected(now: LocalTime = LocalTime.now()) {
        val drop = lastDrop ?: return
        if (drop.reconnect == null) lastDrop = drop.copy(reconnect = now.format(reportTime))
    }

    fun details(): String {
        val drop = lastDrop
        return "OPD $opd DROP ${drop?.description ?: "-"} RECONNECT ${drop?.reconnect ?: "-"} IGNITION ${ignition.summary()}"
    }
}

internal enum class DrivingAccess { MISSING, RESTRICTED, UNGRANTED, GRANTED }

internal class SignalReport(
    val ids: List<Int>,
    private val access: DrivingAccess,
    current: Int?,
    observations: List<Int>,
) {
    private val level = current?.takeIf { access == DrivingAccess.GRANTED && it in 0..5 }
    val seen = if (access == DrivingAccess.GRANTED) (observations + listOfNotNull(level)).distinct().sorted() else emptyList()
    // AAOS encodes the vendor group in the high nibble of the property ID.
    val vendorCount = ids.count { it ushr 28 == 2 }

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
