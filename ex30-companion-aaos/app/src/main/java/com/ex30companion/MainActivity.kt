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
import android.widget.EditText
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.app.AlertDialog
import androidx.core.content.ContextCompat
import com.ex30companion.databinding.ActivityMainBinding
import com.ex30companion.databinding.DisplayChoiceBinding

/** A parked setup screen. Only an explicit selection can create a new bond. */
@SuppressLint("MissingPermission")
class MainActivity : AppCompatActivity(), RepairClient.Listener {
    private lateinit var ui: ActivityMainBinding
    private val adapter get() = getSystemService(BluetoothManager::class.java).adapter
    private val listed = mutableSetOf<String>()
    private var pending: String? = null
    private var searching = false
    private var repairing = false
    private var repair: RepairClient? = null
    private var repairTarget: String? = null
    private var pairAfterRestart = false
    private var dialog: AlertDialog? = null
    private val permissions = listOf(Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.BLUETOOTH_SCAN)

    private val requestAccess = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        if (hasBluetoothAccess() && (!repairing ||
                checkSelfPermission(Manifest.permission.BLUETOOTH_ADVERTISE) == PackageManager.PERMISSION_GRANTED)) {
            startSearch()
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
            @Suppress("DEPRECATION")
            val device = intent.getParcelableExtra<BluetoothDevice>(BluetoothDevice.EXTRA_DEVICE)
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
                BluetoothAdapter.ACTION_DISCOVERY_FINISHED -> if (searching) {
                    searching = false
                    ui.find.isEnabled = true
                    ui.status.setText(when {
                        pairAfterRestart -> R.string.repair_pair_failed
                        listed.isEmpty() -> R.string.none_found
                        else -> R.string.select_display
                    })
                }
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
                repair = RepairClient(radio, this)
                // Wait for the selected Pi to be back in Classic pairing mode after its restart.
                searching = radio.isDiscovering || radio.startDiscovery()
                ui.find.isEnabled = !searching
                ui.status.setText(if (searching) R.string.repair_connecting else R.string.repair_pair_failed)
            } else begin(false)
        }
        ui.repair.setOnClickListener { begin(true) }
    }

    private fun begin(recover: Boolean) {
        repair?.close()
        repairing = recover
        pairAfterRestart = false
        repairTarget = null
        ui.find.setText(R.string.find_display)
        val access = permissions.toMutableList()
        if (recover) access.add(Manifest.permission.BLUETOOTH_ADVERTISE)
        if (!recover || BridgeSettings.address(this) == null) {
            access.addAll(PropertyCatalog.dangerousPermissions.filter(::isRuntimePermission))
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

    override fun onSaveInstanceState(state: Bundle) {
        state.putString("pairing", pending)
        state.putBoolean("repairing", repairing)
        state.putString("repairTarget", repairTarget)
        state.putBoolean("pairAfterRestart", pairAfterRestart)
        super.onSaveInstanceState(state)
    }

    private fun hasBluetoothAccess() = permissions.all { checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }

    private fun isRuntimePermission(name: String): Boolean = try {
        packageManager.getPermissionInfo(name, 0).protection == PermissionInfo.PROTECTION_DANGEROUS
    } catch (_: PackageManager.NameNotFoundException) {
        false
    }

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
            if (!packageManager.hasSystemFeature(PackageManager.FEATURE_BLUETOOTH_LE)) return failed(R.string.no_ble)
            val saved = BridgeSettings.address(this)
            val old = radio.bondedDevices.firstOrNull { it.address == (repairTarget ?: saved) }
            if (old != null) return forgetFirst(old)
            ui.status.setText(R.string.repair_search)
            repair = RepairClient(radio, this).also { it.search() }
            return
        }
        radio.bondedDevices.forEach(::listDevice)
        searching = radio.isDiscovering || radio.startDiscovery()
        ui.find.isEnabled = !searching
        ui.status.setText(when {
            searching -> R.string.searching
            listed.isNotEmpty() -> R.string.select_display
            else -> R.string.search_failed
        })
    }

    private fun listDevice(device: BluetoothDevice) {
        val name = device.name ?: return
        if (!isDisplay(name)) return
        choice(device, name) { pair(device) }
    }

    private fun isDisplay(name: String?) = name == BridgeSettings.DISPLAY_NAME ||
        name?.startsWith(BridgeSettings.DISPLAY_NAME + " ") == true

    private fun choice(device: BluetoothDevice, name: String, action: () -> Unit) {
        if (!listed.add(device.address)) return
        val choice = DisplayChoiceBinding.inflate(layoutInflater, ui.devices, false).root
        choice.text = name
        choice.setOnClickListener { action() }
        ui.devices.addView(choice)
    }

    override fun found(device: BluetoothDevice, name: String) = choice(device, name) {
        ui.devices.removeAllViews()
        if (device.bondState == BluetoothDevice.BOND_BONDED) {
            if (device.address == BridgeSettings.address(this) || isDisplay(device.name)) forgetFirst(device)
            else failed(R.string.repair_failed)
        } else {
            repairTarget = device.address
            ui.status.setText(R.string.repair_read_code)
            repair?.connect(device)
        }
    }

    override fun scanFinished() {
        ui.status.setText(if (listed.isEmpty()) R.string.no_repair_display else R.string.select_display)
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
    }

    override fun paired(device: BluetoothDevice) = select(device)

    override fun failed(message: Int) {
        repair?.close()
        dialog?.dismiss()
        ui.status.setText(message)
        ui.find.isEnabled = true
    }

    private fun pair(device: BluetoothDevice) {
        searching = false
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
        if (address != null && hasBluetoothAccess()) {
            val device = adapter?.bondedDevices?.firstOrNull { it.address == address }
            if (device != null) {
                ui.status.text = getString(R.string.saved_display, device.name ?: BridgeSettings.DISPLAY_NAME)
                return
            }
        }
        ui.status.setText(R.string.setup_hint)
    }

    override fun onDestroy() {
        repair?.close()
        dialog?.dismiss()
        unregisterReceiver(events)
        if (searching && hasBluetoothAccess()) adapter?.cancelDiscovery()
        super.onDestroy()
    }
}
