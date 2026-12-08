package org.pipcompanion.android

import android.app.Application
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.system.Os
import android.system.OsConstants
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.nio.channels.FileChannel
import java.nio.channels.FileLock
import java.security.SecureRandom
import java.time.Instant
import java.time.ZoneId
import java.util.UUID
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference

class PipApplication : Application() {
    internal lateinit var character: CharacterSession
    internal lateinit var audio: AudioOutput
    internal lateinit var environment: EnvironmentSession
    internal lateinit var vision: VisionInput
    internal lateinit var speech: SpeechWorker
    internal lateinit var director:DirectorSession
    internal val bodyOwnersInitialized get()=::character.isInitialized||::audio.isInitialized||::environment.isInitialized||::vision.isInitialized||::director.isInitialized
    override fun onCreate() {
        super.onCreate()
        val process=if (Build.VERSION.SDK_INT>=28) getProcessName() else
            File("/proc/self/cmdline").inputStream().use { input -> val bytes=ByteArray(256);val n=input.read(bytes);String(bytes,0,maxOf(0,n),Charsets.UTF_8).substringBefore('\u0000') }
        if (process!=packageName) return // Remote engines must never become another character/body writer.
        character=CharacterSession(this);environment=EnvironmentSession(this);audio=AudioOutput(this);vision=VisionInput(this)
        speech=SpeechWorker(this)
        director=DirectorSession(this)
        if (BuildConfig.DEBUG) {
            // An explicit debug broadcast avoids Activity lifecycle transitions
            // during the independent worker-lease proof. No release receiver.
            val receiver=object:BroadcastReceiver() {
                override fun onReceive(context:Context?,intent:Intent?) {
                    intent?.getIntExtra("milliseconds",0)?.takeIf { it in 1..2000 }?.let {
                        when (intent.action) {
                            packageName+".STALL_MAIN" -> SystemClock.sleep(it.toLong())
                            packageName+".STALL_CAMERA" -> vision.testStallCameraWorker(it.toLong())
                            else -> audio.testWorkerStall(it.toLong())
                        }
                    }
                }
            }
            val filter=IntentFilter(packageName+".STALL_AUDIO")
            filter.addAction(packageName+".STALL_MAIN")
            filter.addAction(packageName+".STALL_CAMERA")
            if (Build.VERSION.SDK_INT>=33) registerReceiver(receiver,filter,Context.RECEIVER_EXPORTED) else registerReceiver(receiver,filter)
        }
    }
}

// Android's application lifetime owns one core and one checkpoint writer. All
// native state is main-thread confined after startup; storage only sees strings.
internal class CharacterSession(private val app: Application) {
    private val worker = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private val listeners = mutableSetOf<() -> Unit>()
    private val latest = AtomicReference<String?>(null)
    private val writing = AtomicBoolean(false)
    private val store = Checkpoints(File(app.filesDir, "character"))
    private val preferencesFile = File(app.filesDir, "preferences.json")
    private var preferences = JSONObject()
    private var preferenceRevision = 0
    var independentEnabled = false
        private set
    var keepScreenAwake = false
        private set
    var hapticsEnabled = false
        private set
    var hapticStrength = .2
        private set
    var hapticMode = "breathing"
        private set
    var purrProfile = "{}"
        private set
    var vocalEnabled = false
        private set
    var vocalVolume = .2
        private set
    var environmentEnabled = false
        private set
    var passiveVisionEnabled=false
        private set
    var passiveAcousticEnabled=false
        private set
    var preferencesReady = false
        private set
    var preferencesError: String? = null
        private set
    private var lastRequest = 0L
    private var zone = ZoneId.of("America/New_York")
    private var quietStart = 22 * 60 + 30
    private var quietEnd = 8 * 60
    private var cachedMinute = Long.MIN_VALUE
    private var cachedQuiet = false
    var handle = 0L
        private set
    var recovery = "loading"
        private set
    var failure: String? = null
        private set
    @Volatile var lastSavedAt = 0.0
        private set
    @Volatile private var retrySave = false
    var beforeSnapshot:(()->Unit)?=null // main-thread attention owner; never invoked by storage

    init {
        worker.execute {
            var created = 0L
            try {
                store.lock()
                var loadedPreferences = JSONObject().put("version", 1).put("independent_enabled", true)
                    .put("passive_vision", false).put("passive_acoustic", false).put("vocal_enabled", false).put("vocal_volume", .2).put("keep_screen_awake", false)
                    .put("haptics_enabled", true).put("haptic_strength", .2).put("haptic_mode", "breathing").put("purr_profile", JSONObject(NativePurr.validate("{}")))
                    .put("environment_enabled",true)
                var preferenceError: String? = null
                try {
                    if (preferencesFile.exists()) {
                        require(preferencesFile.length() <= 4096) { "Activity settings exceed size limit" }
                        loadedPreferences = JSONObject(store.read(preferencesFile))
                        require(loadedPreferences.opt("version") == 1 && loadedPreferences.opt("independent_enabled") is Boolean) { "Activity settings could not be read; play is off" }
                        require(!loadedPreferences.has("keep_screen_awake") || loadedPreferences.opt("keep_screen_awake") is Boolean) { "Screen settings could not be read" }
                        for (key in listOf("haptics_enabled", "passive_vision", "passive_acoustic", "vocal_enabled", "environment_enabled"))
                            require(!loadedPreferences.has(key) || loadedPreferences.opt(key) is Boolean) { "Invalid $key" }
                        fun bounded(key: String, fallback: Double, low: Double, high: Double) {
                            val value = if (loadedPreferences.has(key)) loadedPreferences.opt(key) else fallback
                            require(value is Number && value.toDouble().isFinite() && value.toDouble() in low..high) { "Invalid $key" }
                        }
                        bounded("haptic_strength", .2, .05, .5); bounded("vocal_volume", .2, 0.0, .5)
                        require(loadedPreferences.optString("haptic_mode", "breathing") in listOf("breathing", "legacy")) { "Invalid haptic mode" }
                        NativePurr.validate(loadedPreferences.optJSONObject("purr_profile")?.toString() ?: if (loadedPreferences.has("purr_profile")) "null" else "{}")
                    } else store.atomic(preferencesFile, loadedPreferences.toString())
                } catch (error: Exception) {
                    if (preferencesFile.exists() && preferencesFile.length() <= 4096)
                        store.atomic(File(app.filesDir, "preferences.corrupt.json"), store.read(preferencesFile))
                    loadedPreferences.put("independent_enabled", false)
                    loadedPreferences.put("keep_screen_awake", false)
                    loadedPreferences.put("haptics_enabled", false).put("vocal_enabled", false).put("environment_enabled",false)
                        .put("passive_vision", false).put("passive_acoustic", false)
                        .put("haptic_strength", .2).put("haptic_mode", "breathing").put("purr_profile", JSONObject(NativePurr.validate("{}")))
                    preferenceError = "Pip's settings need recovery. Optional output and sensing are off; the original file has been kept."
                }
                val profileFile = File(store.directory, "profile.json")
                val profileText = if (profileFile.exists()) store.read(profileFile)
                    else app.assets.open("personality.json").bufferedReader().use { it.readText() }
                val profile = JSONObject(profileText)
                val loadedZone = ZoneId.of(profile.getString("timezone"))
                fun minutes(clock: String): Int = clock.substring(0, 2).toInt() * 60 + clock.substring(3).toInt()
                val start = minutes(profile.getJSONObject("quiet_hours").getString("start"))
                val end = minutes(profile.getJSONObject("quiet_hours").getString("end"))
                val wall = wallSeconds()
                val initialState = store.load() ?: NativeCharacter.newState(wall, UUID.randomUUID().toString())
                val clip = File(app.cacheDir, "hello.faceclip")
                app.assets.open("hello.faceclip").use { input -> clip.outputStream().use { input.copyTo(it) } }
                val local = Instant.ofEpochMilli((wall * 1000).toLong()).atZone(loadedZone)
                val localMinutes = local.hour * 60 + local.minute
                created = NativeCharacter.create(profileText, initialState, wall,
                    isQuiet(localMinutes, start, end), SecureRandom().nextLong(), UUID.randomUUID().toString(), clip.path)
                check(created != 0L) { "Character initialization failed" }
                if (!profileFile.exists()) store.atomic(profileFile, profileText)
                store.save(NativeCharacter.snapshot(created)) // Durable UUID before publishing a fresh character.
                val ready = created
                main.post {
                    zone = loadedZone; quietStart = start; quietEnd = end
                    cachedMinute = Long.MIN_VALUE
                    handle = ready; recovery = store.recovery; lastSavedAt = wall
                    preferences = loadedPreferences
                    applyPreferences(loadedPreferences)
                    preferencesError = preferenceError; preferencesReady = true
                    listeners.toList().forEach { it() }
                }
            } catch (error: Exception) {
                if (created != 0L) NativeCharacter.destroy(created)
                main.post {
                    failure = error.message ?: "Character recovery failed"
                    recovery = "failed_preserved"
                    listeners.toList().forEach { it() }
                }
            }
        }
    }

    fun addListener(listener: () -> Unit) { listeners.add(listener) }
    fun removeListener(listener: () -> Unit) { listeners.remove(listener) }
    fun setIndependentEnabled(enabled: Boolean) = updatePreference("independent_enabled", enabled)
    fun setKeepScreenAwake(enabled: Boolean) = updatePreference("keep_screen_awake", enabled)
    fun setHapticsEnabled(enabled: Boolean) = updatePreference("haptics_enabled", enabled)
    fun setVocalEnabled(enabled: Boolean) = updatePreference("vocal_enabled", enabled)
    fun setEnvironmentEnabled(enabled:Boolean) = updatePreference("environment_enabled",enabled)
    fun setPassiveVisionEnabled(enabled:Boolean) = updatePreference("passive_vision",enabled)
    fun setPassiveAcousticEnabled(enabled:Boolean) = updatePreference("passive_acoustic",enabled)
    fun setVocalVolume(volume: Double) {
        require(volume.isFinite() && volume in 0.0.. .5)
        if (volume==0.0) vocalVolume=0.0
        savePreferences(JSONObject(preferences.toString()).put("vocal_volume",volume))
    }
    fun setPurr(mode: String, strength: Double, profile: String) {
        require(mode in listOf("breathing", "legacy") && strength.isFinite() && strength in .05.. .5)
        val validated = JSONObject(NativePurr.validate(profile))
        savePreferences(JSONObject(preferences.toString()).put("haptic_mode",mode).put("haptic_strength",strength).put("purr_profile",validated))
    }
    private fun applyPreferences(next: JSONObject) {
        independentEnabled = next.getBoolean("independent_enabled")
        keepScreenAwake = next.optBoolean("keep_screen_awake", false)
        hapticsEnabled = next.optBoolean("haptics_enabled", true)
        hapticStrength = next.optDouble("haptic_strength", .2)
        hapticMode = next.optString("haptic_mode", "breathing")
        purrProfile = next.optJSONObject("purr_profile")?.toString() ?: "{}"
        vocalEnabled = next.optBoolean("vocal_enabled",false)
        vocalVolume = next.optDouble("vocal_volume",.2)
        environmentEnabled = next.optBoolean("environment_enabled",true)
        passiveVisionEnabled=next.optBoolean("passive_vision",false)
        passiveAcousticEnabled=next.optBoolean("passive_acoustic",false)
    }
    private fun updatePreference(key: String, enabled: Boolean) {
        if (!enabled && key == "independent_enabled") independentEnabled = false
        if (!enabled && key == "keep_screen_awake") keepScreenAwake = false
        if (!enabled && key == "haptics_enabled") hapticsEnabled = false
        if (!enabled && key == "vocal_enabled") vocalEnabled = false
        if (!enabled && key == "environment_enabled") environmentEnabled = false
        if (!enabled && key == "passive_vision") passiveVisionEnabled=false
        if (!enabled && key == "passive_acoustic") passiveAcousticEnabled=false
        val next = JSONObject(preferences.toString()).put("version", 1).put(key, enabled)
        savePreferences(next)
    }
    private fun savePreferences(next: JSONObject) {
        val revision = ++preferenceRevision
        preferences = next
        listeners.toList().forEach { it() }
        worker.execute {
            try {
                store.atomic(preferencesFile, next.toString())
                main.post {
                    if (revision == preferenceRevision) {
                        applyPreferences(next); preferencesError = null
                        listeners.toList().forEach { it() }
                    }
                }
            } catch (error: Exception) {
                main.post {
                    if (revision == preferenceRevision) {
                        preferencesError = "Could not save settings."
                        listeners.toList().forEach { it() }
                    }
                }
            }
        }
    }
    fun quiet(wall: Double): Boolean {
        val minute = (wall / 60).toLong()
        if (minute != cachedMinute) {
            val local = Instant.ofEpochMilli((wall * 1000).toLong()).atZone(zone)
            cachedQuiet = isQuiet(local.hour * 60 + local.minute, quietStart, quietEnd)
            cachedMinute = minute
        }
        return cachedQuiet
    }
    fun checkpoint(force: Boolean = false) {
        if (handle == 0L) return
        val mono = SystemClock.uptimeMillis()
        if (!force && mono - lastRequest < 2000) return
        if (!force && !retrySave && !NativeCharacter.dirty(handle) && mono - lastRequest < 120000) return
        lastRequest = mono
        beforeSnapshot?.invoke()
        latest.set(NativeCharacter.snapshot(handle))
        scheduleWrite()
    }
    private fun scheduleWrite() {
        if (!writing.compareAndSet(false, true)) return
        worker.execute {
            try {
                val snapshot = latest.getAndSet(null)
                if (snapshot != null) {
                    store.save(snapshot)
                    lastSavedAt = JSONObject(snapshot).getDouble("saved_at")
                    retrySave = false
                }
            } catch (error: Exception) {
                retrySave = true
                main.post { failure = "Checkpoint write failed: ${error.message}" }
            } finally {
                writing.set(false)
                if (latest.get() != null) scheduleWrite()
            }
        }
    }
    fun inspect(wall: Double): JSONObject {
        val result = if (handle != 0L) JSONObject(NativeCharacter.inspect(handle, wall, quiet(wall))) else JSONObject()
        result.put("recovery", recovery).put("checkpoint_saved_at", lastSavedAt)
        result.put("independent_enabled", independentEnabled).put("preferences_ready", preferencesReady)
        result.put("keep_screen_awake", keepScreenAwake)
        result.put("haptics_enabled", hapticsEnabled).put("haptic_strength", hapticStrength).put("haptic_mode", hapticMode).put("purr_profile", JSONObject(purrProfile))
        result.put("vocal_enabled",vocalEnabled).put("vocal_volume",vocalVolume)
        result.put("environment_enabled",environmentEnabled)
        result.put("passive_vision",passiveVisionEnabled)
        result.put("passive_acoustic",passiveAcousticEnabled)
        preferencesError?.let { result.put("preferences_error", it) }
        failure?.let { result.put("storage_error", it) }
        return result
    }
    companion object {
        fun wallSeconds() = System.currentTimeMillis() / 1000.0
        private fun isQuiet(minute: Int, start: Int, end: Int) = start != end &&
            if (start < end) minute >= start && minute < end else minute >= start || minute < end
    }
}

private class UnsupportedCheckpoint : IllegalArgumentException("Unsupported saved character version; files preserved")

private class Checkpoints(val directory: File) {
    private val primary = File(directory, "state.json")
    private val backup = File(directory, "state.json.bak")
    private var channel: FileChannel? = null
    private var ownership: FileLock? = null
    var recovery = "new"
        private set
    fun lock() {
        check(directory.isDirectory || directory.mkdirs()) { "Cannot create character directory" }
        Os.chmod(directory.path, 448) // 0700
        channel = FileOutputStream(File(directory, "writer.lock"), true).channel
        ownership = channel!!.tryLock() ?: error("Another character writer is active")
    }
    fun read(file: File): String {
        require(file.length() <= 524288) { "Saved character exceeds size limit" }
        return file.readText(Charsets.UTF_8)
    }
    private fun validate(text: String): String {
        val input = JSONObject(text)
        if (input.opt("version") != 1) throw UnsupportedCheckpoint()
        val validation = JSONObject(NativeCharacter.validate(text))
        if (validation.getBoolean("development_recovered"))
            atomic(File(directory, "state.development-recovery.json"), text)
        return validation.getJSONObject("state").toString()
    }
    fun load(): String? {
        if (primary.exists()) {
            require(primary.length() <= 524288) { "Saved character exceeds size limit; files preserved" }
            try { return validate(read(primary)).also { recovery = "loaded" } }
            catch (unsupported: UnsupportedCheckpoint) { throw unsupported }
            catch (error: Exception) {
                if (primary.length() <= 524288) atomic(File(directory, "state.corrupt.json"), read(primary))
            }
        }
        if (backup.exists()) return validate(read(backup)).also { recovery = "recovered_backup" }
        check(!primary.exists() && !File(directory, "state.corrupt.json").exists()) {
            "No valid character checkpoint; original files preserved"
        }
        return null
    }
    fun save(snapshot: String) {
        val valid = validate(snapshot)
        if (primary.exists()) {
            require(primary.length() <= 524288) { "Saved character exceeds size limit; files preserved" }
            var previous: String? = null
            try { val raw = read(primary); validate(raw); previous = raw }
            catch (unsupported: UnsupportedCheckpoint) { throw unsupported }
            catch (error: Exception) {
                if (primary.length() <= 524288) atomic(File(directory, "state.corrupt.json"), read(primary))
            }
            if (previous != null) atomic(backup, previous)
        }
        atomic(primary, valid)
    }
    // Python Store-compatible names and durability: fsync the new file, rename
    // atomically, then fsync the directory. No AtomicFile .bak name collision.
    fun atomic(path: File, value: String) {
        val temporary = File(path.parentFile, path.name + ".new")
        FileOutputStream(temporary).use { stream ->
            Os.chmod(temporary.path, 384) // 0600
            stream.write(value.toByteArray(Charsets.UTF_8)); stream.fd.sync()
        }
        Os.rename(temporary.path, path.path)
        val descriptor = Os.open(path.parentFile!!.path, OsConstants.O_RDONLY, 0)
        try { Os.fsync(descriptor) } finally { Os.close(descriptor) }
    }
}
