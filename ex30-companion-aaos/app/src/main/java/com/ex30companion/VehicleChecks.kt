package com.ex30companion

import android.car.Car
import android.car.VehicleAreaWheel.*
import android.car.VehiclePropertyIds.*
import android.car.hardware.property.CarPropertyManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.PermissionInfo
import android.provider.Settings

internal enum class CarAccess { MISSING, RESTRICTED, UNGRANTED, GRANTED, UNDECLARED_RUNTIME, UNDECLARED_NORMAL }

internal fun carAccess(protection: Int?, declared: Boolean, granted: Boolean): CarAccess = when {
    granted -> CarAccess.GRANTED
    protection == null -> CarAccess.MISSING
    protection == PermissionInfo.PROTECTION_DANGEROUS ->
        if (declared) CarAccess.UNGRANTED else CarAccess.UNDECLARED_RUNTIME
    protection == PermissionInfo.PROTECTION_NORMAL && !declared -> CarAccess.UNDECLARED_NORMAL
    else -> CarAccess.RESTRICTED
}

private const val CAR_PREFIX = "android.car.permission."

// Ask the car service what it defines, including permissions absent from this app's manifest.
internal fun Context.carPermissions(): Map<String, CarAccess> {
    val pm = packageManager
    val permissions = mutableSetOf(Car.PERMISSION_CAR_DRIVING_STATE_3P)
    val declared = pm.getPackageInfo(packageName, PackageManager.GET_PERMISSIONS).requestedPermissions.orEmpty().toSet()
    if (BuildConfig.CHECKS) {
        permissions += declared.filter { it.startsWith(CAR_PREFIX) }
        permissions += listOf(Car.PERMISSION_TIRES_3P, Car.PERMISSION_MILEAGE_3P, Car.PERMISSION_CAR_ENGINE_DETAILED_3P,
            Car.PERMISSION_READ_STEERING_STATE_3P, Car.PERMISSION_READ_WINDSHIELD_WIPERS_3P,
            Car.PERMISSION_READ_ADAS_STATES, Car.PERMISSION_READ_DRIVER_MONITORING_STATES, Car.PERMISSION_CAR_DRIVING_STATE)
        try {
            val owner = pm.getPermissionInfo(Car.PERMISSION_CAR_INFO, 0).packageName
            for (info in pm.getPackageInfo(owner, PackageManager.GET_PERMISSIONS).permissions.orEmpty()) {
                if (info.name.startsWith(CAR_PREFIX) && (info.protection == PermissionInfo.PROTECTION_NORMAL ||
                        info.protection == PermissionInfo.PROTECTION_DANGEROUS || info.name.endsWith("_3P"))) {
                    permissions += info.name
                }
            }
        } catch (_: PackageManager.NameNotFoundException) {
            // The OS can hide the defining package. Still inspect the known permissions.
        }
    }
    return permissions.sorted().associateWith {
        carAccess(pm.permissionProtection(it), it in declared, checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED)
    }
}

internal fun Context.capabilities(): String {
    fun settings(action: String) = if (Intent(action).resolveActivity(packageManager) != null) "YES" else "NO"
    val ble = packageManager.hasSystemFeature(PackageManager.FEATURE_BLUETOOTH_LE)
    return "SETTINGS NOTIFICATIONS ${settings(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)} " +
        "ACCESSIBILITY ${settings(Settings.ACTION_ACCESSIBILITY_SETTINGS)} BLE $ble"
}

internal fun Map<String, CarAccess>.permissionLines() = entries.groupBy({ it.value }, { it.key.removePrefix(CAR_PREFIX) })
    .flatMap { (status, names) -> names.chunked(5).map { "$status ${it.joinToString(" ")}" } }

internal fun wheelLabel(area: Int) = when (area) {
    WHEEL_LEFT_FRONT -> "FL"
    WHEEL_RIGHT_FRONT -> "FR"
    WHEEL_LEFT_REAR -> "RL"
    WHEEL_RIGHT_REAR -> "RR"
    else -> "AREA $area"
}

// A filtered inventory alone cannot tell us why a global property is missing.
// These checks use the public read API once per report. No assistance state is inferred.
internal fun CarPropertyManager.parkedChecks(): List<String> = buildList {
    fun read(id: Int, area: Int = 0, unit: String? = null) = try {
        val value = getProperty<Any>(id, area)?.availableValue
        when {
            value == null -> "UNAVAILABLE"
            unit == null -> "READABLE"
            value is Float && value.isFinite() -> "$value $unit"
            else -> "INVALID"
        }
    } catch (_: SecurityException) {
        "DENIED"
    } catch (_: IllegalArgumentException) {
        "UNSUPPORTED"
    } catch (_: RuntimeException) {
        "UNAVAILABLE"
    }

    add("OUTSIDE ${read(ENV_OUTSIDE_TEMPERATURE, unit = "C")}")
    add("ODOMETER ${read(PERF_ODOMETER)}")
    add("AUTOMATION ${read(VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL)}")
    add("LANE CENTERING ${read(LANE_CENTERING_ASSIST_STATE)}")
    add("CRUISE ${read(CRUISE_CONTROL_STATE)} TYPE ${read(CRUISE_CONTROL_TYPE)} SPEED ${read(CRUISE_CONTROL_TARGET_SPEED)}")
    add("HANDS ON WARNING ${read(HANDS_ON_DETECTION_WARNING)}")
    val wheels = try {
        getCarPropertyConfig(TIRE_PRESSURE)?.areaIds
    } catch (_: RuntimeException) {
        null
    }
    if (wheels == null || wheels.isEmpty()) add("TIRES NOT VISIBLE")
    else for (area in wheels.sorted()) add("TIRE ${wheelLabel(area)} ${read(TIRE_PRESSURE, area, "KPA")}")
}
