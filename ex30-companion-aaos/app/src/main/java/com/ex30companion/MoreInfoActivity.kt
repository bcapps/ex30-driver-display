package com.ex30companion

import android.content.Intent
import android.os.Bundle
import android.widget.Button
import android.widget.LinearLayout
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.isVisible
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.ex30companion.databinding.ActivityMoreInfoBinding
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlin.time.Duration.Companion.milliseconds

class MoreInfoActivity : AppCompatActivity() {
    private lateinit var ui: ActivityMoreInfoBinding

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ui = ActivityMoreInfoBinding.inflate(layoutInflater)
        setContentView(ui.root)
        if (resources.configuration.screenWidthDp >= 1024) ui.groups.orientation = LinearLayout.HORIZONTAL
        ui.appVersion.text = getString(R.string.app_version, BuildConfig.VERSION_NAME, BuildConfig.VERSION_CODE)
        ui.report.setOnClickListener { startActivity(Intent(this, VehicleSignalsActivity::class.java)) }
        if (resources.configuration.screenWidthDp < 800) ui.checks.orientation = LinearLayout.VERTICAL
        ui.mediaCheck.openCheck("com.ex30companion.MEDIA_CHECK")
        ui.notificationCheck.openCheck("com.ex30companion.NOTIFICATION_CHECK")
        ui.done.setOnClickListener { finish() }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.RESUMED) {
                BridgeClient.connection.collectLatest(::showConnection)
            }
        }
    }

    private fun Button.openCheck(action: String) {
        val intent = Intent(action).setPackage(packageName)
        isVisible = intent.resolveActivity(packageManager) != null
        setOnClickListener { startActivity(intent) }
    }

    private suspend fun showConnection(link: DisplayLink) = coroutineScope {
        val connected = link as? DisplayLink.Connected
        showTimings(connected)
        if (connected == null) {
            ui.displayBuild.setText(R.string.display_disconnected)
        } else launch {
            connected.update.status.collect { ui.displayBuild.text = displayBuild(it) }
        }
        while (isActive) {
            showUptime()
            if (link == DisplayLink.Paused) break
            delay(1000)
        }
    }

    private fun displayBuild(status: DashboardUpdate.Status) = when (val build = status.activeBuild) {
        null -> getString(if (status.phase == DashboardUpdate.Phase.Probing) R.string.update_probing else R.string.build_unavailable)
        0 -> getString(R.string.display_builtin)
        else -> getString(R.string.display_build, build)
    }

    private fun showTimings(connected: DisplayLink.Connected?) = with(ui) {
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

    private fun showUptime() = with(ui) {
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
}
