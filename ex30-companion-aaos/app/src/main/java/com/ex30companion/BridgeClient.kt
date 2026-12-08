package com.ex30companion

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothSocket
import android.content.Context
import android.content.res.Configuration
import android.os.SystemClock
import android.util.Log
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.io.IOException
import java.util.UUID

/** One bonded display, one writer, and no queue of old speed readings. */
@SuppressLint("MissingPermission") // BridgeService checks BLUETOOTH_CONNECT before starting.
class BridgeClient(private val context: Context, private val adapter: BluetoothAdapter,
                   private val monitor: ParkedModeMonitor) {
    private val scope = CoroutineScope(Dispatchers.IO)
    private val lettering by lazy { DisplayLettering.frame(context.assets) }
    private var target: String? = null
    private var job: Job? = null
    private var socket: BluetoothSocket? = null

    @Synchronized
    fun setTarget(address: String?) {
        if (address == target) return
        target = address
        job?.cancel()
        // close() also interrupts a blocking connect or write on the IO thread.
        runCatching { socket?.close() }
        socket = null
        job = address?.let { scope.launch { reconnect(it) } }
    }

    @Synchronized
    private fun open(address: String, worker: Job): BluetoothSocket? {
        if (!worker.isActive || target != address || !adapter.isEnabled) return null
        val device = adapter.bondedDevices.firstOrNull { it.address == address } ?: return null
        return device.createRfcommSocketToServiceRecord(SERVICE_UUID).also { socket = it }
    }

    private suspend fun CoroutineScope.reconnect(address: String) {
        var lastActiveAt = SystemClock.elapsedRealtime()
        val worker = coroutineContext[Job]!!
        while (isActive) {
            try {
                open(address, worker)?.use { link ->
                    link.connect()
                    val writer = link.outputStream.bufferedWriter(Charsets.UTF_8)
                    writer.write(lettering)
                    writer.newLine()
                    writer.flush()
                    var previous: DisplaySample? = null
                    var previousMode = -1
                    while (isActive) {
                        val sample = monitor.sample
                        val mode = context.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK
                        val now = SystemClock.elapsedRealtime()
                        if (sample !== previous || mode != previousMode || now - lastActiveAt >= 1000L) {
                            writer.write(snapshot(sample, mode).toString())
                            writer.newLine()
                            writer.flush()
                            previous = sample
                            previousMode = mode
                            lastActiveAt = now
                        }
                        delay(50)
                    }
                }
            } catch (failure: IOException) {
                if (isActive) Log.d("CalmDisplay", "Display disconnected", failure)
            } catch (failure: SecurityException) {
                Log.i("CalmDisplay", "Bluetooth permission unavailable", failure)
            }
            // Retry promptly while the Pi boots or a recent live connection recovers.
            val idleMs = SystemClock.elapsedRealtime() - lastActiveAt
            delay(if (idleMs < 30_000L) 1_000L else 8_000L)
        }
    }

    private fun snapshot(sample: DisplaySample, mode: Int): JSONObject {
        val fields = JSONObject()
        sample.startCue?.let { fields.put("start_cue", it) }
        for ((id, value) in sample.values) {
            val wire = WireFieldMapper.map(id, value) ?: continue
            val v = wire.value
            if (v is Number && !v.toDouble().isFinite()) continue
            fields.put(wire.field, v)
        }
        when (mode) {
            Configuration.UI_MODE_NIGHT_YES -> fields.put("night_mode", true)
            Configuration.UI_MODE_NIGHT_NO -> fields.put("night_mode", false)
        }
        val miles = context.resources.configuration.locales[0].country in setOf("US", "GB")
        if (!fields.has("distance_unit")) fields.put("distance_unit", if (miles) "mi" else "km")
        if (!fields.has("speed_unit")) fields.put("speed_unit", if (miles) "mph" else "km/h")
        return JSONObject().put("type", "state").put("fields", fields)
    }

    companion object {
        val SERVICE_UUID: UUID = UUID.fromString("9e457bc1-0291-4dcb-8427-919da22db81f")
    }
}
