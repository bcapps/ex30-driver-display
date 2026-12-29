package com.ex30companion

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothSocket
import android.content.Context
import android.content.res.Configuration
import android.hardware.display.DisplayManager
import android.os.SystemClock
import android.util.Log
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.job
import kotlinx.coroutines.launch
import org.json.JSONException
import org.json.JSONObject
import java.io.IOException
import java.io.InputStream
import java.util.UUID

/** One bonded display, one writer, and no queue of old speed readings. */
@SuppressLint("MissingPermission") // BridgeService checks BLUETOOTH_CONNECT before starting.
class BridgeClient(private val context: Context, private val adapter: BluetoothAdapter,
                   private val readings: VehicleStateRepository) {
    private val displays = context.getSystemService(DisplayManager::class.java)
    private val scope = CoroutineScope(Dispatchers.IO)
    private var target: String? = null
    private var job: Job? = null
    private var socket: BluetoothSocket? = null
    private val dashboard by lazy {
        try {
            context.assets.open("dashboard.ex30").use { it.readBytes() }
        } catch (_: IOException) {
            null
        }
    }

    @Synchronized
    fun setTarget(address: String?) {
        // Recheck the adapter itself on radio changes. No retry loop while Bluetooth is off.
        val next = when {
            address == null -> DisplayLink.Paused
            !adapter.isEnabled -> DisplayLink.RadioOff
            address == target && linkState.value != DisplayLink.RadioOff -> return
            else -> DisplayLink.Connecting
        }
        target = address.takeIf { next == DisplayLink.Connecting }
        job?.cancel()
        // close() also interrupts a blocking connect or write on the IO thread.
        runCatching { socket?.close() }
        socket = null
        updateState(next)
        job = target?.let { scope.launch { reconnect(it) } }
    }

    @Synchronized
    private fun open(address: String, worker: Job): BluetoothSocket? {
        // The two-second grace period protects an existing link only.
        if (!worker.isActive || !screenAwake(displays.centerScreenState)) return null
        if (!adapter.isEnabled) {
            updateState(DisplayLink.RadioOff)
            return null
        }
        val device = adapter.bondedDevices.firstOrNull { it.address == address }
        if (device == null) {
            updateState(DisplayLink.Unpaired)
            return null
        }
        if (linkState.value != DisplayLink.Waiting) updateState(DisplayLink.Connecting)
        return device.createRfcommSocketToServiceRecord(SERVICE_UUID).also { socket = it }
    }

    @Synchronized
    private fun report(worker: Job, state: DisplayLink) {
        // setTarget cancels the old writer before closing its socket.
        if (worker.isActive) updateState(state)
    }

    private fun updateState(state: DisplayLink) {
        val connected = state is DisplayLink.Connected
        if (connected != (linkState.value is DisplayLink.Connected)) {
            val screen = displays.centerScreenState
            if (connected) SignalObservations.connected(screen)
            else SignalObservations.disconnected(state, screen)
        }
        linkState.value = state
    }

    private suspend fun CoroutineScope.reconnect(address: String) {
        var started = SystemClock.elapsedRealtime()
        val worker = coroutineContext.job
        Log.i(TAG, "Looking for display")
        while (isActive) {
            try {
                open(address, worker)?.use { link ->
                    link.connect()
                    try {
                        serve(link, started)
                    } finally {
                        started = SystemClock.elapsedRealtime()
                    }
                }
            } catch (_: IOException) {
                report(worker, if (adapter.isEnabled) DisplayLink.Waiting else DisplayLink.RadioOff)
            } catch (_: SecurityException) {
                report(worker, DisplayLink.Waiting)
                Log.i(TAG, "Bluetooth permission unavailable")
            }
            // Retry promptly while the Pi boots or a recent live connection recovers.
            val idleMs = SystemClock.elapsedRealtime() - started
            delay(if (idleMs < 30_000L) 1_000L else 8_000L)
        }
    }

    private suspend fun serve(link: BluetoothSocket, started: Long) = coroutineScope {
        val update = dashboard?.let(DashboardUpdate::from) ?: DashboardUpdate()
        launch {
            try {
                readReplies(link.inputStream, update)
            } catch (_: IOException) {
                // Closing the socket interrupts reads as well as writes.
            } finally {
                runCatching { link.close() }
            }
        }
        try {
            sendSnapshots(link, started, update)
        } finally {
            runCatching { link.close() }
        }
    }

    private suspend fun CoroutineScope.sendSnapshots(link: BluetoothSocket, started: Long, update: DashboardUpdate) {
        val worker = coroutineContext.job
        var status = DisplayLink.Connected(SystemClock.elapsedRealtime() - started, update = update)
        val screen = displays.centerScreenState
        Log.i(TAG, "Bluetooth connected after ${status.bluetoothMs} ms, screen ${screen ?: "-"}")
        // The screen can go to sleep while BluetoothSocket.connect() is blocking.
        if (!screenAwake(screen)) return
        val writer = link.outputStream.bufferedWriter()
        var previous: DisplayFrame? = null
        var previousMode = -1
        var lastSent = 0L
        while (isActive) {
            val (sample, parked) = readings.current()
            val command = update.next(parked, SystemClock.elapsedRealtime())
            val mode = context.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK
            if (command != null || sample != previous || mode != previousMode || SystemClock.elapsedRealtime() - lastSent >= 1000L) {
                val frame = snapshot(sample, mode)
                command?.forEach { (field, value) -> frame.put(field, value) }
                writer.write(frame.toString())
                writer.newLine()
                writer.flush()
                lastSent = SystemClock.elapsedRealtime()
                val elapsed = lastSent - started
                val sent = status.sent(sample.hasSpeed, elapsed)
                if (previous == null) Log.i(TAG, "First snapshot sent after $elapsed ms")
                if (status.firstSpeedMs != sent.firstSpeedMs) Log.i(TAG, "First speed sent after $elapsed ms")
                if (previous == null || sent != status) report(worker, sent)
                status = sent
                previous = sample
                previousMode = mode
            }
            delay(50)
        }
    }

    private fun readReplies(input: InputStream, update: DashboardUpdate) {
        val reader = input.buffered()
        val line = StringBuilder()
        while (true) {
            val byte = reader.read()
            if (byte < 0) return
            if (byte != 10) {
                if (line.length < 256) line.append(byte.toChar())
                continue
            }
            try {
                if (line.length < 256) {
                    val reply = JSONObject(line.toString())
                    update.reply(reply.optString("update"), reply.optInt("active", -1),
                        reply.optInt("saved", -1), reply.optInt("offset", -1), reply.optString("digest"),
                        SystemClock.elapsedRealtime())
                }
            } catch (_: JSONException) {
                // A malformed reply cannot advance an update or interrupt telemetry.
            }
            line.clear()
        }
    }

    private fun snapshot(sample: DisplayFrame, mode: Int): JSONObject {
        val fields = JSONObject()
        sample.startCue?.let { fields.put("start_cue", it) }
        sample.trip?.let { trip ->
            fields.put("trip_m", trip.metres)
            fields.put("trip_seconds", trip.seconds)
            trip.wattHours?.let { fields.put("trip_wh", it) }
        }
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
        return fields
    }

    companion object {
        private const val TAG = "CalmDisplay"
        private val linkState = MutableStateFlow<DisplayLink>(DisplayLink.Waiting)
        internal val connection = linkState.asStateFlow()

        val SERVICE_UUID: UUID = UUID.fromString("9e457bc1-0291-4dcb-8427-919da22db81f")
    }
}
