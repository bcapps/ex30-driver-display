package com.ex30companion

import android.car.Car
import android.car.VehiclePropertyIds
import android.car.VehiclePropertyIds.EV_BRAKE_REGENERATION_LEVEL
import android.car.VehiclePropertyIds.EV_REGENERATIVE_BRAKING_STATE
import android.car.hardware.CarPropertyConfig
import android.car.hardware.CarPropertyValue
import android.car.hardware.property.CarPropertyManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.SystemClock
import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.MainScope
import kotlinx.coroutines.withContext

internal val <T> CarPropertyValue<T>.availableValue: T?
    get() = if (status == CarPropertyValue.STATUS_AVAILABLE) value else null

internal fun CarPropertyManager.readPedal(id: Int): OnePedalDrive.Reading? = try {
    val current = getProperty<Int>(id, 0)
    OnePedalDrive.Reading(current.availableValue, current.timestamp)
} catch (_: RuntimeException) {
    null
}

/** Subscriptions and lifecycle callbacks run on the main looper. */
class CarPropertyService(private val context: Context) {
    val readings = VehicleStateRepository()
    private val opd = OnePedalDrive(MainScope()) { id, value -> readings.update(id, value) }
    private var car: Car? = null
    private var manager: CarPropertyManager? = null
    private var callback: CarPropertyManager.CarPropertyEventCallback? = null
    private var generation = 0

    fun start() {
        if (car != null) return
        val session = ++generation
        car = Car.createCar(context, null, Car.CAR_WAIT_TIMEOUT_DO_NOT_WAIT) { connection, ready ->
            if (session != generation) return@createCar
            opd.clear()
            readings.clear()
            callback = null
            manager = if (ready) connection.getCarManager(Car.PROPERTY_SERVICE) as? CarPropertyManager else null
            val mgr = manager ?: return@createCar
            val observer = object : CarPropertyManager.CarPropertyEventCallback {
                override fun onChangeEvent(value: CarPropertyValue<*>) {
                    if (callback === this) publish(value)
                }

                override fun onErrorEvent(propId: Int, area: Int) {
                    if (callback !== this) return
                    if (propId == EV_BRAKE_REGENERATION_LEVEL || propId == EV_REGENERATIVE_BRAKING_STATE) opd.clear()
                    readings.update(propId, null)
                }
            }
            callback = observer
            // Choose one source for the whole session so two callbacks cannot disagree.
            val hasLevels = subscribe(mgr, observer, EV_BRAKE_REGENERATION_LEVEL)
            for (id in PropertyCatalog.permissions.keys) {
                if (id == EV_BRAKE_REGENERATION_LEVEL || (id == EV_REGENERATIVE_BRAKING_STATE && hasLevels)) continue
                subscribe(mgr, observer, id)
            }
        }
    }

    fun stop() {
        generation++
        opd.clear()
        callback?.let { runCatching { manager?.unregisterCallback(it) } }
        callback = null
        manager = null
        car?.disconnect()
        car = null
        readings.clear()
    }

    private fun subscribe(mgr: CarPropertyManager, observer: CarPropertyManager.CarPropertyEventCallback, id: Int): Boolean {
        if (context.checkSelfPermission(PropertyCatalog.permissions.getValue(id)) != PackageManager.PERMISSION_GRANTED) return false
        return try {
            val config = mgr.getCarPropertyConfig(id) ?: return false
            if (id == EV_BRAKE_REGENERATION_LEVEL && (config.minValue != 0 || config.maxValue != 2)) return false
            val rate = when (config.changeMode) {
                CarPropertyConfig.VEHICLE_PROPERTY_CHANGE_MODE_STATIC -> {
                    publish(mgr.getProperty<Any>(id, 0))
                    return true
                }
                CarPropertyConfig.VEHICLE_PROPERTY_CHANGE_MODE_CONTINUOUS -> when (id) {
                    VehiclePropertyIds.PERF_VEHICLE_SPEED,
                    VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY -> 10f
                    VehiclePropertyIds.EV_BATTERY_INSTANTANEOUS_CHARGE_RATE -> 20f
                    else -> 1f
                }.coerceIn(config.minSampleRate, config.maxSampleRate)
                else -> CarPropertyManager.SENSOR_RATE_ONCHANGE
            }
            mgr.registerCallback(observer, id, rate).also { registered ->
                if (!registered) Log.d("CalmDisplay", "Subscription declined for property 0x${id.toString(16)}")
            }
        } catch (failure: RuntimeException) {
            Log.d("CalmDisplay", "Property 0x${id.toString(16)} unavailable", failure)
            false
        }
    }

    private fun publish(value: CarPropertyValue<*>) {
        val reading = value.availableValue
        when (val id = value.propertyId) {
            VehiclePropertyIds.IGNITION_STATE ->
                SignalObservations.ignition.record(ignitionName(reading), value.timestamp, SystemClock.elapsedRealtimeNanos())
            VehiclePropertyIds.VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL -> SignalObservations.automation(reading)
            EV_BRAKE_REGENERATION_LEVEL, EV_REGENERATIVE_BRAKING_STATE -> {
                val mgr = manager ?: return
                val event = OnePedalDrive.Reading(reading as? Int, value.timestamp)
                // Keep rapid changes even when the display only receives the final setting.
                SignalObservations.pedalEvent(id, event, SystemClock.elapsedRealtimeNanos())
                opd.changed(id, event) { withContext(Dispatchers.IO) { mgr.readPedal(id) } }
            }
            VehiclePropertyIds.PERF_VEHICLE_SPEED,
            VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY,
            VehiclePropertyIds.EV_BATTERY_INSTANTANEOUS_CHARGE_RATE ->
                readings.updateTimed(id, reading as? Float, value.timestamp, SystemClock.elapsedRealtimeNanos())
            else -> readings.update(id, reading, value.timestamp)
        }
    }
}
