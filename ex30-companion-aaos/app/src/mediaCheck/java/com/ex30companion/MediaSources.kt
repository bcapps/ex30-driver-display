package com.ex30companion

import android.content.ComponentName
import android.content.Context
import android.media.browse.MediaBrowser
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.callbackFlow

/** A media app can choose to give this client its own session token directly. */
internal fun Context.browse(source: ComponentName) = callbackFlow<List<MediaController>> {
    lateinit var browser: MediaBrowser
    val callback = object : MediaBrowser.ConnectionCallback() {
        override fun onConnected() {
            trySend(listOf(MediaController(this@browse, browser.sessionToken)))
        }

        override fun onConnectionSuspended() {
            trySend(emptyList())
        }

        override fun onConnectionFailed() {
            trySend(emptyList())
        }
    }
    browser = MediaBrowser(this@browse, source, callback, null)
    browser.connect()
    awaitClose { browser.disconnect() }
}

/** Android checks notification access when listing sessions for the current user. */
internal fun Context.activeSessions() = callbackFlow<List<MediaController>> {
    val manager = getSystemService(MediaSessionManager::class.java)
    val access = ComponentName(this@activeSessions, CheckListener::class.java)
    val listener = MediaSessionManager.OnActiveSessionsChangedListener { trySend(it.orEmpty()) }
    manager.addOnActiveSessionsChangedListener(listener, access)
    try {
        trySend(manager.getActiveSessions(access))
        awaitClose()
    } finally {
        manager.removeOnActiveSessionsChangedListener(listener)
    }
}
