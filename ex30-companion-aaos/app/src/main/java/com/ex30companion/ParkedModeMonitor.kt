package com.ex30companion

import android.car.VehicleGear
import android.car.VehicleIgnitionState
import android.car.VehiclePropertyIds
import android.car.VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY
import android.car.hardware.property.EvChargeState
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.PowerManager
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlin.math.abs

private const val WALKING_PACE_MPS = 5f / 3.6f
private const val UNPLUG_GRACE_MS = 10_000L

/** Equality describes what the Pi will show, independent of the latest sample time. */
data class DisplayFrame(val values: Map<Int, Any>, val startCue: String?) {
    val hasSpeed get() = PERF_VEHICLE_SPEED_DISPLAY in values
}

class DisplaySample(
    values: Map<Int, Any> = emptyMap(),
    val startCue: String? = null,
    private val beforeDrive: Boolean = true
) {
    private val speed = values[PERF_VEHICLE_SPEED_DISPLAY] as? DisplaySpeed
    private val frame = DisplayFrame(
        if (speed == null) values else values + (PERF_VEHICLE_SPEED_DISPLAY to speed.mps), startCue
    )

    // Check at send time, even if callbacks have stopped or Bluetooth just reconnected.
    fun at(nowNs: Long): DisplayFrame = if (speed == null || speed.freshAt(nowNs)) frame
        else DisplayFrame(frame.values - PERF_VEHICLE_SPEED_DISPLAY, startCue = null)

    val pluggedIn = values[VehiclePropertyIds.EV_CHARGE_PORT_CONNECTED] as? Boolean
        ?: when (values[VehiclePropertyIds.EV_CHARGE_STATE]) {
            EvChargeState.STATE_CHARGING, EvChargeState.STATE_FULLY_CHARGED, EvChargeState.STATE_ERROR -> true
            else -> false
        }

    fun next(values: Map<Int, Any>, resting: Boolean): DisplaySample {
        val gear = values[VehiclePropertyIds.GEAR_SELECTION] as? Int
        val reading = values[PERF_VEHICLE_SPEED_DISPLAY] as? DisplaySpeed
        val moving = reading != null && reading.mps != 0f
        val outOfPark = gear != null && gear != VehicleGear.GEAR_UNKNOWN && gear != VehicleGear.GEAR_PARK
        val before = !outOfPark && !moving && (resting || beforeDrive)
        val drivingGear = gear == VehicleGear.GEAR_DRIVE || gear == VehicleGear.GEAR_REVERSE
        val cue = when {
            before && gear == VehicleGear.GEAR_PARK && reading?.mps == 0f -> "welcome"
            // An unbroken sequence from welcome through the first low-speed departure.
            startCue != null && drivingGear && reading != null && abs(reading.mps) <= WALKING_PACE_MPS &&
                speed?.freshAt(reading.measuredAtNs) == true -> "ready"
            else -> null
        }
        return DisplaySample(values, cue, before)
    }
}

/** Retail EX30 changes to ACC after locking. Charging can override ACC only while awake. */
class ParkedModeMonitor(private val scope: CoroutineScope) {
    private val parked = MutableStateFlow(false)
    private var pendingPark: Job? = null
    val state = parked.asStateFlow()
    @Volatile var sample = DisplaySample()
        private set

    fun start(context: Context) = scope.launch {
        var screenOn = context.getSystemService(PowerManager::class.java).isInteractive
        val screen = object : BroadcastReceiver() {
            override fun onReceive(context: Context, intent: Intent) {
                screenOn = intent.action == Intent.ACTION_SCREEN_ON
                update(VehicleStateRepository.state.value, screenOn)
            }
        }
        ContextCompat.registerReceiver(context, screen, IntentFilter().apply {
            addAction(Intent.ACTION_SCREEN_ON)
            addAction(Intent.ACTION_SCREEN_OFF)
        }, ContextCompat.RECEIVER_NOT_EXPORTED)
        try {
            VehicleStateRepository.state.collect { update(it, screenOn) }
        } finally {
            context.unregisterReceiver(screen)
        }
    }

    internal fun update(values: Map<Int, Any>, screenOn: Boolean) {
        val ignition = values[VehiclePropertyIds.IGNITION_STATE] as? Int
        val resting = !screenOn || ignition in VehicleIgnitionState.LOCK..VehicleIgnitionState.ACC
        val wasPluggedIn = sample.pluggedIn
        sample = sample.next(values, resting)
        val shouldPark = !screenOn || (resting && !sample.pluggedIn)
        if (!screenOn || !shouldPark) {
            pendingPark?.cancel()
        } else if (wasPluggedIn && !parked.value) {
            // While the screen is on, unplug can arrive just before ignition wakes.
            pendingPark = scope.launch {
                delay(UNPLUG_GRACE_MS)
                parked.value = true
            }
        }
        if (pendingPark?.isActive != true) parked.value = shouldPark
    }
}
