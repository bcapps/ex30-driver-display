package com.ex30companion

import android.app.NotificationManager
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.isVisible
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.ex30companion.databinding.ActivityNotificationCheckBinding
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.launch

private val history = SignalObservations.notifications

class CheckListener : NotificationListenerService() {
    override fun onListenerConnected() {
        history.connected.value = true
    }

    override fun onListenerDisconnected() = history.disconnect()

    override fun onDestroy() {
        history.disconnect()
        super.onDestroy()
    }

    override fun onNotificationPosted(sbn: StatusBarNotification) = record(sbn, true)
    override fun onNotificationRemoved(sbn: StatusBarNotification) = record(sbn, false)

    private fun record(sbn: StatusBarNotification, posted: Boolean) {
        if (history.run.value?.running != true) return
        history.record(sbn.packageName, sbn.notification.category, sbn.notification.channelId, posted)
    }
}

internal fun AppCompatActivity.openNotificationAccess(status: TextView) {
    try {
        startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
    } catch (_: ActivityNotFoundException) {
        status.setText(R.string.media_access_unavailable)
    } catch (_: SecurityException) {
        status.setText(R.string.media_access_unavailable)
    }
}

class NotificationCheckActivity : AppCompatActivity() {
    private lateinit var ui: ActivityNotificationCheckBinding

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ui = ActivityNotificationCheckBinding.inflate(layoutInflater)
        setContentView(ui.root)
        ui.access.setOnClickListener { openNotificationAccess(ui.status) }
        ui.record.setOnClickListener {
            if (history.run.value?.running == true) {
                history.stop("STOP")
            } else {
                history.start()
                // Keep the time limit independent of the parked activity's lifetime.
                timeout.removeCallbacksAndMessages(null)
                timeout.postDelayed(history::expire, NotificationHistory.LIMIT_MS)
            }
        }
        ui.clear.setOnClickListener { history.clear() }
        ui.done.setOnClickListener { finish() }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.RESUMED) {
                history.expire()
                history.connected.combine(history.run, ::Pair).collect { (connected, run) ->
                    render(connected, run)
                }
            }
        }
    }

    private fun render(connected: Boolean, run: NotificationHistory.Run?) = with(ui) {
        val granted = getSystemService(NotificationManager::class.java)
            .isNotificationListenerAccessGranted(ComponentName(this@NotificationCheckActivity, CheckListener::class.java))
        val recording = run?.running == true
        record.isVisible = connected || recording
        record.setText(if (recording) R.string.stop_check else R.string.start_check)
        clear.isVisible = run != null && !recording
        access.isVisible = !recording
        status.setText(when {
            recording -> R.string.check_recording
            !granted -> R.string.check_access_off
            !connected -> R.string.check_waiting
            run != null -> R.string.check_stopped
            else -> R.string.check_ready
        })
        summary.isVisible = run != null
        summary.text = run?.let { getString(R.string.event_count, it.start, it.end.orEmpty(), it.count, it.events.size) }
        events.isVisible = !run?.events.isNullOrEmpty()
        events.text = run?.events?.asReversed()?.joinToString("\n")
    }

    private companion object {
        val timeout = Handler(Looper.getMainLooper())
    }
}
