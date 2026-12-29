package com.ex30companion

import android.Manifest
import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothManager
import android.content.BroadcastReceiver
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.content.pm.PermissionInfo
import android.os.Bundle
import android.provider.Settings
import android.text.InputFilter
import android.text.InputType
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AlertDialog
import androidx.core.content.ContextCompat
import androidx.core.content.IntentCompat
import androidx.core.view.isVisible
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.ex30companion.databinding.ActivityMainBinding
import com.ex30companion.databinding.DisplayChoiceBinding
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlin.time.Duration.Companion.milliseconds

/** A parked setup screen. Only an explicit selection can create a new bond. */
@SuppressLint("MissingPermission")
class MainActivity : AppCompatActivity(), RepairClient.Listener {
    private lateinit var ui: ActivityMainBinding
    private val adapter get() = getSystemService(BluetoothManager::class.java).adapter
    private val listed = mutableMapOf<String, Button>()
    private var statusJob: Job? = null
    private var pending: String? = null
    private var searching = false
    private var repairing = false
    private var repair: RepairClient? = null
    private var repairTarget: String? = null
    private var pairAfterRestart = false
    private var dialog: AlertDialog? = null
    private var updatePrompt: AlertDialog? = null
    private val permissions = listOf(Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.BLUETOOTH_SCAN)

    private val requestAccess = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        if (hasBluetoothAccess() && (!repairing || canAdvertise())) {
            val selected = repairTarget
            if (selected == null) startSearch() else adapter?.getRemoteDevice(selected)?.let(::requestCode)
        } else ui.status.setText(R.string.nearby_required)
    }
    private val enableRadio = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (adapter?.isEnabled == true) startSearch() else ui.status.setText(R.string.bluetooth_off)
    }
    private val bluetoothSettings = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (hasBluetoothAccess() && repairing) startSearch()
    }

    private val events = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (!hasBluetoothAccess()) return
            val device = IntentCompat.getParcelableExtra(intent, BluetoothDevice.EXTRA_DEVICE, BluetoothDevice::class.java)
            when (intent.action) {
                BluetoothDevice.ACTION_FOUND -> if (searching && device != null) {
                    if (!pairAfterRestart) listDevice(device)
                    else if (device.address == repairTarget) {
                        searching = false
                        adapter?.cancelDiscovery()
                        stopService(Intent(this@MainActivity, BridgeService::class.java))
                        ui.status.setText(R.string.approve_repair)
                        repair?.pairClassic(device)
                    }
                }
                BluetoothAdapter.ACTION_DISCOVERY_FINISHED -> if (searching) finishDiscovery()
                BluetoothDevice.ACTION_BOND_STATE_CHANGED -> if (device != null && device.address == pending) {
                    when (device.bondState) {
                        BluetoothDevice.BOND_BONDED -> select(device)
                        BluetoothDevice.BOND_NONE -> {
                            pending = null
                            ui.find.isEnabled = true
                            ui.status.setText(R.string.pairing_cancelled)
                        }
                    }
                }
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ui = ActivityMainBinding.inflate(layoutInflater)
        setContentView(ui.root)
        repair = adapter?.let { RepairClient(it, this) }
        pending = savedInstanceState?.getString("pairing")
        repairing = savedInstanceState?.getBoolean("repairing") == true
        repairTarget = savedInstanceState?.getString("repairTarget")
        pairAfterRestart = savedInstanceState?.getBoolean("pairAfterRestart") == true
        ContextCompat.registerReceiver(this, events, IntentFilter().apply {
            addAction(BluetoothDevice.ACTION_FOUND)
            addAction(BluetoothDevice.ACTION_BOND_STATE_CHANGED)
            addAction(BluetoothAdapter.ACTION_DISCOVERY_FINISHED)
        }, ContextCompat.RECEIVER_EXPORTED)
        showSelected()
        if (pairAfterRestart) showPairAction()
        ui.find.setOnClickListener {
            if (pairAfterRestart && hasBluetoothAccess()) {
                val radio = adapter ?: return@setOnClickListener
                // Wait for the selected Pi to be back in Classic pairing mode after its restart.
                searching = radio.isDiscovering || radio.startDiscovery()
                ui.find.isEnabled = !searching
                ui.status.setText(if (searching) R.string.repair_connecting else R.string.repair_pair_failed)
            } else begin(false)
        }
        ui.repair.setOnClickListener { begin(true) }
        ui.switchDisplay.setOnClickListener { begin(false) }
        ui.signals.setOnClickListener { startActivity(Intent(this, VehicleSignalsActivity::class.java)) }
    }

    private fun begin(recover: Boolean) {
        statusJob?.cancel()
        showUpdate(null)
        ui.diagnostics.root.isVisible = false
        ui.status.setCompoundDrawablesRelativeWithIntrinsicBounds(0, 0, 0, 0)
        repair?.close()
        repairing = recover
        pairAfterRestart = false
        repairTarget = null
        ui.find.setText(R.string.find_display)
        val access = permissions.toMutableList()
        if (recover) access.add(Manifest.permission.BLUETOOTH_ADVERTISE)
        if (!recover || BridgeSettings.address(this) == null) {
            access.addAll(PropertyCatalog.pairingPermissions.filter {
                packageManager.permissionProtection(it) == PermissionInfo.PROTECTION_DANGEROUS
            })
        }
        val needed = access.filter {
            checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED
        }
        if (needed.isEmpty()) startSearch() else requestAccess.launch(needed.toTypedArray())
    }

    override fun onResume() {
        super.onResume()
        if (hasBluetoothAccess()) pending?.let { address ->
            adapter?.bondedDevices?.firstOrNull { it.address == address }?.let(::select)
        }
        if (!pairAfterRestart) BridgeService.start(this)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putString("pairing", pending)
        outState.putBoolean("repairing", repairing)
        outState.putString("repairTarget", repairTarget)
        outState.putBoolean("pairAfterRestart", pairAfterRestart)
        super.onSaveInstanceState(outState)
    }

    private fun hasBluetoothAccess() = permissions.all { checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }

    private fun canAdvertise() = checkSelfPermission(Manifest.permission.BLUETOOTH_ADVERTISE) ==
        PackageManager.PERMISSION_GRANTED

    private fun startSearch() {
        val radio = adapter ?: return ui.status.setText(R.string.bluetooth_off)
        if (!radio.isEnabled) {
            enableRadio.launch(Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE))
            return
        }
        ui.devices.removeAllViews()
        listed.clear()
        pending = null
        if (repairing) {
            searching = false
            if (radio.isDiscovering) radio.cancelDiscovery()
            ui.find.isEnabled = true
            if (!packageManager.hasSystemFeature(PackageManager.FEATURE_BLUETOOTH_LE) ||
                radio.bluetoothLeAdvertiser == null) return failed(R.string.no_ble)
            val saved = BridgeSettings.address(this)
            val old = radio.bondedDevices.firstOrNull { it.address == (repairTarget ?: saved) }
            if (old != null) return forgetFirst(old)
            ui.status.setText(R.string.repair_search)
            repair?.search()
            return
        }
        radio.bondedDevices.forEach(::listDevice)
        searching = radio.isDiscovering || radio.startDiscovery()
        if (searching) {
            ui.find.isEnabled = false
            ui.status.setText(R.string.searching)
        } else finishDiscovery(R.string.search_failed)
    }

    private fun finishDiscovery(emptyMessage: Int = R.string.none_found) {
        searching = false
        ui.find.isEnabled = true
        if (pairAfterRestart) return ui.status.setText(R.string.repair_pair_failed)
        // After a reinstall the Pi can be the only device that remembers the pairing.
        val lookForRecovery = BridgeSettings.address(this) == null &&
            packageManager.hasSystemFeature(PackageManager.FEATURE_BLUETOOTH_LE)
        ui.status.setText(when {
            listed.isNotEmpty() -> R.string.select_display
            lookForRecovery -> R.string.searching
            else -> emptyMessage
        })
        if (lookForRecovery) repair?.search()
    }

    private fun listDevice(device: BluetoothDevice) {
        val name = device.name ?: return
        if (!isDisplay(name)) return
        choice(device, name) { pair(device) }
    }

    private fun isDisplay(name: String?) = name?.startsWith(BridgeSettings.DISPLAY_NAME + " ") == true

    private fun choice(device: BluetoothDevice, name: String, action: () -> Unit) {
        val existing = listed[device.address]
        if (existing?.text == name) return
        val choice = existing ?: DisplayChoiceBinding.inflate(layoutInflater, ui.devices, false).root.also {
            listed[device.address] = it
            ui.devices.addView(it)
        }
        choice.text = name
        choice.setOnClickListener { action() }
        ui.status.setText(R.string.select_display)
    }

    override fun found(device: BluetoothDevice, name: String) {
        if (!repairing && device.bondState == BluetoothDevice.BOND_BONDED) {
            listDevice(device)
            return
        }
        val label = if (repairing) name else getString(R.string.repair_named_display, name)
        choice(device, label) {
            ui.devices.removeAllViews()
            repairing = true
            if (device.bondState == BluetoothDevice.BOND_BONDED) {
                if (device.address == BridgeSettings.address(this) || isDisplay(device.name)) forgetFirst(device)
                else failed(R.string.repair_failed)
            } else requestCode(device)
        }
    }

    private fun requestCode(device: BluetoothDevice) {
        repairTarget = device.address
        if (canAdvertise()) {
            ui.status.setText(R.string.repair_read_code)
            repair?.connect(device)
        } else {
            repair?.close()
            requestAccess.launch(arrayOf(Manifest.permission.BLUETOOTH_ADVERTISE))
        }
    }

    override fun scanFinished() {
        ui.status.setText(when {
            listed.isNotEmpty() -> R.string.select_display
            repairing -> R.string.no_repair_display
            else -> R.string.none_found
        })
    }

    private fun forgetFirst(device: BluetoothDevice) {
        repair?.close()
        repairTarget = device.address
        val message = getString(R.string.forget_first, device.name ?: BridgeSettings.DISPLAY_NAME)
        ui.status.text = message
        dialog = AlertDialog.Builder(this).setTitle(R.string.repair_display).setMessage(message)
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(R.string.bluetooth_settings) { _, _ ->
                try {
                    bluetoothSettings.launch(Intent(Settings.ACTION_BLUETOOTH_SETTINGS))
                } catch (_: ActivityNotFoundException) {
                    ui.status.text = message
                }
            }.show()
    }

    override fun prompt(retry: Boolean) {
        val field = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_NUMBER
            filters = arrayOf(InputFilter.LengthFilter(6))
            isSingleLine = true
            hint = getString(R.string.six_digits)
        }
        val prompt = AlertDialog.Builder(this).setTitle(R.string.repair_code)
            .setMessage(if (retry) R.string.wrong_code else R.string.enter_code).setView(field)
            .setNegativeButton(android.R.string.cancel) { _, _ -> failed(R.string.repair_cancelled) }
            .setPositiveButton(R.string.repair_display, null)
            .setOnCancelListener { failed(R.string.repair_cancelled) }.show()
        dialog = prompt
        prompt.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val digits = field.text.toString()
            if (digits.length == 6 && digits.all { it in '0'..'9' }) {
                prompt.dismiss()
                ui.status.setText(R.string.repair_connecting)
                repair?.submit(digits)
            } else field.error = getString(R.string.six_digits)
        }
    }

    override fun accepted() {
        pairAfterRestart = true
        showPairAction()
    }

    private fun showPairAction() {
        ui.status.setText(R.string.repair_accepted)
        ui.find.setText(R.string.pair_display)
        ui.find.isEnabled = true
        ui.repair.isVisible = true
    }

    override fun paired(device: BluetoothDevice) = select(device)

    override fun failed(message: Int) {
        repair?.close()
        dialog?.dismiss()
        if (repairing) ui.status.setText(message) else scanFinished()
        ui.find.isEnabled = true
    }

    private fun pair(device: BluetoothDevice) {
        searching = false
        repair?.close()
        adapter?.cancelDiscovery()
        ui.devices.removeAllViews()
        if (device.bondState == BluetoothDevice.BOND_BONDED) {
            select(device)
            return
        }
        pending = device.address
        ui.find.isEnabled = false
        ui.status.setText(R.string.confirm_pair)
        if (device.bondState != BluetoothDevice.BOND_BONDING && !device.createBond()) {
            pending = null
            ui.find.isEnabled = true
            ui.status.setText(R.string.pairing_cancelled)
        }
    }

    private fun select(device: BluetoothDevice) {
        pending = null
        repairing = false
        pairAfterRestart = false
        repairTarget = null
        ui.find.setText(R.string.find_display)
        BridgeSettings.select(this, device.address)
        BridgeService.start(this)
        ui.devices.removeAllViews()
        showSelected()
    }

    private fun showSelected() {
        ui.find.isEnabled = true
        val address = BridgeSettings.address(this)
        ui.repair.isVisible = address != null
        if (address == null || !hasBluetoothAccess() || repairing || pending != null) {
            ui.status.setText(R.string.setup_hint)
            return
        }
        val name = adapter?.bondedDevices?.firstOrNull { it.address == address }?.name ?: BridgeSettings.DISPLAY_NAME
        ui.diagnostics.root.isVisible = true
        if (resources.configuration.screenWidthDp < 760) ui.diagnostics.root.orientation = LinearLayout.VERTICAL
        statusJob?.cancel()
        statusJob = lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.RESUMED) {
                launch {
                    BridgeClient.connection.map { (it as? DisplayLink.Connected)?.update }
                        .distinctUntilChanged().collectLatest { update ->
                            if (update == null) return@collectLatest showUpdate(null)
                            try {
                                update.status.collect { showUpdate(update) }
                            } finally {
                                update.leaveSetup()
                                updatePrompt?.dismiss()
                            }
                        }
                }
                BridgeClient.connection.collectLatest { link ->
                    showLink(name, link)
                    while (isActive) {
                        showUptime()
                        if (link == DisplayLink.Paused) break
                        delay(1000)
                    }
                }
            }
        }
    }

    private fun showUpdate(update: DashboardUpdate?) {
        val status = update?.status?.value
        val actionable = status?.actionable == true
        val busy = status?.busy == true
        ui.find.isVisible = update == null
        ui.switchDisplay.isVisible = update != null && !busy
        ui.repair.isVisible = !busy && (update != null || BridgeSettings.address(this) != null)
        ui.update.isVisible = actionable
        if (!actionable) updatePrompt?.dismiss()
        ui.updateStatus.text = when (status?.phase) {
            DashboardUpdate.Phase.Unavailable -> getString(R.string.update_unavailable)
            DashboardUpdate.Phase.ParkRequired -> getString(R.string.update_park)
            DashboardUpdate.Phase.Sending -> getString(R.string.update_sending, status.percent)
            DashboardUpdate.Phase.Checking -> getString(R.string.update_checking)
            DashboardUpdate.Phase.Saving -> getString(R.string.update_saving)
            DashboardUpdate.Phase.Confirming -> getString(R.string.update_confirming)
            DashboardUpdate.Phase.Saved -> getString(R.string.update_saved)
            DashboardUpdate.Phase.Current -> getString(R.string.update_current)
            DashboardUpdate.Phase.StartFailed -> getString(R.string.update_start_failed)
            DashboardUpdate.Phase.Failed -> getString(R.string.update_failed)
            else -> null
        }
        ui.updateStatus.isVisible = ui.updateStatus.text.isNotEmpty()
        if (actionable && update != null) {
            ui.update.setText(if (status.phase == DashboardUpdate.Phase.Failed) R.string.update_retry else R.string.update_display)
            ui.update.setOnClickListener {
                updatePrompt = AlertDialog.Builder(this, R.style.UpdateDialog)
                    .setView(R.layout.update_prompt)
                    .setNegativeButton(android.R.string.cancel, null)
                    .setPositiveButton(R.string.update_install) { _, _ -> update.confirm() }
                    .show()
            }
        }
    }

    private fun showLink(name: String, link: DisplayLink) = with(ui.diagnostics) {
        val connected = link as? DisplayLink.Connected
        val dot = if (connected == null) 0 else R.drawable.connected_dot
        ui.status.setCompoundDrawablesRelativeWithIntrinsicBounds(dot, 0, 0, 0)
        ui.status.text = if (connected == null) getString(link.label) else getString(R.string.connected_display, name)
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

    override fun onDestroy() {
        repair?.close()
        dialog?.dismiss()
        unregisterReceiver(events)
        if (searching && hasBluetoothAccess()) adapter?.cancelDiscovery()
        super.onDestroy()
    }
}
