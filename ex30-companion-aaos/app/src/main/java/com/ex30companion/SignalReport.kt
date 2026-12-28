package com.ex30companion

import android.graphics.Color
import com.google.zxing.BarcodeFormat
import com.google.zxing.EncodeHintType
import com.google.zxing.qrcode.QRCodeWriter
import com.google.zxing.qrcode.decoder.ErrorCorrectionLevel

/** Main looper only. Keep a set of levels, never a drive log. */
internal object AutomationLevels {
    private val seen = sortedSetOf<Int>()

    fun observe(value: Any?) {
        if (value is Int && value in 0..5) seen.add(value)
    }

    fun snapshot() = seen.toList()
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
        val header = "EX30 ${BuildConfig.VERSION_NAME} API $api DRIVING PERMISSION $access LEVEL ${level ?: "-"} SEEN $levels"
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
