package com.ex30companion

import android.content.ComponentName
import android.content.ContentResolver
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.PlaybackState
import android.net.Uri
import android.os.Bundle
import android.service.media.MediaBrowserService
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.graphics.scale
import androidx.core.view.isVisible
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.ex30companion.databinding.ActivityMediaCheckBinding
import com.ex30companion.databinding.MediaSessionBinding
import com.ex30companion.SignalObservations.media
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.IOException

/** Parked diagnostic. Show every active session so a paused player cannot mask another source. */
class MediaCheckActivity : AppCompatActivity() {
    private lateinit var ui: ActivityMediaCheckBinding

    private val selected = MutableStateFlow<ComponentName?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        ui = ActivityMediaCheckBinding.inflate(layoutInflater)
        setContentView(ui.root)
        ui.done.setOnClickListener { finish() }
        ui.clear.setOnClickListener {
            media.clear()
            finish()
        }
        ui.choose.setOnClickListener { chooseSource() }
        ui.access.setOnClickListener {
            if (selected.value != null) {
                selected.value = null
                return@setOnClickListener
            }
            openNotificationAccess(ui.status)
        }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.RESUMED) {
                selected.collectLatest { source -> watch(source) }
            }
        }
    }

    private fun chooseSource() {
        val sources = packageManager.queryIntentServices(Intent(MediaBrowserService.SERVICE_INTERFACE), 0)
            .filter { it.serviceInfo.exported }
            .sortedBy { it.loadLabel(packageManager).toString() }
        if (sources.isEmpty()) {
            media.status = "NO BROWSER SOURCES"
            ui.status.setText(R.string.media_no_sources)
            return
        }
        AlertDialog.Builder(this, R.style.SetupDialog)
            .setTitle(R.string.choose_source)
            .setItems(sources.map { it.loadLabel(packageManager) }.toTypedArray()) { _, index ->
                val info = sources[index].serviceInfo
                selected.value = ComponentName(info.packageName, info.name)
            }
            .show()
    }

    private suspend fun watch(source: ComponentName?) {
        val failure = source?.let { "DECLINED ${it.packageName.take(80)}" } ?: "ALL ACCESS OFF"
        ui.access.setText(if (source == null) R.string.notification_access else R.string.all_sessions)
        val unavailable = if (source == null) getString(R.string.media_access_off)
            else getString(R.string.media_declined, source.packageName)
        val updates = if (source == null) activeSessions() else {
            ui.status.text = getString(R.string.media_checking, source.packageName)
            browse(source)
        }
        try {
            updates.collectLatest { controllers ->
                ui.sessions.removeAllViews()
                media.status = when {
                    source != null && controllers.isEmpty() -> failure
                    source != null -> "DIRECT CONNECTED"
                    else -> "ALL SESSIONS ${controllers.size}"
                }
                ui.status.text = when {
                    source != null && controllers.isEmpty() -> unavailable
                    source != null -> getString(R.string.media_direct)
                    controllers.isEmpty() -> getString(R.string.media_no_sessions)
                    else -> getString(R.string.media_access_on)
                }
                coroutineScope { controllers.forEach { observe(it, if (source == null) "ALL" else "DIRECT") } }
            }
        } catch (_: SecurityException) {
            media.status = failure
            ui.status.text = unavailable
        } finally {
            ui.sessions.removeAllViews()
        }
    }

    private fun CoroutineScope.observe(controller: MediaController, route: String) = launch {
        val row = MediaSessionBinding.inflate(layoutInflater, ui.sessions, true)
        var artwork: Job? = null
        var result = MediaResult("$route ${controller.packageName.take(80)}", "UNKNOWN", false, false, "NONE")
        // Only compare metadata while this controller is on screen.
        var lastTitle: String? = null
        var lastCover: Bitmap? = null
        val callback = object : MediaController.Callback() {
            override fun onPlaybackStateChanged(state: PlaybackState?) {
                val label = when (val value = state?.state) {
                    PlaybackState.STATE_PLAYING -> getString(R.string.media_playing)
                    PlaybackState.STATE_PAUSED -> getString(R.string.media_paused)
                    PlaybackState.STATE_ERROR -> getString(R.string.media_error)
                    PlaybackState.STATE_BUFFERING -> getString(R.string.media_buffering)
                    PlaybackState.STATE_STOPPED -> getString(R.string.media_stopped)
                    null, PlaybackState.STATE_NONE -> getString(R.string.media_unknown)
                    else -> getString(R.string.media_other_state, value)
                }
                row.source.text = getString(R.string.media_source, label, controller.packageName)
                result = result.copy(playback = label.uppercase())
                media.record(result)
            }

            override fun onMetadataChanged(metadata: MediaMetadata?) {
                val title = metadata?.getString(MediaMetadata.METADATA_KEY_TITLE)
                    ?: metadata?.getString(MediaMetadata.METADATA_KEY_DISPLAY_TITLE)
                val artist = metadata?.getString(MediaMetadata.METADATA_KEY_ARTIST)
                    ?: metadata?.getString(MediaMetadata.METADATA_KEY_DISPLAY_SUBTITLE)
                row.track.text = listOfNotNull(title ?: getString(R.string.media_no_title), artist).joinToString(" · ")
                result = result.copy(title = !title.isNullOrBlank(), artist = !artist.isNullOrBlank(), art = "PENDING")
                media.record(result, trackChanged = result.title && lastTitle != null && lastTitle != title)
                if (result.title) lastTitle = title
                artwork?.cancel()
                artwork = launch {
                    val (kind, bitmap) = row.showArt(metadata)
                    val cover = bitmap?.scale(16, 16)
                    result = result.copy(art = kind)
                    media.record(result, coverChanged = cover != null && lastCover?.sameAs(cover) == false)
                    if (cover != null) lastCover = cover
                }
            }

            override fun onSessionDestroyed() {
                artwork?.cancel()
                media.record(result.copy(playback = "ENDED"))
                row.root.isVisible = false
            }
        }
        controller.registerCallback(callback)
        try {
            callback.onPlaybackStateChanged(controller.playbackState)
            callback.onMetadataChanged(controller.metadata)
            awaitCancellation()
        } finally {
            controller.unregisterCallback(callback)
        }
    }

    private suspend fun MediaSessionBinding.showArt(metadata: MediaMetadata?): Pair<String, Bitmap?> {
        art.setImageDrawable(null)
        art.isVisible = false
        val embedded = metadata?.getBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART)
            ?: metadata?.getBitmap(MediaMetadata.METADATA_KEY_ART)
            ?: metadata?.getBitmap(MediaMetadata.METADATA_KEY_DISPLAY_ICON)
        val uri = (metadata?.getString(MediaMetadata.METADATA_KEY_ALBUM_ART_URI)
            ?: metadata?.getString(MediaMetadata.METADATA_KEY_ART_URI)
            ?: metadata?.getString(MediaMetadata.METADATA_KEY_DISPLAY_ICON_URI))?.let(Uri::parse)
        val (kind, bitmap) = when {
            embedded != null -> {
                detail.setText(R.string.media_bitmap)
                "EMBEDDED" to embedded
            }
            uri == null -> {
                detail.setText(R.string.media_no_art)
                "NONE" to null
            }
            uri.scheme == ContentResolver.SCHEME_CONTENT || uri.scheme == ContentResolver.SCHEME_ANDROID_RESOURCE -> {
                detail.setText(R.string.media_art_loading)
                val image = readCover(uri)
                detail.setText(if (image == null) R.string.media_art_unreadable else R.string.media_uri)
                (if (image == null) "UNREADABLE" else "LOCAL") to image
            }
            else -> {
                detail.setText(R.string.media_art_skipped)
                "SKIPPED" to null
            }
        }
        art.setImageBitmap(bitmap)
        art.isVisible = bitmap != null
        return kind to bitmap
    }

    private suspend fun readCover(uri: Uri): Bitmap? = withContext(Dispatchers.IO) {
        try {
            ImageDecoder.decodeBitmap(ImageDecoder.createSource(contentResolver, uri)) { decoder, info, _ ->
                decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
                decoder.setTargetSampleSize((maxOf(info.size.width, info.size.height) / 128).coerceAtLeast(1))
            }
        } catch (_: IOException) {
            null
        } catch (_: RuntimeException) {
            null
        }
    }
}
