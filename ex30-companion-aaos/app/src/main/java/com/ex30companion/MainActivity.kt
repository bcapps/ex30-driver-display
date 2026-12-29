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
import android.widget.Button
import android.widget.LinearLayout
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.StringRes
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AlertDialog
import androidx.core.content.ContextCompat
import androidx.core.content.IntentCompat
import androidx.core.view.isVisible
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.ex30companion.DashboardUpdate.Phase
import com.ex30companion.databinding.ActivityMainBinding
import com.ex30companion.databinding.DisplayChoiceBinding
import com.ex30companion.databinding.SetupPromptBinding
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.distinctUntilChangedBy
import kotlinx.coroutines.launch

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

    private val reconnectAccess = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        if (hasBluetoothAccess()) showSelected()
    }
    private val requestAccess = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        if (hasBluetoothAccess() && (!repairing || canAdvertise())) {
            val selected = repairTarget
            if (selected == null) startSearch() else adapter?.getRemoteDevice(selected)?.let(::requestCode)
        } else {
            showSearchAction()
            ui.status.setText(R.string.nearby_required)
        }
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
                        ui.status.setText(R.string.confirm_pair)
                        repair?.pairClassic(device)
                    }
                }
                BluetoothAdapter.ACTION_DISCOVERY_FINISHED -> if (searching) finishDiscovery()
                BluetoothDevice.ACTION_BOND_STATE_CHANGED -> if (device != null && device.address == pending) {
                    when (device.bondState) {
                        BluetoothDevice.BOND_BONDED -> select(device)
                        BluetoothDevice.BOND_NONE -> {
                            pending = null
                            showSearchAction()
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
        if (resources.configuration.screenWidthDp < 560) ui.displayActions.orientation = LinearLayout.VERTICAL
        if (pairAfterRestart) showPairAction() else showSelected()
        ui.repair.setOnClickListener { begin(true) }
        ui.switchDisplay.setOnClickListener { begin(false) }
        ui.moreInfo.setOnClickListener { startActivity(Intent(this, MoreInfoActivity::class.java)) }
    }

    private fun begin(recover: Boolean) {
        statusJob?.cancel()
        repair?.close()
        repairing = recover
        pairAfterRestart = false
        repairTarget = null
        showSearchAction()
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
            if (!packageManager.hasSystemFeature(PackageManager.FEATURE_BLUETOOTH_LE) ||
                radio.bluetoothLeAdvertiser == null) return failed(R.string.no_ble)
            val saved = BridgeSettings.address(this)
            val old = radio.bondedDevices.firstOrNull { it.address == (repairTarget ?: saved) }
            if (old != null) return forgetFirst(old)
            ui.status.setText(R.string.repair_search)
            ui.primary.isEnabled = false
            repair?.search()
            return
        }
        radio.bondedDevices.forEach(::listDevice)
        searching = radio.isDiscovering || radio.startDiscovery()
        if (searching) {
            ui.primary.isEnabled = false
            ui.status.setText(R.string.searching)
        } else finishDiscovery(R.string.search_failed)
    }

    private fun finishDiscovery(emptyMessage: Int = R.string.none_found) {
        searching = false
        ui.primary.isEnabled = true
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
        ui.primary.isVisible = false
        ui.switchDisplay.isVisible = true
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
        ui.primary.isEnabled = true
        ui.status.setText(when {
            listed.isNotEmpty() -> R.string.select_display
            repairing -> R.string.no_repair_display
            else -> R.string.none_found
        })
    }

    private fun promptView(message: CharSequence) = SetupPromptBinding.inflate(layoutInflater).apply {
        instructions.text = message
    }

    private fun forgetFirst(device: BluetoothDevice) {
        repair?.close()
        repairTarget = device.address
        val message = getString(R.string.forget_first, device.name ?: BridgeSettings.displayName(device.address))
        ui.status.text = message
        dialog = AlertDialog.Builder(this, R.style.SetupDialog)
            .setView(promptView(message).root)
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
        val content = promptView(getString(if (retry) R.string.wrong_code else R.string.enter_code))
        val field = content.code
        field.isVisible = true
        val prompt = AlertDialog.Builder(this, R.style.SetupDialog)
            .setView(content.root)
            .setNegativeButton(android.R.string.cancel) { _, _ -> failed(R.string.repair_cancelled) }
            .setPositiveButton(R.string.repair_display, null)
            .setOnCancelListener { failed(R.string.repair_cancelled) }.show()
        dialog = prompt
        prompt.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val digits = field.text.toString()
            if (digits.length == 6 && digits.all { it in '0'..'9' }) {
                prompt.dismiss()
                ui.status.setText(R.string.connecting)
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
        ui.switchDisplay.isVisible = false
        ui.repair.setText(R.string.start_over)
        ui.repair.isVisible = true
        showPrimary(R.string.pair_display) {
            if (!hasBluetoothAccess()) return@showPrimary begin(false)
            val radio = adapter ?: return@showPrimary
            // Wait for the selected Pi to be back in Classic pairing mode after its restart.
            searching = radio.isDiscovering || radio.startDiscovery()
            ui.primary.isEnabled = !searching
            ui.status.setText(if (searching) R.string.connecting else R.string.repair_pair_failed)
        }
    }

    override fun paired(device: BluetoothDevice) = select(device)

    override fun failed(message: Int) {
        repair?.close()
        dialog?.dismiss()
        if (!repairing) return scanFinished()
        if (pairAfterRestart) ui.primary.isEnabled = true else showSearchAction()
        ui.status.setText(message)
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
        ui.switchDisplay.isVisible = false
        ui.status.setText(R.string.confirm_pair)
        if (device.bondState != BluetoothDevice.BOND_BONDING && !device.createBond()) {
            pending = null
            showSearchAction()
            ui.status.setText(R.string.pairing_cancelled)
        }
    }

    private fun select(device: BluetoothDevice) {
        pending = null
        repairing = false
        pairAfterRestart = false
        repairTarget = null
        BridgeSettings.select(this, device.address)
        BridgeService.start(this)
        ui.devices.removeAllViews()
        showSelected()
    }

    private fun showPrimary(@StringRes label: Int, action: () -> Unit) = with(ui.primary) {
        setText(label)
        isEnabled = true
        isVisible = true
        setOnClickListener { action() }
    }

    private fun showSearchAction() {
        ui.displayStatus.isVisible = false
        ui.status.isVisible = true
        ui.switchDisplay.isVisible = repairing
        ui.repair.setText(R.string.repair_display)
        ui.repair.isVisible = !repairing && BridgeSettings.address(this) != null
        showPrimary(if (repairing) R.string.repair_display else R.string.find_display) { begin(repairing) }
    }

    private fun showSelected() {
        val address = BridgeSettings.address(this)
        if (address == null || repairing || pending != null) {
            showSearchAction()
            ui.status.setText(if (pending != null) R.string.confirm_pair else R.string.setup_hint)
            return
        }
        if (!hasBluetoothAccess()) {
            ui.status.setText(R.string.nearby_required)
            showPrimary(R.string.allow_nearby) { reconnectAccess.launch(permissions.toTypedArray()) }
            return
        }
        ui.repair.setText(R.string.repair_display)
        ui.displayName.text = BridgeSettings.displayName(address)
        statusJob?.cancel()
        statusJob = lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.RESUMED) {
                // A first speed reading on the same connection must not interrupt a transfer.
                BridgeClient.connection.distinctUntilChangedBy { (it as? DisplayLink.Connected)?.update ?: it }
                    .collectLatest(::showLink)
            }
        }
    }

    private suspend fun showLink(link: DisplayLink) {
        ui.displayStatus.isVisible = true
        ui.connection.setText(link.shortLabel)
        val dot = if (link is DisplayLink.Connected) R.drawable.connected_dot else 0
        ui.connection.setCompoundDrawablesRelativeWithIntrinsicBounds(dot, 0, 0, 0)
        if (link !is DisplayLink.Connected) return showActions(link)
        val update = link.update
        try {
            update.status.collect { showActions(link) }
        } finally {
            update.leaveSetup()
            updatePrompt?.dismiss()
        }
    }

    private fun showActions(link: DisplayLink) = with(ui) {
        val update = (link as? DisplayLink.Connected)?.update
        val state = update?.status?.value
        val busy = state?.busy == true
        moreInfo.isVisible = !busy
        switchDisplay.isVisible = !busy
        repair.isVisible = !busy && link != DisplayLink.Unpaired
        progress.isVisible = busy
        if (busy) showProgress(state)
        updateBadge.isVisible = state?.phase == Phase.Available || state?.phase == Phase.ParkRequired
        updateStatus.text = when (state?.phase) {
            Phase.Probing -> getString(R.string.update_probing)
            Phase.Current -> getString(R.string.update_current)
            else -> null
        }
        updateStatus.isVisible = updateStatus.text.isNotEmpty()
        status.text = when (state?.phase) {
            Phase.Unavailable -> getString(R.string.update_unavailable)
            Phase.ParkRequired -> getString(R.string.update_park)
            Phase.Saved -> getString(R.string.update_saved)
            Phase.StartFailed -> getString(R.string.update_start_failed)
            Phase.Failed -> getString(R.string.update_failed)
            else -> null
        }
        status.isVisible = status.text.isNotEmpty()
        if (state?.actionable != true) updatePrompt?.dismiss()
        when {
            link == DisplayLink.Unpaired -> showPrimary(R.string.repair_display) { begin(true) }
            link == DisplayLink.RadioOff -> showPrimary(R.string.enable_bluetooth) {
                startActivity(Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE))
            }
            state?.actionable == true -> {
                val title = if (state.phase == Phase.Failed) R.string.update_retry else R.string.update_display
                showPrimary(title) { confirmUpdate(update) }
            }
            else -> primary.isVisible = false
        }
    }

    private fun confirmUpdate(update: DashboardUpdate) {
        updatePrompt = AlertDialog.Builder(this, R.style.SetupDialog)
            .setView(promptView(getString(R.string.update_confirm)).root)
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton(R.string.update_install) { _, _ -> update.confirm() }
            .show()
    }

    private fun showProgress(status: DashboardUpdate.Status) = with(ui) {
        phase.setText(when (status.phase) {
            Phase.Sending -> R.string.update_sending
            Phase.Checking -> R.string.update_checking
            Phase.Saving -> R.string.update_saving
            else -> R.string.update_confirming
        })
        val sending = status.phase == Phase.Sending
        transfer.isIndeterminate = !sending
        percent.isVisible = sending
        if (sending) {
            transfer.progress = status.percent
            percent.text = getString(R.string.update_percent, status.percent)
        }
    }

    override fun onDestroy() {
        repair?.close()
        dialog?.dismiss()
        unregisterReceiver(events)
        if (searching && hasBluetoothAccess()) adapter?.cancelDiscovery()
        super.onDestroy()
    }
}
