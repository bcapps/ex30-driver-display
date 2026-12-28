package com.ex30companion

import android.car.Car
import android.car.VehiclePropertyIds
import android.car.hardware.CarPropertyConfig
import android.car.hardware.CarPropertyValue
import android.car.hardware.property.CarPropertyManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.SystemClock
import android.util.Log

internal val <T> CarPropertyValue<T>.availableValue: T?
    get() = if (status == CarPropertyValue.STATUS_AVAILABLE) value else null

/** Subscriptions and lifecycle callbacks run on the main looper. */
class CarPropertyService(private val context: Context) {
    val readings = VehicleStateRepository()
    private var car: Car? = null
    private var manager: CarPropertyManager? = null
    private var callback: CarPropertyManager.CarPropertyEventCallback? = null
    private var generation = 0

    fun start() {
        if (car != null) return
        val session = ++generation
        car = Car.createCar(context, null, Car.CAR_WAIT_TIMEOUT_DO_NOT_WAIT) { connection, ready ->
            if (session != generation) return@createCar
            readings.clear()
            callback = null
            manager = if (ready) connection.getCarManager(Car.PROPERTY_SERVICE) as? CarPropertyManager else null
            val mgr = manager ?: return@createCar
            val observer = object : CarPropertyManager.CarPropertyEventCallback {
                override fun onChangeEvent(value: CarPropertyValue<*>) {
                    if (callback === this) publish(value)
                }

                override fun onErrorEvent(propId: Int, area: Int) {
                    if (callback === this) readings.update(propId, null)
                }
            }
            callback = observer
            for ((id, permission) in PropertyCatalog.permissions) {
                if (context.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED) subscribe(mgr, observer, id)
            }
        }
    }

    fun stop() {
        generation++
        callback?.let { runCatching { manager?.unregisterCallback(it) } }
        callback = null
        manager = null
        car?.disconnect()
        car = null
        readings.clear()
    }

    private fun subscribe(mgr: CarPropertyManager, observer: CarPropertyManager.CarPropertyEventCallback, id: Int) {
        try {
            val config = mgr.getCarPropertyConfig(id) ?: return
            val rate = when (config.changeMode) {
                CarPropertyConfig.VEHICLE_PROPERTY_CHANGE_MODE_STATIC -> {
                    publish(mgr.getProperty<Any>(id, 0))
                    return
                }
                CarPropertyConfig.VEHICLE_PROPERTY_CHANGE_MODE_CONTINUOUS -> when (id) {
                    VehiclePropertyIds.PERF_VEHICLE_SPEED,
                    VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY -> 10f
                    VehiclePropertyIds.EV_BATTERY_INSTANTANEOUS_CHARGE_RATE -> 20f
                    else -> 1f
                }.coerceIn(config.minSampleRate, config.maxSampleRate)
                else -> CarPropertyManager.SENSOR_RATE_ONCHANGE
            }
            if (!mgr.registerCallback(observer, id, rate)) {
                Log.d("CalmDisplay", "Subscription declined for property 0x${id.toString(16)}")
            }
        } catch (failure: RuntimeException) {
            Log.d("CalmDisplay", "Property 0x${id.toString(16)} unavailable", failure)
        }
    }

    private fun publish(value: CarPropertyValue<*>) {
        val reading = value.availableValue
        when (val id = value.propertyId) {
            VehiclePropertyIds.IGNITION_STATE ->
                SignalObservations.ignition.record(reading, value.timestamp, SystemClock.elapsedRealtimeNanos())
            VehiclePropertyIds.VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL -> SignalObservations.automation(reading)
            VehiclePropertyIds.PERF_VEHICLE_SPEED,
            VehiclePropertyIds.PERF_VEHICLE_SPEED_DISPLAY,
            VehiclePropertyIds.EV_BATTERY_INSTANTANEOUS_CHARGE_RATE ->
                readings.updateTimed(id, reading as? Float, value.timestamp, SystemClock.elapsedRealtimeNanos())
            else -> readings.update(id, reading, value.timestamp)
        }
    }
}
