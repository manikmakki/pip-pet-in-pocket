package org.pipcompanion.android

import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.Surface
import android.graphics.Bitmap
import org.json.JSONObject
import java.util.Locale
import java.util.UUID

internal object ConversationIntent {
    private val visual=Regex("\\b(whats this|what is this|look at this|what am i looking at|identify this|what kind of .+ is this|what about this one|look again|take another look|what do you see now|read this|identify that)\\b")
    fun visual(text:String)=visual.containsMatchIn(text.lowercase(Locale.ROOT).replace('\u2019','\'').replace(Regex("[^a-z ]"),""))
}

// Activity-scoped session policy around the Application's sole camera/director.
// The actor owns session history/prior interests. This owner holds only transient
// UI/turn authority and the last explicitly captured RAM image.
internal class CameraConversation(private val vision:VisionInput,private val director:DirectorSession,
    private val captured:(CameraImage)->Unit={},private val changed:()->Unit) {
    private val main=Handler(Looper.getMainLooper())
    private var owner="";private var foreground=false;private var renewed=0L
    var session:String?=null;private set
    var generation=0L;private set
    var facing="rear";private set
    var phase="closed";private set
    var notice="";private set
    val active get()=session!=null
    var ready=false;private set
    private var token=0L
    private var pendingText:String?=null;private var done:((String?)->Unit)?=null
    private var frameId="";private var frameDeadline=0L;private var openDeadline=0L
    private var frame:CameraImage?=null
    private var lastText="";private var voice="idle";private var retried=false;private var preservingRetry=false
    private var notified=false
    private var captures=0L;private var stale=0L
    private fun thread()=check(Looper.myLooper()==Looper.getMainLooper())
    private fun authorized()=foreground&&owner.isNotEmpty()&&SystemClock.elapsedRealtime()-renewed in 0..500
    private fun notifyChanged() {
        if (notified) return;notified=true
        main.post { notified=false;changed() }
    }
    fun configure(body:String,active:Boolean) {
        thread();val time=SystemClock.elapsedRealtime()
        val revoke=owner!=body||foreground&&!active||foreground&&active&&time-renewed !in 0..500
        if (revoke) close(if (owner==body&&foreground&&active) "Camera foreground lease expired" else "")
        owner=body;foreground=active;renewed=time
    }
    private fun beginSession():Boolean {
        if (!authorized()||!vision.permission()) return false
        val id=UUID.randomUUID().toString();if (!director.beginCamera(id)) return false
        session=id;generation=1;facing="rear";ready=false;phase="opening";notice=""
        retried=false;preservingRetry=false;openDeadline=SystemClock.elapsedRealtime()+8000
        notifyChanged();return true
    }
    fun start():Boolean {
        thread();if (active) return true;cancelTurn();return beginSession()
    }
    fun preview(surface:Surface?) {
        thread();val id=session?:return;val gen=generation
        if (!authorized()) { close();return }
        if (!vision.startCamera(owner,id,gen,facing,surface) { event -> receive(id,gen,event) }) close("The camera could not open")
    }
    fun previewInfo(callback:(JSONObject?)->Unit) { thread();vision.previewInfo(owner,facing,callback) }
    fun decodePreview(image:CameraImage,callback:(Bitmap?)->Unit):Boolean {
        thread();if (!authorized()||!active||frame!==image) return false
        return vision.decodeCameraPreview(owner,image) { bitmap ->
            if (authorized()&&active&&frame===image) callback(bitmap)
            else { bitmap?.recycle();callback(null) }
        }
    }
    private fun receive(id:String,gen:Long,event:CameraEvent) {
        thread()
        if (session!=id||generation!=gen||!authorized()) { stale++;event.image?.clear();return }
        if (event.captureId!=null&&event.captureId!=frameId) { stale++;event.image?.clear();return }
        when (event.state) {
            "error" -> close(event.reason.ifBlank { "The camera is resting" })
            "ready" -> {
                ready=true;phase="paused";notifyChanged()
                if (pendingText!=null) requestFrame()
            }
            "frame" -> {
                val image=event.image?:return
                if (image.id!=frameId||image.session!=id||image.generation!=gen||pendingText==null) { stale++;image.clear();return }
                frameId="";frameDeadline=0;frame?.clear();frame=image;captures++
                captured(image)
                submit(true)
            }
        }
    }
    fun reply(text:String,callback:(String?)->Unit) {
        thread();cancelTurn()
        if (!authorized()) { callback(null);return }
        if (!preservingRetry) retried=false;preservingRetry=false
        pendingText=text;lastText=text;done=callback
        if (ConversationIntent.visual(text)) {
            if (!active&&!beginSession()) { finishWithoutCamera();return }
            requestFrame()
        } else if (active&&frame==null) requestFrame() else submit(false)
    }
    private fun finishWithoutCamera() {
        val callback=done;pendingText=null;done=null
        callback?.invoke("The camera is resting. You can open it with the Camera button.")
    }
    private fun submit(fresh:Boolean) {
        val text=pendingText?:return;val expected=token
        phase=if (active) "thinking" else "closed";notifyChanged()
        director.converse(text,{ answer ->
            if (expected!=token||!authorized()) return@converse
            val callback=done;pendingText=null;done=null
            if (active) phase=if (voice=="idle") "paused" else voice;notifyChanged();callback?.invoke(answer)
        },frame,fresh,if (vision.permission()) ({
            if (expected==token&&authorized()) {
                if (!active&&!beginSession()) finishWithoutCamera() else requestFrame()
            }
        }) else null)
    }
    private fun requestFrame() {
        if (pendingText==null) return
        session?.let { if (frameId.isNotEmpty()) vision.cancelCameraCapture(owner,it,frameId) }
        phase=if (ready) "looking" else "opening";notifyChanged()
        if (!ready) return
        frameId=UUID.randomUUID().toString();frameDeadline=SystemClock.elapsedRealtime()+5000
        tryFrame(token,frameId)
    }
    private fun tryFrame(expected:Long,id:String) {
        if (expected!=token||frameId!=id||!active||!authorized()) return
        val s=session?:return
        if (!vision.captureCamera(owner,s,id)&&SystemClock.elapsedRealtime()<frameDeadline) main.postDelayed({ tryFrame(expected,id) },50)
    }
    fun cancelTurn() {
        thread();session?.let { if (frameId.isNotEmpty()) vision.cancelCameraCapture(owner,it,frameId) }
        token++;pendingText=null;done=null;frameId="";frameDeadline=0
        director.cancelTurn();if (active) { phase="paused";notifyChanged() }
    }
    fun switchCamera():String? {
        thread();if (!active||!authorized()) return null
        val retry=if (!retried&&(pendingText!=null||voice in listOf("thinking","speaking"))) pendingText?:lastText.takeIf { it.isNotEmpty() } else null
        if (pendingText!=null||voice in listOf("thinking","speaking")) retried=true
        cancelTurn();frame?.clear();frame=null
        vision.stopCamera(owner,session!!);generation++;facing=if (facing=="rear") "front" else "rear"
        ready=false;phase="opening";openDeadline=SystemClock.elapsedRealtime()+8000
        preservingRetry=retry!=null;notifyChanged();return retry
    }
    fun voiceState(state:String) {
        thread();voice=state
        if (active) { phase=if (state=="idle") (if (ready) "paused" else "opening") else state;notifyChanged() }
    }
    fun tick() {
        thread();if (!active) return
        if (!authorized()) { close();return }
        val now=SystemClock.elapsedRealtime()
        if (!vision.permission()) close("Camera permission is off")
        else if (!ready&&now>=openDeadline) close("The camera took too long")
        else if (frameDeadline!=0L&&now>=frameDeadline) close("I could not take a look")
    }
    fun close(message:String="") {
        thread();val id=session;val callback=done
        cancelTurn();session=null;ready=false;phase="closed";notice=message
        frame?.clear();frame=null;lastText="";retried=false;preservingRetry=false
        if (id!=null) { vision.stopCamera(owner,id);director.endCamera() }
        notifyChanged();callback?.invoke(null)
    }
    fun inspect()=JSONObject().put("active",active).put("ready",ready).put("generation",generation).put("facing",facing)
        .put("phase",phase).put("captures",captures).put("stale_events",stale).put("photo_cached",frame!=null).put("turn_pending",pendingText!=null)
        .put("notice",notice).put("authority_age_ms",SystemClock.elapsedRealtime()-renewed)
}
