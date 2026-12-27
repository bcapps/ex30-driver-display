package com.ex30companion

import android.content.Intent
import android.content.pm.ApplicationInfo
import androidx.car.app.CarAppService
import androidx.car.app.CarContext
import androidx.car.app.Screen
import androidx.car.app.Session
import androidx.car.app.model.Action
import androidx.car.app.model.Pane
import androidx.car.app.model.PaneTemplate
import androidx.car.app.model.Row
import androidx.car.app.model.Template
import androidx.car.app.validation.HostValidator
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch

/** The car host shows one status line. Pairing and diagnostics stay in parked setup. */
class Ex30CarAppService : CarAppService() {

    override fun createHostValidator(): HostValidator =
        if (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0) {
            HostValidator.ALLOW_ALL_HOSTS_VALIDATOR
        } else {
            HostValidator.Builder(applicationContext)
                .addAllowedHosts(androidx.car.app.R.array.hosts_allowlist_sample)
                .build()
        }

    override fun onCreateSession(): Session = Ex30Session()
}

private class Ex30Session : Session() {
    override fun onCreateScreen(intent: Intent): Screen = Ex30Screen(carContext)
}

private class Ex30Screen(carContext: CarContext) : Screen(carContext) {
    init {
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                BridgeClient.connection.map { it.label }.distinctUntilChanged().collect { invalidate() }
            }
        }
    }

    override fun onGetTemplate(): Template {
        val appName = carContext.getString(R.string.app_name)
        val status = if (BridgeSettings.address(carContext) == null) {
            carContext.getString(R.string.open_app_to_pair, appName)
        } else carContext.getString(BridgeClient.connection.value.label)
        val pane = Pane.Builder().addRow(Row.Builder().setTitle(appName).addText(status).build()).build()
        return PaneTemplate.Builder(pane)
            .setHeaderAction(Action.APP_ICON)
            .build()
    }
}
