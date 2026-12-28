package com.ex30companion

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.hardware.display.DisplayManager
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.view.Display
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat

// Android can keep showing system content in doze. Suspended displays stop receiving updates.
internal fun screenAwake(state: Int?) = state == Display.STATE_ON || state == Display.STATE_DOZE

class BridgeService : Service(), DisplayManager.DisplayListener {
    private val car = CarPropertyService(this)
    private lateinit var displays: DisplayManager
    private val handler = Handler(Looper.getMainLooper())
    private val confirmSleep = Runnable { if (!screenAwake(screenState)) pause() }
    private var link: BridgeClient? = null
    private var activePermissions: Set<String>? = null
    private val active get() = activePermissions != null

    private val screenState get() = displays.getDisplay(Display.DEFAULT_DISPLAY)?.state
    private val radio = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (active && intent.action == BluetoothAdapter.ACTION_STATE_CHANGED) {
                link?.setTarget(BridgeSettings.address(context))
            }
        }
    }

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
        displays.registerDisplayListener(this, handler)
        ContextCompat.registerReceiver(this, radio, IntentFilter(BluetoothAdapter.ACTION_STATE_CHANGED),
            ContextCompat.RECEIVER_EXPORTED)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!canStart(this)) {
            stopSelf()
            return START_NOT_STICKY
        }
        followScreen(refresh = true)
        return START_STICKY
    }

    override fun onDisplayAdded(displayId: Int) = onDisplayChanged(displayId)
    override fun onDisplayRemoved(displayId: Int) = onDisplayChanged(displayId)

    override fun onDisplayChanged(displayId: Int) {
        if (displayId == Display.DEFAULT_DISPLAY) followScreen()
    }

    private fun followScreen(refresh: Boolean = false) {
        if (screenAwake(screenState)) {
            handler.removeCallbacks(confirmSleep)
            if (refresh || !active) resume()
        } else if (active) {
            // A brief display transition must not tear down Bluetooth or reset a trip.
            if (!handler.hasCallbacks(confirmSleep)) handler.postDelayed(confirmSleep, 2_000L)
        } else if (refresh) pause()
    }

    private fun resume() {
        val permissions = PropertyCatalog.runtimePermissions.filter {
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
        unregisterReceiver(radio)
        displays.unregisterDisplayListener(this)
        handler.removeCallbacks(confirmSleep)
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
