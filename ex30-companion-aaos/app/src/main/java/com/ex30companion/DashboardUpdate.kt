package com.ex30companion

import java.nio.ByteBuffer
import java.security.MessageDigest
import java.util.Base64
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

/** The bonded snapshot writer owns the transfer, including the final Park check. */
internal class DashboardUpdate private constructor(private val bytes: ByteArray, private val build: Int?) {
    // Even an app without a bundled update can ask which build is running.
    constructor() : this(byteArrayOf(), null)

    enum class Phase {
        Probing, Unavailable, NoPackage, Current, ParkRequired, Sending, Checking, Saving,
        Confirming, Saved, Retrying, Failed, StartFailed
    }

    data class Status(val phase: Phase, val percent: Int = 0, val activeBuild: Int? = null) {
        val writing get() = phase == Phase.Saving || phase == Phase.Confirming
        val busy get() = phase == Phase.Sending || phase == Phase.Checking || writing
        val canRetry get() = phase == Phase.Failed || phase == Phase.Unavailable
    }

    private val progress = MutableStateFlow(Status(Phase.Probing))
    val status = progress.asStateFlow()
    private val phase get() = progress.value.phase
    private val digest by lazy {
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
    }
    private var sent = 0
    private var acknowledged = false
    private var deadline = 0L
    private var retried = false

    private fun setPhase(phase: Phase, percent: Int = 0) {
        progress.value = progress.value.copy(phase = phase, percent = percent)
    }

    private fun fail(now: Long, reason: Phase = Phase.Failed) {
        if (build == null) return setPhase(Phase.NoPackage)
        if (retried) return setPhase(reason)
        retried = true
        deadline = now + 5_000
        setPhase(Phase.Retrying)
    }

    // Every attempt starts by checking the slots, even if the save receipt was lost.
    private fun probe() {
        deadline = 0L
        setPhase(Phase.Probing)
    }

    @Synchronized fun retry() {
        if (progress.value.canRetry) probe()
    }

    @Synchronized fun reply(kind: String, active: Int, saved: Int, offset: Int, hash: String, now: Long) {
        when (kind) {
            "info", "start_failed" -> {
                if (deadline == 0L || active < 0 || saved < active) return
                val late = phase == Phase.Retrying || phase == Phase.Unavailable || phase == Phase.NoPackage
                if (phase != Phase.Probing && !progress.value.writing && !late) return
                val next = when {
                    kind == "start_failed" && (build == null || saved >= build) -> Phase.StartFailed
                    build == null -> Phase.NoPackage
                    active >= build -> Phase.Current
                    saved >= build -> Phase.Saved
                    late -> return
                    progress.value.writing -> return fail(now)
                    else -> Phase.ParkRequired
                }
                progress.value = Status(next, activeBuild = active)
            }
            "next" -> if (phase == Phase.Sending && offset == sent) acknowledged = true
            "ready" -> if (phase == Phase.Checking && hash == digest) acknowledged = true
            "rejected" -> when {
                phase == Phase.Probing && deadline != 0L -> fail(now, Phase.Unavailable)
                progress.value.busy -> fail(now)
            }
        }
    }

    // A null result leaves the regular telemetry cadence alone.
    @Synchronized fun next(parked: Boolean, now: Long): Map<String, Any>? {
        if (phase == Phase.Retrying && now >= deadline) probe()
        if (phase == Phase.Probing || progress.value.writing) {
            if (now < deadline) return null
            if (deadline != 0L && phase != Phase.Saving) {
                fail(now, Phase.Unavailable)
                return null
            }
            // A lost save receipt is ambiguous. Only ask which version is on disk.
            if (phase == Phase.Saving) setPhase(Phase.Confirming)
            deadline = now + 5_000
            return mapOf("update" to "slots")
        }
        if (phase == Phase.ParkRequired) {
            if (!parked) return null
            sent = 0
            return sendPart(now)
        }
        if (!progress.value.busy) return null
        if (!parked || now >= deadline) {
            if (parked) fail(now) else setPhase(Phase.ParkRequired)
            return mapOf("update" to "cancel")
        }
        if (!acknowledged) return null
        if (phase == Phase.Checking) {
            setPhase(Phase.Saving)
            deadline = now + 32_000
            return mapOf("update" to "save", "digest" to digest)
        }
        return sendPart(now)
    }

    private fun sendPart(now: Long): Map<String, Any> {
        acknowledged = false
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
