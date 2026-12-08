package org.pipcompanion.android

import android.app.Application
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import android.os.Looper
import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.MessageDigest
import java.io.ByteArrayOutputStream
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import java.util.concurrent.atomic.AtomicLong
import java.io.File
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit

// Application-owned output coordinator. All audio resources and the portable
// policy belong to this worker. The main-thread gate can immediately silence a
// track on ownership loss. No call is queued for later focus/foreground gain.
internal class AudioOutput(private val app: Application) {
    val acousticReflex:Long=NativeAcoustic.createReflex(false) // main-thread actor, independent of transient faces
    private data class Context(val owner: String = "", val body: String = "{}", val at: Double = -10.0,
        val quiet: Boolean = true, val enabled: Boolean = false, val volume: Double = .2, val busy: Boolean = false)
    private data class Offer(val owner: String, val message: String)
    private data class Clip(val pcm: ByteArray) { val frames get() = pcm.size/2 }
    private val gate = Any()
    private val context = AtomicReference(Context())
    private val offer = AtomicReference<Offer?>(null)
    private val report = AtomicReference("{}")
    private val scheduled = AtomicBoolean(false)
    private val thread = HandlerThread("Pip audio owner").apply { start() }
    private val worker = Handler(thread.looper)
    private val main=Handler(Looper.getMainLooper())
    private val acoustic=AcousticCapture(app)
    private data class VoiceLease(val owner:String="",val active:Boolean=false,val at:Long=0)
    private val voiceLease=AtomicReference(VoiceLease())
    private val voiceToken=AtomicLong(0)
    private var speechTrack=false // audio worker only; inspected under gate on main
    private var speechDone:((Boolean,String)->Unit)?=null
    private val playbackLease=AtomicLong(0)
    private val playbackGuard=Handler(HandlerThread("Pip speech playback lease").apply { start() }.looper)
    private val playbackGuarded=AtomicBoolean(false)
    private val speechAttributes=AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
    private val debugStallUntil=AtomicLong(0)
    private val manager = app.getSystemService(AudioManager::class.java)
    private val attributes = AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
        .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()
    private var native = 0L
    private val clips = mutableMapOf<String,Clip>()
    private var assetError: String? = null
    private var track: AudioTrack? = null
    private var focus: AudioFocusRequest? = null
    private var trackFrames = 0
    private var trackDeadline = 0.0
    private var owner = ""
    private var settings = Pair(false,.2)
    private var lastContext: Context? = null
    private var lastPlan = JSONObject()
    private var startedAt = 0.0
    private var submittedFrames = 0
    private var playedFrames = 0
    private var failure: String? = null
    private var lastFocus = 0
    private var focusSerial = 0L
    private val diagnostics = ThreadPoolExecutor(1,1,0,TimeUnit.SECONDS,ArrayBlockingQueue<Runnable>(1),ThreadPoolExecutor.DiscardOldestPolicy())
    private var diagnosticSignature = ""
    private var diagnosticAt = 0.0
    private fun now() = SystemClock.uptimeMillis()/1000.0
    init {
        worker.post {
            native = NativeVocal.create()
            try { loadClips() } catch (error: Exception) { assetError = error.message ?: "Approved audio unavailable" }
            publish(now()); wake()
        }
    }
    private fun command(op: String, at: Double = now(), fill: (JSONObject) -> Unit = {}): JSONObject {
        val value = JSONObject().put("op",op).put("now",at); fill(value)
        return JSONObject(NativeVocal.command(native,value.toString()))
    }
    fun attach(generation: String) {
        synchronized(gate) {
            cancelVoice()
            silence(); context.set(Context(owner=generation)); replaceOffer(null)
            acoustic.update(generation,false,false,0,0.0)
        }; wake()
    }
    fun detach(generation: String) {
        synchronized(gate) {
            if (context.get().owner != generation) return
            configureVoice(generation,false)
            silence(); context.set(Context()); replaceOffer(null)
            acoustic.revoke(generation)
        }; wake()
    }
    fun suspend(generation: String, enabled: Boolean, volume: Double) {
        synchronized(gate) {
            val c = context.get(); if (c.owner != generation) return
            if (!speechTrack) silence()
            context.set(c.copy(body="{}",at=now(),quiet=true,enabled=enabled,volume=volume)); replaceOffer(null)
        }; wake()
    }
    fun update(generation: String, body: JSONObject, quiet: Boolean, enabled: Boolean, volume: Double) {
        synchronized(gate) {
            val c = context.get(); if (c.owner != generation) return
            val next = Context(generation,body.toString(),now(),quiet,enabled,volume,c.busy)
            if (!speechTrack && (quiet || !enabled || volume<=0 || !body.optBoolean("active") || body.optJSONObject("settings")?.optBoolean("open")==true)) silence()
            context.set(next)
        }; wake()
    }
    // Main renews foreground authority independently of nonverbal preferences.
    // All acquisition, release and callbacks still run through this owner.
    fun configureVoice(generation:String,active:Boolean) {
        if (context.get().owner!=generation) return
        val old=voiceLease.get();val time=SystemClock.elapsedRealtime()
        voiceLease.set(VoiceLease(generation,active,time));acoustic.configureVoice(generation,active)
        if (!active||old.owner!=generation||old.active&&time-old.at !in 0..500) cancelVoice()
    }
    private fun voiceAllowed(generation:String,token:Long):Boolean {
        val lease=voiceLease.get()
        return token>0&&voiceToken.get()==token&&lease.owner==generation&&lease.active&&
            SystemClock.elapsedRealtime()-lease.at in 0..500&&context.get().owner==generation
    }
    fun captureVoice(generation:String,token:Long,stream:VoiceStream?=null,done:(ByteArray?,String)->Unit) {
        check(Looper.myLooper()==Looper.getMainLooper())
        cancelVoice();voiceToken.set(token)
        if (!voiceAllowed(generation,token)||!acoustic.requestVoice(generation,token)) {
            voiceToken.compareAndSet(token,0);done(null,"Microphone unavailable");return
        }
        worker.post {
            var completed=false
            try {
                stop("Hold to talk")
                val started=acoustic.beginVoice(generation,token,stream) { pcm,reason ->
                    completed=true
                    main.post {
                        if (voiceAllowed(generation,token)) done(pcm,reason)
                        else { pcm?.fill(0);done(null,"Conversation cancelled") }
                    }
                }
                if (!started&&!completed) main.post { done(null,"Microphone unavailable") }
            } catch (_:Exception) {
                acoustic.revokeVoice(token)
                if (!completed) main.post { done(null,"Microphone unavailable") }
            } finally { wake() }
        }
    }
    fun releaseVoice(token:Long) { acoustic.releaseVoice(token);wake() }
    fun cancelVoice() {
        voiceToken.set(0);acoustic.revokeVoice()
        synchronized(gate) { if (speechTrack) silence() }
        wake()
    }
    // Ownership of PCM transfers here. No clip is queued for foreground gain.
    fun speak(generation:String,token:Long,audio:SpokenAudio,done:(Boolean,String)->Unit) {
        check(Looper.myLooper()==Looper.getMainLooper())
        cancelVoice();voiceToken.set(token)
        worker.post {
            try { playSpeech(generation,token,audio,done) }
            finally { audio.samples.fill(0);wake() }
        }
    }
    fun setExclusiveInteraction(generation: String, busy: Boolean) {
        synchronized(gate) {
            val c = context.get(); if (c.owner != generation) return
            if (busy) { silence(); replaceOffer(null);acoustic.suppress(now()+.3) }
            context.set(c.copy(busy=busy))
        }; wake()
    }
    fun isExclusiveBusy():Boolean=context.get().busy
    fun owns(generation:String)=context.get().owner==generation
    fun acousticPermission()=acoustic.permission()
    fun configureAcoustic(generation:String,active:Boolean,enabled:Boolean,revision:Long,interaction:Double) {
        if (context.get().owner!=generation) return
        if (acoustic.update(generation,active,enabled,revision,interaction)) wake()
    }
    fun suppressAcoustic(until:Double) { acoustic.suppress(until);wake() }
    fun acousticInspection():JSONObject=acoustic.inspect()
    fun acousticControls(foreground:Boolean):String=acoustic.controls(foreground,context.get().busy)
    fun drainAcoustic():String=acoustic.drain()
    fun testWorkerStall(milliseconds:Long) {
        check(BuildConfig.DEBUG&&milliseconds in 1..2000)
        worker.post { debugStallUntil.set(SystemClock.uptimeMillis()+milliseconds);try { Thread.sleep(milliseconds) } finally { debugStallUntil.set(0) } }
    }
    fun offer(generation: String, message: JSONObject) {
        if (context.get().owner != generation) return
        replaceOffer(Offer(generation,message.toString())); wake()
    }
    private fun replaceOffer(next:Offer?) { offer.getAndSet(next)?.let { outcome(it,false) } }
    private fun outcome(request:Offer,accepted:Boolean) {
        val message=JSONObject(request.message)
        if (message.optString("source")!="environment") return
        val expected=message.optString("environment_session");val id=message.optString("event_id")
        main.post { (app as PipApplication).environment.delivered(expected,id,accepted) }
    }
    fun inspect(): JSONObject = JSONObject(report.get()).apply {
        put("context_age_ms",maxOf(0.0,(now()-context.get().at)*1000))
        put("acoustic",acoustic.inspect()).put("test_stall_until",debugStallUntil.get())
        synchronized(gate) {
            put("speech_track",JSONObject().put("owned",speechTrack).put("play_state",if (speechTrack) track?.playState?:0 else 0)
                .put("head_frames",if (speechTrack) track?.playbackHeadPosition?:0 else 0)
                .put("sample_rate",if (speechTrack) track?.sampleRate?:0 else 0)
                .put("lease_until",playbackLease.get()))
        }
    }
    private fun silence() { track?.let { runCatching { it.pause() } } }
    private fun stop(reason: String, completed: Boolean = false) {
        focusSerial++
        synchronized(gate) {
            track?.let {
                playedFrames = maxOf(playedFrames,it.playbackHeadPosition)
                runCatching { it.stop() }; it.release(); track = null
            }
            focus?.let { manager.abandonAudioFocusRequest(it) }; focus = null
            if (speechTrack) {
                speechTrack=false;playbackLease.set(0);acoustic.suppress(now()+.3)
                val callback=speechDone;speechDone=null
                main.post { callback?.invoke(completed,reason) }
            }
        }
        command("stop") { it.put("reason",reason).put("completed",completed) }
        trackDeadline = 0.0; trackFrames = 0
    }
    private fun wake() { if (scheduled.compareAndSet(false,true)) worker.post(tick) }
    private fun body(c: Context, at: Double): JSONObject = if (at-c.at in 0.0.. .5) JSONObject(c.body) else JSONObject()
    private fun sync(c: Context, at: Double) {
        if (c.owner != owner) { stop("Body changed"); owner = c.owner }
        val nextSettings = Pair(c.enabled,c.volume)
        if (nextSettings != settings) {
            if (track != null&&!speechTrack) stop("Settings changed")
            command("settings",at) { it.put("enabled",c.enabled).put("volume",c.volume) }; settings = nextSettings
        }
        if (c != lastContext) {
            command("quiet",at) { it.put("quiet",c.quiet).put("expires_at",c.at+1.0) }
            lastContext = c
        }
        command("tick",at) { it.put("body",body(c,at)).put("body_at",c.at).put("busy",c.busy) }
        val active = command("inspect",at).optBoolean("active")
        if (!active && track != null&&!speechTrack) {
            // Preserve the shared policy's cancellation reason and counts.
            synchronized(gate) {
                focusSerial++
                track?.let { playedFrames=maxOf(playedFrames,it.playbackHeadPosition); runCatching { it.stop() }; it.release() }; track=null
                focus?.let { manager.abandonAudioFocusRequest(it) }; focus=null
            }
        }
    }
    private fun play(request: Offer) {
        var c = context.get(); var at = now()
        if (request.owner != c.owner) { outcome(request,false);return }
        val prepared = command("prepare",at) { it.put("message",JSONObject(request.message)).put("body",body(c,at)).put("busy",c.busy) }
        if (!prepared.optBoolean("prepared")) { outcome(request,false);return }
        val plan = prepared.getJSONObject("plan"); val token = plan.getLong("token")
        fun fail(reason: String) { command("fail") { it.put("token",token).put("reason",reason) };outcome(request,false) }
        val clip = clips[plan.getJSONObject("call").getString("variant")]
        if (clip == null) { fail("Vocal asset unavailable"); return }
        if (!acoustic.stop("Pip playback")) { fail("Microphone teardown unavailable");return }
        var local: AudioTrack? = null
        try {
            val focusEpoch=++focusSerial
            val focusRequest = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
                .setAudioAttributes(attributes).setAcceptsDelayedFocusGain(false).setWillPauseWhenDucked(true)
                .setOnAudioFocusChangeListener({ change ->
                    if (focusSerial==focusEpoch) {
                        lastFocus=change
                        if (change != AudioManager.AUDIOFOCUS_GAIN) { stop("Audio focus lost"); publish(now()) }
                    }
                },worker).build()
            if (manager.requestAudioFocus(focusRequest)!=AudioManager.AUDIOFOCUS_REQUEST_GRANTED) { fail("Audio focus unavailable"); return }
            focus = focusRequest
            val built = AudioTrack.Builder().setAudioAttributes(attributes)
                .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(44100).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                .setBufferSizeInBytes(clip.pcm.size).setTransferMode(AudioTrack.MODE_STATIC).build()
            local=built
            check(built.state==AudioTrack.STATE_NO_STATIC_DATA || built.state==AudioTrack.STATE_INITIALIZED) { "AudioTrack initialization failed: ${built.state}" }
            check(built.write(clip.pcm,0,clip.pcm.size)==clip.pcm.size) { "Static audio buffer incomplete" }
            check(built.state==AudioTrack.STATE_INITIALIZED) { "Static audio buffer not initialized" }
            check(built.setVolume(plan.getDouble("gain").toFloat())==AudioTrack.SUCCESS) { "AudioTrack gain unavailable" }
            synchronized(gate) {
                c=context.get(); at=now(); sync(c,at)
                val ready = command("check",at) { it.put("token",token).put("body",body(c,at)).put("busy",c.busy) }
                if (!ready.optBoolean("ready") || request.owner != c.owner) { built.release(); local=null; focus?.let { manager.abandonAudioFocusRequest(it) }; focus=null;outcome(request,false); return }
                built.play()
                val accepted = command("confirm",at) { it.put("token",token) }
                if (!accepted.optBoolean("accepted")) { built.pause(); built.release(); local=null; focus?.let { manager.abandonAudioFocusRequest(it) }; focus=null;outcome(request,false); return }
                track=built; local=null; trackFrames=clip.frames; startedAt=at; trackDeadline=at+clip.frames/44100.0+1
                submittedFrames=clip.frames; playedFrames=0; lastPlan=plan; failure=null
                outcome(request,true)
            }
        } catch (error: Exception) {
            runCatching { local?.release() }; local=null
            focus?.let { manager.abandonAudioFocusRequest(it) }; focus=null
            fail("Audio playback unavailable"); failure=error.message ?: "Audio playback unavailable"
        }
    }
    private val watchPlayback=object:Runnable {
        override fun run() {
            var again=false
            synchronized(gate) {
                if (speechTrack&&track!=null) {
                    val token=voiceToken.get();val generation=voiceLease.get().owner
                    if (!voiceAllowed(generation,token)||SystemClock.elapsedRealtime()>=playbackLease.get()) {
                        voiceToken.compareAndSet(token,0);silence()
                    } else again=true
                }
            }
            if (again) playbackGuard.postDelayed(this,25)
            else { playbackGuarded.set(false);wake() }
        }
    }
    private fun guardPlayback() { if (playbackGuarded.compareAndSet(false,true)) playbackGuard.post(watchPlayback) }
    private fun playSpeech(generation:String,token:Long,audio:SpokenAudio,done:(Boolean,String)->Unit) {
        var local:AudioTrack?=null
        try {
            stop("Speech replacement")
            check(voiceAllowed(generation,token))
            require(audio.sampleRate in listOf(16000,22050)&&audio.samples.size in 1..audio.sampleRate*300)
            check(acoustic.stop("Pip speech playback"))
            val epoch=++focusSerial
            val requested=AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
                .setAudioAttributes(speechAttributes).setAcceptsDelayedFocusGain(false).setWillPauseWhenDucked(true)
                .setOnAudioFocusChangeListener({ change ->
                    if (focusSerial==epoch) {
                        lastFocus=change
                        if (change!=AudioManager.AUDIOFOCUS_GAIN) { stop("Audio focus lost");publish(now()) }
                    }
                },worker).build()
            check(manager.requestAudioFocus(requested)==AudioManager.AUDIOFOCUS_REQUEST_GRANTED)
            focus=requested
            val built=AudioTrack.Builder().setAudioAttributes(speechAttributes)
                .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setSampleRate(audio.sampleRate).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                .setBufferSizeInBytes(audio.samples.size*2).setTransferMode(AudioTrack.MODE_STATIC).build()
            local=built
            check(built.write(audio.samples,0,audio.samples.size,AudioTrack.WRITE_BLOCKING)==audio.samples.size)
            check(built.state==AudioTrack.STATE_INITIALIZED&&built.setVolume(.75f)==AudioTrack.SUCCESS)
            synchronized(gate) {
                check(voiceAllowed(generation,token))
                built.play();track=built;local=null;speechTrack=true;speechDone=done
                trackFrames=audio.samples.size;submittedFrames=trackFrames;playedFrames=0;startedAt=now()
                trackDeadline=startedAt+trackFrames.toDouble()/audio.sampleRate+1
                playbackLease.set(SystemClock.elapsedRealtime()+500);guardPlayback();failure=null
            }
        } catch (_:Exception) {
            runCatching { local?.release() }
            focus?.let { manager.abandonAudioFocusRequest(it) };focus=null
            main.post { done(false,"Speech playback unavailable") }
        }
    }
    private val tick = object : Runnable {
        override fun run() {
            if (native==0L) { scheduled.set(false); return }
            val c=context.get(); val request=offer.getAndSet(null)
            try {
                sync(c,now())
                if (request != null) play(request)
                val playing=track
                if (playing != null) {
                    if (speechTrack) {
                        check(voiceAllowed(c.owner,voiceToken.get())&&SystemClock.elapsedRealtime()<playbackLease.get())
                        playbackLease.set(SystemClock.elapsedRealtime()+500);guardPlayback()
                    }
                    playedFrames=maxOf(playedFrames,playing.playbackHeadPosition)
                    if (playedFrames>=trackFrames) stop("Completed",true)
                    else if (now()>=trackDeadline) stop("Playback deadline")
                }
                acoustic.tick(now(),track!=null||c.busy,command("inspect").optDouble("settling_until",0.0))
                publish(now())
            } catch (error: Exception) {
                failure=error.message ?: "Audio owner unavailable"; runCatching { stop("Audio playback failed") }; publish(now())
            }
            if (track != null||acoustic.needsTicks()) worker.postDelayed(this,20) else {
                scheduled.set(false)
                if (offer.get()!=null || context.get()!=c) wake()
            }
        }
    }
    private fun publish(at: Double) {
        val status = command("inspect",at)
        status.put("assets_ready",clips.size==9).put("asset_count",clips.size).put("owner",owner)
            .put("last_plan",lastPlan).put("submitted_frames",submittedFrames).put("played_frames",playedFrames)
            .put("started_at",startedAt).put("sampled_at",at).put("focus_change",lastFocus)
            .put("media_stream_volume",manager.getStreamVolume(AudioManager.STREAM_MUSIC))
            .put("audio_session",track?.audioSessionId ?: 0)
            .put("speech_playing",speechTrack).put("voice_token",voiceToken.get())
        val sound=acoustic.inspect();status.put("acoustic",sound)
        assetError?.let { status.put("asset_error",it) }; failure?.let { status.put("backend_error",it) }
        report.set(status.toString())
        if (BuildConfig.DEBUG) {
            val signature=listOf(status.opt("active"),status.opt("reason"),status.opt("accepted"),status.opt("dropped"),status.opt("completed"),status.opt("cancelled"),owner,clips.size,assetError,failure,sound.opt("active"),sound.opt("reason"),sound.opt("error")).joinToString("|")
            if (signature!=diagnosticSignature || (track!=null||sound.optBoolean("active")) && at-diagnosticAt>=.25) {
                diagnosticSignature=signature;diagnosticAt=at;val snapshot=status.toString()
                diagnostics.execute {
                    runCatching {
                        val temporary=File(app.filesDir,"audio-status.json.new")
                        temporary.writeText(snapshot)
                        check(temporary.renameTo(File(app.filesDir,"audio-status.json")))
                    }
                }
            }
        }
    }
    private fun loadClips() {
        val manifest=JSONObject(app.assets.open("vocal/manifest.json").bufferedReader().use { it.readText() })
        val found=mutableMapOf<String,Clip>()
        for (list in listOf("files","derived_files")) {
            val entries=manifest.getJSONArray(list)
            for (i in 0 until entries.length()) {
                val item=entries.getJSONObject(i); val name=item.getString("name")
                require(name.matches(Regex("[0-9]{2}_[a-z_]+\\.wav")))
                val bytes=app.assets.open("vocal/$name").use { input ->
                    val output=ByteArrayOutputStream(); val buffer=ByteArray(8192)
                    while (output.size()<=300000) {
                        val count=input.read(buffer,0,minOf(buffer.size,300001-output.size()))
                        if (count<0) break
                        output.write(buffer,0,count)
                    }; output.toByteArray()
                }
                require(bytes.size==item.getInt("bytes") && bytes.size<=300000)
                val hash=MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it.toInt() and 255) }
                require(hash==item.getString("sha256")) { "Vocal asset hash mismatch" }
                found[name]=decode(bytes)
            }
        }
        require(found.size==9); clips.putAll(found)
    }
    private fun decode(bytes: ByteArray): Clip {
        val b=ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        fun tag(at: Int)=String(bytes,at,4,Charsets.US_ASCII)
        require(bytes.size>=44 && tag(0)=="RIFF" && tag(8)=="WAVE" && b.getInt(4).toLong()+8==bytes.size.toLong())
        var at=12; var format=false; var pcm: ByteArray?=null
        while (at+8<=bytes.size) {
            val size=b.getInt(at+4);require(size>=0 && size<=bytes.size-at-8)
            if (tag(at)=="fmt ") {
                require(size>=16 && b.getShort(at+8).toInt()==1 && b.getShort(at+10).toInt()==1 && b.getInt(at+12)==44100 && b.getInt(at+16)==88200 && b.getShort(at+20).toInt()==2 && b.getShort(at+22).toInt()==16)
                require(!format);format=true
            } else if (tag(at)=="data") { require(pcm==null);pcm=bytes.copyOfRange(at+8,at+8+size) }
            at+=8+size+(size and 1)
        }
        val data=requireNotNull(pcm); require(format && data.isNotEmpty() && data.size%2==0 && data.size<=44100*2*3)
        return Clip(data)
    }
}
