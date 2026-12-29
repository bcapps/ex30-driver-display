package com.ex30companion

import java.nio.ByteBuffer
import java.security.MessageDigest
import java.util.Base64
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

/** One transaction per bonded connection. Only the snapshot writer emits commands. */
internal class DashboardUpdate private constructor(private val bytes: ByteArray, private val build: Int?) {
    // Even an app without a bundled update can ask which build is running.
    constructor() : this(byteArrayOf(), null)

    enum class Phase {
        Probing, Unavailable, NoPackage, Current, ParkRequired, Available, Sending, Checking, Saving,
        Confirming, Saved, Failed, StartFailed
    }

    data class Status(val phase: Phase, val percent: Int = 0, val activeBuild: Int? = null) {
        val writing get() = phase == Phase.Saving || phase == Phase.Confirming
        val busy get() = phase == Phase.Sending || phase == Phase.Checking || writing
        val actionable get() = phase == Phase.Available || phase == Phase.Failed
    }

    private val progress = MutableStateFlow(Status(Phase.Probing))
    val status = progress.asStateFlow()
    private val phase get() = progress.value.phase
    private val digest by lazy {
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
    }
    private var sent = 0
    private var acknowledged = 0
    private var deadline = 0L
    private var ready = false
    private var cancel = false

    private fun setPhase(phase: Phase, percent: Int = 0) {
        progress.value = progress.value.copy(phase = phase, percent = percent)
    }

    @Synchronized fun confirm() {
        if (!progress.value.actionable) return
        sent = 0
        acknowledged = 0
        ready = false
        deadline = 0L
        setPhase(Phase.Sending)
    }

    @Synchronized fun leaveSetup() {
        if (phase == Phase.Sending || phase == Phase.Checking) {
            cancel = true
            setPhase(Phase.Available)
        }
    }

    @Synchronized fun reply(kind: String, active: Int, saved: Int, offset: Int, hash: String) {
        when (kind) {
            "info", "start_failed" -> {
                if (progress.value.activeBuild != null && !progress.value.writing) return
                if (active < 0 || saved < active) return
                val next = when {
                    build == null -> Phase.NoPackage
                    kind == "start_failed" && saved >= build -> Phase.StartFailed
                    active >= build -> Phase.Current
                    saved >= build -> Phase.Saved
                    progress.value.writing -> Phase.Failed
                    else -> Phase.ParkRequired
                }
                progress.value = Status(next, activeBuild = active)
            }
            "next" -> if (phase == Phase.Sending && offset == sent) acknowledged = offset
            "ready" -> if (phase == Phase.Checking && hash == digest) ready = true
            "rejected" -> if (progress.value.busy) setPhase(Phase.Failed)
        }
    }

    // A null result leaves the regular telemetry cadence alone.
    @Synchronized fun next(parked: Boolean, now: Long): Map<String, Any>? {
        if (cancel) {
            cancel = false
            return mapOf("update" to "cancel")
        }
        if (phase == Phase.Probing || progress.value.writing) {
            if (now < deadline) return null
            if (phase == Phase.Probing && deadline != 0L) {
                setPhase(if (build == null) Phase.NoPackage else Phase.Unavailable)
                return null
            }
            // A lost save receipt is ambiguous. Only ask which version is on disk.
            if (progress.value.writing) setPhase(Phase.Confirming)
            deadline = now + 5_000
            return mapOf("update" to "check")
        }
        if (phase == Phase.ParkRequired && parked) setPhase(Phase.Available)
        if (!parked && (progress.value.actionable || progress.value.busy)) {
            val busy = progress.value.busy
            setPhase(Phase.ParkRequired)
            return if (busy) mapOf("update" to "cancel") else null
        }
        if (!progress.value.busy) return null
        if (deadline != 0L && now >= deadline) {
            setPhase(Phase.Failed)
            return mapOf("update" to "cancel")
        }
        if (phase == Phase.Checking) {
            if (!ready) return null
            setPhase(Phase.Saving)
            deadline = now + 32_000
            return mapOf("update" to "save", "digest" to digest)
        }
        if (acknowledged != sent) return null
        val start = sent
        sent = minOf(start + 1536, bytes.size)
        deadline = now + if (sent == bytes.size) 12_000 else 5_000
        if (sent == bytes.size) setPhase(Phase.Checking)
        else setPhase(Phase.Sending, start * 100 / bytes.size)
        return mapOf("update" to "part", "offset" to start,
            "data" to Base64.getEncoder().encodeToString(bytes.copyOfRange(start, sent)))
    }

    companion object {
        private const val MAX_BYTES = 65536

        fun from(bytes: ByteArray): DashboardUpdate? {
            if (bytes.size !in 77..MAX_BYTES) return null
            val header = ByteBuffer.wrap(bytes)
            if (header.int != 0x45584431) return null // EXD1
            val build = header.int
            if (build <= 0 || header.int != bytes.size) return null
            return DashboardUpdate(bytes, build)
        }
    }
}
