package com.ex30companion

import android.car.Car
import android.car.Car.PERMISSION_CAR_DRIVING_STATE_3P
import android.car.VehiclePropertyIds.VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL
import android.car.hardware.property.CarPropertyManager
import android.content.pm.PackageManager
import android.content.pm.PermissionInfo
import android.graphics.Bitmap
import android.os.Build
import android.os.Bundle
import android.widget.LinearLayout
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.doOnLayout
import androidx.core.view.isInvisible
import androidx.core.view.isVisible
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.ex30companion.databinding.ActivityVehicleSignalsBinding
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlin.time.Duration.Companion.milliseconds

/** Parked only. A snapshot also works before a Pi has been paired. */
class VehicleSignalsActivity : AppCompatActivity() {
    private lateinit var ui: ActivityVehicleSignalsBinding
    private val requestAccess = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) BridgeService.start(this)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ui = ActivityVehicleSignalsBinding.inflate(layoutInflater)
        setContentView(ui.root)
        val width = resources.configuration.screenWidthDp
        if (width >= 1160) ui.content.orientation = LinearLayout.HORIZONTAL
        if (width < 760) ui.diagnostics.root.orientation = LinearLayout.VERTICAL
        ui.done.setOnClickListener { finish() }
        ui.allow.setOnClickListener { requestAccess.launch(PERMISSION_CAR_DRIVING_STATE_3P) }
        ui.code.doOnLayout {
            lifecycleScope.launch {
                repeatOnLifecycle(Lifecycle.State.RESUMED) {
                    launch { showReport() }
                    BridgeClient.connection.collectLatest { link ->
                        showTimings(link as? DisplayLink.Connected)
                        while (isActive) {
                            showUptime()
                            if (link == DisplayLink.Paused) break
                            delay(1000)
                        }
                    }
                }
            }
        }
    }

    private fun showTimings(connected: DisplayLink.Connected?) = with(ui.diagnostics) {
        bluetooth.text = connected?.let { connectionTime(it.bluetoothMs) } ?: "–"
        speed.text = when {
            connected == null -> "–"
            connected.firstSpeedMs == null -> getString(R.string.waiting_for_speed)
            else -> connectionTime(connected.firstSpeedMs)
        }
        val lastPause = BridgeService.runtime.lastPause
        pause.isVisible = lastPause != null
        if (lastPause != null) {
            pauseDuration.text = duration(lastPause.elapsedMs)
            awake.text = duration(lastPause.awakeMs)
            pauseCpu.text = seconds(lastPause.cpuMs)
        }
    }

    private fun showUptime() = with(ui.diagnostics) {
        val now = AppTime.now()
        total.text = duration(now.elapsedMs)
        active.text = duration(BridgeService.runtime.activeMs(now))
        cpu.text = seconds(now.cpuMs)
    }

    private fun connectionTime(ms: Long) = if (ms < 1000) getString(R.string.milliseconds, ms) else seconds(ms)

    private fun seconds(ms: Long) = getString(R.string.seconds, ms / 1000.0)

    private fun duration(ms: Long) = ms.milliseconds.toComponents { hours, minutes, seconds, _ ->
        "%d:%02d:%02d".format(hours, minutes, seconds)
    }

    private fun drivingAccess(): DrivingAccess {
        if (checkSelfPermission(PERMISSION_CAR_DRIVING_STATE_3P) == PackageManager.PERMISSION_GRANTED) {
            return DrivingAccess.GRANTED
        }
        return when (packageManager.permissionProtection(PERMISSION_CAR_DRIVING_STATE_3P)) {
            null -> DrivingAccess.MISSING
            PermissionInfo.PROTECTION_DANGEROUS -> DrivingAccess.UNGRANTED
            else -> DrivingAccess.RESTRICTED
        }
    }

    private suspend fun showReport() = with(ui) {
        val access = drivingAccess()
        allow.isVisible = access == DrivingAccess.UNGRANTED
        pager.isVisible = false
        code.setImageDrawable(null)
        count.setText(R.string.signals_loading)
        val seen = SignalObservations.levels()
        val report = withContext(Dispatchers.IO) { readReport(access, seen) }
        if (report == null) {
            count.setText(R.string.signals_failed)
            automation.isVisible = false
            hint.isVisible = false
            return@with
        }
        count.text = resources.getQuantityString(R.plurals.signals_count, report.ids.size, report.ids.size, report.vendorCount)
        automation.isVisible = true
        automation.text = when (access) {
            DrivingAccess.MISSING -> getString(R.string.automation_missing)
            DrivingAccess.RESTRICTED -> getString(R.string.automation_restricted)
            DrivingAccess.UNGRANTED -> getString(R.string.automation_optional)
            DrivingAccess.GRANTED -> when {
                VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL !in report.ids -> getString(R.string.automation_hidden)
                report.seen.isEmpty() -> getString(R.string.automation_unavailable)
                else -> getString(R.string.automation_seen, report.seen.joinToString(", "))
            }
        }
        val pages = report.pages(Build.VERSION.SDK_INT)
        val page = MutableStateFlow(0)
        hint.setText(if (pages.size > 1) R.string.signals_hint_multiple else R.string.signals_hint)
        hint.isVisible = true
        page.collectLatest { index ->
            val size = minOf(code.width, code.height)
            val image = withContext(Dispatchers.Default) {
                Bitmap.createBitmap(qrPixels(pages[index], size), size, size, Bitmap.Config.RGB_565)
            }
            code.setImageBitmap(image)
            previous.setOnClickListener { page.value = index - 1 }
            next.setOnClickListener { page.value = index + 1 }
            previous.isInvisible = index == 0
            next.isInvisible = index == pages.lastIndex
            position.text = getString(R.string.signals_page, index + 1, pages.size)
            pager.isVisible = pages.size > 1
        }
    }

    private fun readReport(access: DrivingAccess, seen: List<Int>): SignalReport? {
        return try {
            val car = Car.createCar(applicationContext) ?: return null
            try {
                val manager = car.getCarManager(Car.PROPERTY_SERVICE) as? CarPropertyManager ?: return null
                val ids = manager.propertyList.map { it.propertyId }
                val current = if (access == DrivingAccess.GRANTED && VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL in ids) {
                    manager.currentLevel()
                } else null
                SignalReport(ids, access, current, seen)
            } finally {
                car.disconnect()
            }
        } catch (_: RuntimeException) {
            null
        }
    }

    private fun CarPropertyManager.currentLevel(): Int? = try {
        getProperty<Int>(VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL, 0)?.availableValue
    } catch (_: RuntimeException) {
        null
    }
}
