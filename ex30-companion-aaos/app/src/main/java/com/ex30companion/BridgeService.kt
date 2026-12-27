package com.ex30companion

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.bluetooth.BluetoothManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.hardware.display.DisplayManager
import android.os.IBinder
import android.view.Display
import androidx.core.app.NotificationCompat

class BridgeService : Service(), DisplayManager.DisplayListener {
    private val car = CarPropertyService(this)
    private lateinit var displays: DisplayManager
    private var link: BridgeClient? = null
    private var activePermissions: Set<String>? = null
    private val active get() = activePermissions != null

    // The center screen can stay on in accessory mode after the driver gets out.
    private val screenOn get() = displays.getDisplay(Display.DEFAULT_DISPLAY)?.state == Display.STATE_ON

    override fun onCreate() {
        super.onCreate()
        getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel("display", "Driver display", NotificationManager.IMPORTANCE_LOW)
        )
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        startForeground(1, NotificationCompat.Builder(this, "display")
            .setSmallIcon(R.drawable.ic_display).setContentTitle(getString(R.string.app_name))
            .setContentText("Bluetooth display service").setContentIntent(open).setOngoing(true).build())

        link = getSystemService(BluetoothManager::class.java).adapter?.let { BridgeClient(this, it, car.readings) }
        displays = getSystemService(DisplayManager::class.java)
        displays.registerDisplayListener(this, null)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!canStart(this)) {
            stopSelf()
            return START_NOT_STICKY
        }
        if (screenOn) resume() else pause()
        return START_STICKY
    }

    override fun onDisplayAdded(displayId: Int) = onDisplayChanged(displayId)

    override fun onDisplayRemoved(displayId: Int) {
        if (displayId == Display.DEFAULT_DISPLAY) pause()
    }

    override fun onDisplayChanged(displayId: Int) {
        if (displayId != Display.DEFAULT_DISPLAY) return
        val on = screenOn
        if (on == active) return
        if (on) resume() else pause()
    }

    private fun resume() {
        val permissions = PropertyCatalog.dangerousPermissions.filter {
            checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED
        }.toSet()
        if (permissions != activePermissions) {
            if (active) car.stop()
            activePermissions = permissions
            car.start()
        }
        runtime.setPaused(false, AppTime.now())
        link?.setTarget(BridgeSettings.address(this))
    }

    private fun pause() {
        runtime.setPaused(true, AppTime.now())
        link?.setTarget(null)
        car.stop()
        activePermissions = null
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        displays.unregisterDisplayListener(this)
        pause()
        super.onDestroy()
    }

    companion object {
        internal val runtime = BridgeRuntime()

        private fun canStart(context: Context) = BridgeSettings.address(context) != null &&
            context.checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED

        fun start(context: Context) {
            if (canStart(context)) context.startForegroundService(Intent(context, BridgeService::class.java))
        }
    }
}
