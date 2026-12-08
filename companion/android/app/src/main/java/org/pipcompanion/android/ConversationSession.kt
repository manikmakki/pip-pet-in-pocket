package org.pipcompanion.android

import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import org.json.JSONObject

// Activity-scoped deliberate conversation. Text, captured PCM and replies are
// ephemeral. Body identity/preferences remain in CharacterSession. A cancelled
// generation cannot publish a transcript, play a reply or reopen a resource.
internal class ConversationSession(
    private val audio:AudioOutput,
    private val speech:SpeechWorker,
    private val changed:(String,String)->Unit,
    private val reply:(String,(String?)->Unit)->Unit,
    private val cancelReply:()->Unit={}
) {
    private val main=Handler(Looper.getMainLooper())
    private var owner=""
    private var foreground=false
    private var generation=0L
    var state="idle";private set
    val busy get()=state!="idle"
    private var turns=0L
    private var captured=0
    private var shortHolds=0L
    private var cancelled=0L
    private var lastCancellation=""
    private var failures=0L
    private var lastFailureStage=""
    private var completed=0L
    private var notice:Runnable?=null
    private var cameraSession=false
    private var cameraReady=false
    var cameraMuted=true;private set
    private var resume:Runnable?=null
    private var stream:VoiceStream?=null
    private var streamPending=false
    private var captureFinished=false
    private var streamEnded=false
    private var streamText:String?=null
    private var streamFeeds=0L
    private var streamUtterances=0L
    private var emptySegments=0L
    private var streamSegments=0L
    private var streamPeak=0
    private var fixturePcm:ByteArray?=null
    private var fixtureAt=0
    private fun now()=SystemClock.uptimeMillis()/1000.0
    private fun thread()=check(Looper.myLooper()==Looper.getMainLooper())
    private fun current(token:Long)=foreground&&owner.isNotEmpty()&&generation==token
    fun configure(body:String,active:Boolean) {
        thread()
        val revoke=owner!=body||foreground&&!active
        val reason=if (owner!=body) "body_replaced" else "background"
        owner=body;foreground=active
        if (revoke) cancel(reason)
        audio.configureVoice(body,active)
    }
    fun begin():Boolean {
        thread();if (!foreground||owner.isEmpty()||!audio.acousticPermission()) return false
        cancel();val token=++generation
        setState("listening","")
        audio.captureVoice(owner,token) { pcm,error ->
            if (!current(token)) { pcm?.fill(0);return@captureVoice }
            if (pcm==null) { fail(token,error,"capture");return@captureVoice }
            captured=pcm.size/2
            if (pcm.size<3200) { pcm.fill(0);shortHolds++;idle();return@captureVoice }
            recognize(token,pcm)
        }
        return true
    }
    fun release() { thread();if (state=="listening") finishCapture(generation) }
    fun cancel(reason:String="interaction") {
        thread();generation++
        resume?.let { main.removeCallbacks(it) };resume=null
        main.removeCallbacks(pump)
        main.removeCallbacks(fixtureTick);fixturePcm?.fill(0);fixturePcm=null
        stream?.let { streamPeak=it.peak();it.clear() };stream=null;streamText=null;streamPending=false
        notice?.let { main.removeCallbacks(it) };notice=null
        val hadConversation=busy
        if (hadConversation) { cancelled++;lastCancellation=reason }
        audio.cancelVoice()
        // The broker may also be running an independent developer proof. Idle
        // session attachment has no authority to cancel work it did not submit;
        // foreground loss is separately enforced by the broker itself.
        if (hadConversation) { speech.cancel();cancelReply() }
        idle()
    }
    private fun setState(next:String,text:String) {
        state=next;audio.setExclusiveInteraction(owner,next!="idle"||cameraSession);changed(next,text)
    }
    fun webPhase(phase:String) {
        thread();if (state in listOf("thinking","searching","reading")&&phase in listOf("thinking","searching","reading")) setState(phase,"")
    }
    fun setCameraSession(active:Boolean,ready:Boolean) {
        thread();val entered=active&&!cameraSession;val left=!active&&cameraSession
        val becameReady=active&&ready&&!cameraReady
        cameraSession=active;cameraReady=active&&ready
        if (entered) cameraMuted=!audio.acousticPermission()
        if (left) { cameraMuted=true;cancel() }
        // A preview switch revokes an in-progress listen, but the existing turn
        // switch/retry path owns cancellation of reasoning and speech.
        if (!cameraReady&&stream!=null) cancel()
        if (entered||left) audio.setExclusiveInteraction(owner,busy||active)
        if ((entered||becameReady)&&!busy) resumeCamera(300)
    }
    fun toggleCameraMicrophone() {
        thread();if (!cameraSession||!foreground) return
        // Reference control: pause an actual listen; otherwise interrupt the
        // current pipeline and start a fresh listen, including while speaking.
        val muted=state=="listening"
        cancel();cameraMuted=muted
        if (!muted&&audio.acousticPermission()) resumeCamera(50)
        else { cameraMuted=true;idle("Microphone paused") }
    }
    fun pauseCameraMicrophone() {
        thread();if (cameraSession) { cameraMuted=true;cancel();idle("Microphone paused") } else cancel()
    }
    private fun resumeCamera(delay:Long) {
        resume?.let { main.removeCallbacks(it) };resume=null
        if (!cameraSession||!cameraReady||cameraMuted||busy||!foreground) return
        if (!audio.acousticPermission()) { cameraMuted=true;idle("Microphone permission needed");return }
        val token=generation
        resume=Runnable {
            resume=null
            if (current(token)&&cameraSession&&cameraReady&&!cameraMuted&&!busy) beginCameraStream()
        }.also { main.postDelayed(it,delay) }
    }
    private fun beginCameraStream(publicPcm:ByteArray?=null) {
        check(publicPcm==null||BuildConfig.DEBUG)
        cancel();val token=++generation
        fixturePcm=publicPcm;fixtureAt=0
        val buffer=VoiceStream();stream=buffer;streamPending=true;captureFinished=false;streamEnded=false;streamText=null
        setState("transcribing","")
        speech.beginStream { result ->
            if (!current(token)||stream!==buffer) return@beginStream
            streamPending=false
            if (!result.ok) { fail(token,result.reason,"recognition");return@beginStream }
            streamSegments++;setState("listening","")
            if (fixturePcm!=null) main.post(fixtureTick)
            else audio.captureVoice(owner,token,buffer) { pcm,error ->
                    pcm?.fill(0)
                    if (!current(token)||stream!==buffer) return@captureVoice
                    if (pcm==null) { fail(token,error,"capture");return@captureVoice }
                    captureFinished=true
                    main.removeCallbacks(pump);main.post(pump)
                }
            main.post(pump)
        }
    }
    // The debug producer feeds only hash-pinned public PCM (or generated
    // silence) through the same bounded ring and production stream coordinator.
    // It has no path/text payload input and never runs alongside AudioRecord.
    private val fixtureTick=object:Runnable {
        override fun run() {
            val pcm=fixturePcm?:return;val buffer=stream?:return
            val token=generation
            if (!current(token)) return
            val n=minOf(4000,pcm.size-fixtureAt);val samples=ShortArray(n/2)
            for (i in samples.indices) samples[i]=((pcm[fixtureAt+i*2].toInt() and 255) or (pcm[fixtureAt+i*2+1].toInt() shl 8)).toShort()
            val ok=buffer.append(samples,0,samples.size,now());samples.fill(0);fixtureAt+=n
            if (!ok) { fail(token,"Discarding delayed speech","capture");return }
            if (fixtureAt==pcm.size) finishCapture(token) else main.postDelayed(this,125)
        }
    }
    private fun finishCapture(token:Long) {
        if (fixturePcm!=null) {
            main.removeCallbacks(fixtureTick);fixturePcm?.fill(0);fixturePcm=null;captureFinished=true
            main.removeCallbacks(pump);main.post(pump)
        } else audio.releaseVoice(token)
    }
    private val pump=object:Runnable {
        override fun run() {
            val buffer=stream?:return;val token=generation
            if (!current(token)||streamPending) return
            try {
                check(!buffer.expired(now()))
                if (streamText!=null) {
                    if (!captureFinished) { main.postDelayed(this,25);return }
                    streamPeak=buffer.peak()
                    buffer.clear()
                    if (!streamEnded) { feedStream(token,buffer,ByteArray(0),true);return }
                    val text=requireNotNull(streamText);stream=null;streamText=null
                    streamUtterances++;submitText(token,text);return
                }
                val pcm=buffer.take(now(),captureFinished)
                if (pcm==null) { main.postDelayed(this,25);return }
                val final=captureFinished&&buffer.size()==0
                feedStream(token,buffer,pcm,final)
            } catch (_:Exception) { fail(token,"Discarding delayed speech","capture") }
        }
    }
    private fun feedStream(token:Long,buffer:VoiceStream,pcm:ByteArray,final:Boolean) {
        streamPending=true;streamFeeds++
        try {
            speech.feedStream(pcm,final) { result ->
                if (!current(token)||stream!==buffer) return@feedStream
                streamPending=false
                if (buffer.expired(now())) { fail(token,"Speech segment took too long","recognition");return@feedStream }
                if (!result.ok) { fail(token,result.reason,"recognition");return@feedStream }
                if (final) streamEnded=true
                if (streamText==null) {
                    result.json.optString("text").trim().takeIf { it.isNotEmpty() }?.let {
                        streamText=it;setState("transcribing","");finishCapture(token)
                    }
                }
                if (streamText==null&&final) {
                    streamPeak=buffer.peak();buffer.clear();stream=null;emptySegments++;idle();resumeCamera(50)
                } else { main.removeCallbacks(pump);main.post(pump) }
            }
        } finally { pcm.fill(0) }
    }
    fun ask(text:String) {
        thread();if (!foreground||owner.isEmpty()) return
        require(text.isNotBlank()&&text.codePointCount(0,text.length)<=1000)
        cancel();val token=++generation;submitText(token,text)
    }
    private fun idle(message:String="") { setState("idle",message) }
    private fun recognize(token:Long,pcm:ByteArray) {
        setState("transcribing","")
        try {
            speech.recognize(pcm) { result ->
                if (!current(token)) return@recognize
                if (!result.ok) { fail(token,result.reason,"recognition");return@recognize }
                val text=result.json.optString("text").trim()
                if (text.isEmpty()) { transientIdle("I didn't catch that");return@recognize }
                submitText(token,text)
            }
        } finally { pcm.fill(0) }
    }
    private fun submitText(token:Long,text:String) {
        turns++;setState("thinking",text)
        reply(text) { spoken -> if (current(token)) { if (spoken==null) { cancelled++;lastCancellation="reply_revoked";idle() } else synthesize(token,spoken) } }
    }
    fun testPublicText(followup:Boolean) {
        check(BuildConfig.DEBUG);thread();check(foreground)
        ask(if (followup) "What did I just ask you to do?" else "Hello Pip. Please greet me in one short sentence.")
    }
    private fun synthesize(token:Long,text:String) {
        if (!current(token)) return
        speech.synthesize(text) { result ->
            if (!current(token)) { result.audio?.samples?.fill(0);return@synthesize }
            val clip=result.audio
            if (!result.ok||clip==null) { fail(token,result.reason,"synthesis");return@synthesize }
            setState("speaking",text)
            audio.speak(owner,token,clip) { ok,reason ->
                if (!current(token)) return@speak
                if (ok) { completed++;transientIdle(text);resumeCamera(300) } else fail(token,reason,"playback")
            }
        }
    }
    private fun transientIdle(message:String) {
        idle(message);val token=generation
        notice=Runnable { if (current(token)&&!busy) idle() }.also { main.postDelayed(it,3000) }
    }
    private fun fail(token:Long,reason:String,stage:String) {
        if (!current(token)) return
        failures++;lastFailureStage=stage
        if (cameraSession) { cancel();cameraMuted=true } else audio.cancelVoice()
        transientIdle(reason.ifBlank { "Speech unavailable" })
    }
    fun inspect():JSONObject=JSONObject().put("state",state).put("foreground",foreground).put("generation",generation)
        .put("turns",turns).put("captured_frames",captured).put("short_holds",shortHolds).put("cancelled",cancelled)
        .put("failures",failures).put("completed",completed)
        .put("last_failure_stage",lastFailureStage)
        .put("last_cancellation",lastCancellation)
        .put("camera_muted",cameraMuted).put("camera_ready",cameraReady).put("streaming",stream!=null)
        .put("stream_feeds",streamFeeds).put("stream_utterances",streamUtterances).put("empty_segments",emptySegments).put("stream_segments",streamSegments)
        .put("pending_pcm_bytes",stream?.size()?:0).put("stream_peak_bytes",stream?.peak()?:streamPeak)
    // The fixed public fixture enters the same ASR/reply/output pipeline, never
    // replacing the real hold-to-talk recorder or accepting an arbitrary path.
    fun testPublicTurn(pcm:ByteArray) {
        check(BuildConfig.DEBUG);thread();check(foreground)
        cancel();val token=++generation;recognize(token,pcm)
    }
    fun testPublicStream(pcm:ByteArray) {
        check(BuildConfig.DEBUG);thread();check(foreground&&cameraSession&&cameraReady&&cameraMuted)
        require(pcm.size in 3200..384000&&pcm.size%2==0)
        cameraMuted=false;beginCameraStream(pcm)
    }
}
