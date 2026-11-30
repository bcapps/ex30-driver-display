package com.ex30companion

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothSocket
import android.bluetooth.le.AdvertiseCallback
import android.bluetooth.le.AdvertiseData
import android.bluetooth.le.AdvertiseSettings
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.os.Handler
import android.os.Looper
import android.os.ParcelUuid
import java.io.IOException
import java.security.SecureRandom
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/** Exchange recovery broadcasts while parked, then verify the secure Classic instruments link. */
@SuppressLint("MissingPermission")
class RepairClient(private val adapter: BluetoothAdapter, private val ui: Listener) {
    interface Listener {
        fun found(device: BluetoothDevice, name: String)
        fun scanFinished()
        fun prompt(retry: Boolean)
        fun accepted()
        fun paired(device: BluetoothDevice)
        fun failed(message: Int)
    }

    private val main = Handler(Looper.getMainLooper())
    private var scan: ScanCallback? = null
    private var broadcast: AdvertiseCallback? = null
    private var pairing: BluetoothSocket? = null
    private var target: BluetoothDevice? = null
    private val session = ByteArray(3)
    private var attempt = 0
    private val expired = Runnable { fail(if (pairing == null) R.string.repair_failed else R.string.repair_pair_failed) }
    private val endScan = Runnable {
        close()
        ui.scanFinished()
    }

    fun close() {
        main.removeCallbacks(expired)
        main.removeCallbacks(endScan)
        scan?.let { adapter.bluetoothLeScanner?.stopScan(it) }
        scan = null
        stopBroadcast()
        target = null
        val socket = pairing
        pairing = null
        runCatching { socket?.close() }
    }

    private fun fail(message: Int = R.string.repair_failed) {
        close()
        ui.failed(message)
    }

    private fun timeout(ms: Long) {
        main.removeCallbacks(expired)
        main.postDelayed(expired, ms)
    }

    fun search() {
        close()
        if (adapter.bluetoothLeAdvertiser == null) return fail(R.string.no_ble)
        if (startScan()) main.postDelayed(endScan, 15_000)
    }

    private fun startScan(): Boolean {
        if (scan != null) return true
        val scanner = adapter.bluetoothLeScanner
        if (scanner == null) {
            fail(R.string.no_ble)
            return false
        }
        val callback = object : ScanCallback() {
            override fun onScanResult(type: Int, result: ScanResult) {
                if (scan !== this) return
                val data = result.scanRecord?.getServiceData(DISPLAY) ?: return
                if (data.size != 6 && data.size != 10) return
                val device = adapter.getRemoteDevice(data.copyOf(6))
                if (target == null) {
                    val suffix = device.address.replace(":", "").takeLast(4)
                    ui.found(device, "${BridgeSettings.DISPLAY_NAME} $suffix")
                } else if (device == target && data.size == 10 && broadcast != null &&
                    data.copyOfRange(6, 9).contentEquals(session)) {
                    val status = data[9].toInt()
                    when {
                        status == ACCEPTED && attempt > 0 -> {
                            close()
                            ui.accepted()
                        }
                        status == attempt -> {
                            stopBroadcast()
                            if (attempt == 3) fail(R.string.repair_busy) else {
                                timeout(120_000)
                                ui.prompt(attempt > 0)
                            }
                        }
                    }
                }
            }
            override fun onScanFailed(error: Int) {
                if (scan === this) fail(R.string.search_failed)
            }
        }
        scan = callback
        val filter = ScanFilter.Builder().setServiceData(DISPLAY, byteArrayOf()).build()
        scanner.startScan(listOf(filter),
            ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), callback)
        return true
    }

    fun connect(device: BluetoothDevice) {
        main.removeCallbacks(endScan)
        target = device
        attempt = 0
        SecureRandom().nextBytes(session)
        if (startScan()) send(addressBytes(device) + session)
    }

    fun submit(digits: String) {
        val device = target ?: return fail()
        attempt += 1
        val header = session + attempt.toByte()
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(digits.toByteArray(Charsets.US_ASCII), "HmacSHA256"))
        val proof = mac.doFinal(addressBytes(device) + header).copyOf(6)
        send(header + proof)
    }

    private fun send(data: ByteArray) {
        val advertiser = adapter.bluetoothLeAdvertiser ?: return fail(R.string.no_ble)
        val callback = object : AdvertiseCallback() {
            override fun onStartFailure(error: Int) {
                if (broadcast === this) fail(R.string.broadcast_failed)
            }
        }
        broadcast = callback
        val packet = AdvertiseData.Builder().addServiceData(CAR, data).build()
        val settings = AdvertiseSettings.Builder().setConnectable(false)
            .setAdvertiseMode(AdvertiseSettings.ADVERTISE_MODE_LOW_LATENCY).build()
        advertiser.startAdvertising(settings, packet, callback)
        timeout(20_000)
    }

    private fun stopBroadcast() {
        broadcast?.let { adapter.bluetoothLeAdvertiser?.stopAdvertising(it) }
        broadcast = null
    }

    private fun addressBytes(device: BluetoothDevice) =
        device.address.split(":").map { it.toInt(16).toByte() }.toByteArray()

    fun pairClassic(device: BluetoothDevice) {
        close()
        // This requests Android's pairing dialog and verifies the actual Classic instrument service.
        val socket = try {
            device.createRfcommSocketToServiceRecord(BridgeClient.SERVICE_UUID)
        } catch (_: IOException) {
            return fail(R.string.repair_pair_failed)
        }
        pairing = socket
        timeout(60_000)
        Thread {
            val connected = try {
                socket.use { it.connect() }
                true
            } catch (_: IOException) {
                false
            } catch (_: SecurityException) {
                false
            }
            main.post {
                if (pairing === socket) {
                    close()
                    if (connected) ui.paired(device) else ui.failed(R.string.repair_pair_failed)
                }
            }
        }.start()
    }

    companion object {
        private val DISPLAY = ParcelUuid.fromString("a3b87d31-e055-489d-9a6e-41067324b943")
        private val CAR = ParcelUuid.fromString("6d20c242-98da-4795-9988-a6c966af132d")
        private const val ACCEPTED = 4
    }
}
