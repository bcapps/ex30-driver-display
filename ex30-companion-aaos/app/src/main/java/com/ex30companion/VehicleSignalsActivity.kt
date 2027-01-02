package com.ex30companion

import android.car.Car
import android.car.Car.PERMISSION_CAR_DRIVING_STATE_3P
import android.car.Car.PERMISSION_TIRES_3P
import android.car.VehiclePropertyIds.VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL
import android.car.hardware.property.CarPropertyManager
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
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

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
        if (resources.configuration.screenWidthDp >= 1024) ui.content.orientation = LinearLayout.HORIZONTAL
        ui.done.setOnClickListener { finish() }
        ui.allow.setOnClickListener { requestAccess.launch(PERMISSION_CAR_DRIVING_STATE_3P) }
        ui.tires.setOnClickListener { requestAccess.launch(PERMISSION_TIRES_3P) }
        ui.code.doOnLayout {
            lifecycleScope.launch {
                repeatOnLifecycle(Lifecycle.State.RESUMED) { showReport() }
            }
        }
    }

    private suspend fun showReport() = with(ui) {
        allow.isVisible = false
        tires.isVisible = false
        pager.isVisible = false
        code.isInvisible = false
        code.setImageDrawable(null)
        hint.setText(R.string.signals_loading)
        val permissions = withContext(Dispatchers.IO) { carPermissions() }
        val access = permissions.getValue(PERMISSION_CAR_DRIVING_STATE_3P)
        val seen = SignalObservations.levels()
        val extra = ReportSections()
        if (BuildConfig.CHECKS) {
            val notifications = SignalObservations.notifications
            notifications.expire()
            val listener = if (notifications.connected.value) "CONNECTED" else "DISCONNECTED"
            extra.add("Drive checks", listOf("NOTIFICATIONS $listener") +
                (notifications.run.value?.lines() ?: listOf("NOT STARTED")) +
                "MEDIA" + SignalObservations.media.lines().ifEmpty { listOf("NOT CHECKED") })
        }
        val report = withContext(Dispatchers.IO) {
            val checks = mutableListOf<String>()
            val snapshot = readReport(access, seen, checks)
            if (BuildConfig.CHECKS) extra.add("Vehicle access", checks + capabilities() + permissions.permissionLines())
            snapshot
        }
        if (report == null && extra.pages.isEmpty()) {
            code.isInvisible = true
            hint.setText(R.string.signals_failed)
            return@with
        }
        allow.isVisible = access == CarAccess.UNGRANTED
        tires.isVisible = permissions[PERMISSION_TIRES_3P] == CarAccess.UNGRANTED
        val pages = (report ?: SignalReport(null, access, null, seen)).pages(Build.VERSION.SDK_INT, extra.pages)
        val inventory = getString(if (report == null) R.string.signals_missing else R.string.signals_inventory)
        val page = MutableStateFlow(0)
        hint.setText(if (pages.size > 1) R.string.signals_hint_multiple else R.string.signals_hint)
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
            val section = extra.pages.getOrNull(index - (pages.size - extra.pages.size))?.substringBefore('\n')
            position.text = getString(R.string.signals_section, section ?: inventory, index + 1, pages.size)
            pager.isVisible = pages.size > 1
        }
    }

    private fun readReport(access: CarAccess, seen: List<Int>, checks: MutableList<String>): SignalReport? {
        return try {
            val car = Car.createCar(applicationContext) ?: return null
            try {
                val manager = car.getCarManager(Car.PROPERTY_SERVICE) as? CarPropertyManager ?: return null
                val ids = manager.propertyList.map { it.propertyId }
                if (BuildConfig.CHECKS) checks += manager.parkedChecks()
                val current = if (access == CarAccess.GRANTED && VEHICLE_DRIVING_AUTOMATION_CURRENT_LEVEL in ids) {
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
