package org.pipcompanion.android

import android.app.NotificationManager
import android.content.Context
import android.media.AudioAttributes
import android.media.AudioManager
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import android.os.VibrationAttributes
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.provider.Settings
import org.json.JSONObject
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import java.util.concurrent.atomic.AtomicLong

// This worker owns its own hardware-free Purr; it never touches character/face
// state. One coalesced input slot bounds work if the motor service stalls.
internal class HapticOutput(context: Context,private val selfNoise:(Double)->Unit={}) {
    private data class Config(val active: Boolean = false, val enabled: Boolean = false,
        val strength: Double = .2, val mode: String = "breathing", val profile: String = "{}", val epoch: Long = 0,
        val boundUntil: Long = Long.MAX_VALUE)
    private data class Contact(val id: Long, val at: Long, val down: Boolean)
    private val vibrator = if (Build.VERSION.SDK_INT >= 31)
        context.getSystemService(VibratorManager::class.java).defaultVibrator else context.getSystemService(Vibrator::class.java)
    private val audio = context.getSystemService(AudioManager::class.java)
    private val notifications = context.getSystemService(NotificationManager::class.java)
    private val resolver = context.contentResolver
    private val thread = HandlerThread("Pip haptics").apply { start() }
    private val worker = Handler(thread.looper)
    private val config = AtomicReference(Config())
    private val input = AtomicReference<Contact?>(null)
    private val scheduled = AtomicBoolean(false)
    private val report = AtomicReference("{}")
    private var native = 0L
    private var seed = 1
    private var epoch = -1L
    private var last: Contact? = null
    private var started = 0L
    private var nextPulse = 0L
    private var legacyLease = 0L
    private var maskUntil = 0L
    private val sensorMaskUntil=AtomicLong(0)
    private var pulses = 0L
    private var lastCommand = 0L
    private var lastPulseEnd = 0L
    private var ticks = 0L
    private var checkAt = 0L
    private var publishAt = 0L
    private var systemAllowed = false
    private var fault: String? = null
    private var closed = false
    private val attributes = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANCE_SONIFICATION)
        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()
    fun configure(active: Boolean, enabled: Boolean, strength: Double, mode: String, profile: String, boundUntil: Long = Long.MAX_VALUE) {
        val old = config.get()
        val next = Config(active,enabled,strength,mode,profile,old.epoch,boundUntil)
        if (next != old) {
            synchronized(config) { config.set(next.copy(epoch=old.epoch+1)); input.set(null); vibrator.cancel() }
            wake()
        }
    }
    fun contact(id: Long, down: Boolean) {
        synchronized(config) { input.set(Contact(id,SystemClock.uptimeMillis(),down)) }; wake()
    }
    fun cancel() {
        synchronized(config) {
            val old = config.get(); config.set(old.copy(epoch=old.epoch+1)); input.set(null); vibrator.cancel()
        }
        wake()
    }
    fun inspect(): JSONObject {
        val value = JSONObject(report.get()); val now = SystemClock.uptimeMillis()
        val remaining = maxOf(0,sensorMaskUntil.get()-now)
        val c = config.get()
        value.put("active",remaining>0).put("masked",remaining>0).put("mask_remaining_ms",remaining)
            .put("foreground",c.active).put("enabled",c.enabled)
        if (value.has("remaining_bound_ms")) value.put("remaining_bound_ms",maxOf(0.0,
            value.optDouble("remaining_bound_ms",0.0)-(now-value.optLong("sampled_at_ms",now))))
        return value
    }
    fun isMasked():Boolean=SystemClock.uptimeMillis()<sensorMaskUntil.get()
    fun close() {
        cancel()
        worker.post { closed = true; clear(); worker.removeCallbacksAndMessages(null); thread.quitSafely() }
    }
    private fun wake() { if (scheduled.compareAndSet(false,true)) worker.post(tick) }
    private fun clear() {
        vibrator.cancel()
        if (native != 0L) NativePurr.destroy(native)
        native = 0; last = null; started = 0; nextPulse = 0; legacyLease = 0
    }
    private fun policy(): Boolean = vibrator.hasVibrator() &&
        Settings.System.getInt(resolver,Settings.System.HAPTIC_FEEDBACK_ENABLED,0) == 1 &&
        audio.ringerMode != AudioManager.RINGER_MODE_SILENT &&
        notifications.currentInterruptionFilter == NotificationManager.INTERRUPTION_FILTER_ALL
    private fun pulse(duration: Int, c: Config, now: Long) = synchronized(config) {
        if (config.get() != c) return@synchronized
        val bounded = minOf(duration.toLong(),c.boundUntil-SystemClock.uptimeMillis()).toInt()
        if (bounded <= 0) return@synchronized
        // Finite one-shots stop in the service even if this process stalls.
        val amplitude = if (vibrator.hasAmplitudeControl()) (c.strength*255).toInt().coerceIn(1,127) else VibrationEffect.DEFAULT_AMPLITUDE
        val effect = VibrationEffect.createOneShot(bounded.coerceIn(1,15).toLong(),amplitude)
        maskUntil=maxOf(maskUntil,now+bounded+120);sensorMaskUntil.set(maskUntil)
        selfNoise(SystemClock.uptimeMillis()/1000.0+.5)
        vibrator.cancel()
        if (Build.VERSION.SDK_INT >= 33) vibrator.vibrate(effect,VibrationAttributes.createForUsage(VibrationAttributes.USAGE_TOUCH))
        else { @Suppress("DEPRECATION") vibrator.vibrate(effect,attributes) }
        pulses++; lastCommand = now; lastPulseEnd = now+bounded
        maskUntil = maxOf(maskUntil,SystemClock.uptimeMillis()+bounded+120);sensorMaskUntil.set(maskUntil)
    }
    private val tick = object : Runnable {
        override fun run() {
            if (closed) return
            val (c,sample) = synchronized(config) { Pair(config.get(),input.get()) }
            val now = SystemClock.uptimeMillis()
            var continueTicks = false
            try {
                ticks++
                if (c.epoch != epoch) { clear(); epoch = c.epoch; checkAt = 0 }
                if (now >= checkAt) { systemAllowed = policy(); checkAt = now+100 }
                val allowed = c.active && c.enabled && systemAllowed && fault == null && now < c.boundUntil
                if (!allowed) clear()
                else {
                    if (sample != null && sample != last) {
                        if (last?.down == true && (sample.id != last?.id || !sample.down) && native != 0L)
                            NativePurr.release(native,now.toDouble())
                        if (!sample.down && c.mode == "legacy") legacyLease = minOf(legacyLease,now+90)
                        if (sample.down && now-sample.at <= 260) {
                            if (c.mode == "breathing") {
                                if (native == 0L) native = NativePurr.create(c.profile,now.toDouble(),++seed)
                                NativePurr.renew(native,now.toDouble(),sample.at.toDouble())
                            } else {
                                if (started == 0L || sample.id != last?.id) { started = now; nextPulse = now }
                                if (now-started < 3000) legacyLease = sample.at+260
                            }
                        }
                        last = sample
                    }
                    if (native != 0L) {
                        val action = NativePurr.advance(native,now.toDouble(),true)
                        if (action < 0) vibrator.cancel() else if (action > 0) pulse(action,c,now)
                    } else if (c.mode == "legacy" && now < legacyLease && now-started < 3000 && now >= nextPulse) {
                        pulse(kotlin.math.round(3+c.strength*25).toInt(),c,now)
                        nextPulse = now+kotlin.math.round(180-c.strength*150).toLong()
                    }
                    continueTicks = sample != null && now-sample.at < 450
                }
                if (now >= publishAt || !continueTicks) {
                    val status = if (native != 0L) JSONObject(NativePurr.status(native,now.toDouble())) else JSONObject()
                    status.put("available",vibrator.hasVibrator()).put("amplitude_control",vibrator.hasAmplitudeControl())
                        .put("foreground",c.active).put("enabled",c.enabled).put("system_allowed",systemAllowed)
                        .put("mode",c.mode).put("strength",c.strength).put("ticks",ticks).put("bursts",pulses)
                        .put("active",now<maskUntil).put("mask_remaining_ms",maxOf(0,maskUntil-now))
                        .put("mask_until_ms",maskUntil).put("sampled_at_ms",now)
                        .put("last_command_at_ms",lastCommand).put("last_pulse_end_ms",lastPulseEnd)
                    fault?.let { status.put("fault",it) }; report.set(status.toString()); publishAt = now+100
                }
            } catch (error: Exception) {
                fault = error.message ?: "Haptic output unavailable"; clear()
                report.set(JSONObject().put("fault",fault).put("active",false).toString()); continueTicks = false
            }
            if (continueTicks) worker.postDelayed(this,5) else {
                scheduled.set(false)
                // Cover a producer replacing the slot between our read and park.
                if (input.get() != sample || config.get() != c) wake()
            }
        }
    }
}
