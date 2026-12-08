package org.pipcompanion.android

import android.app.Application
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.system.Os
import android.util.AtomicFile
import org.json.JSONArray
import org.json.JSONObject
import org.json.JSONTokener
import java.io.File
import java.util.UUID
import java.util.concurrent.Executors

// The Application owns one main-thread attention actor and one model transport.
// The live CharacterSession remains the sole character/checkpoint writer.
internal class DirectorSession(private val app:Application) {
    private val application get()=app as PipApplication
    private val character get()=application.character
    private val environment get()=application.environment
    private val transport=ModelTransport(app)
    private val web=WebTransport()
    private var webTurn:String?=null
    private var webPresentation:WebPresentation?=null
    private var webFixture:WebFixtureRoute?=null
    var webChanged:((WebPresentation?)->Unit)?=null
    private val main=Handler(Looper.getMainLooper())
    private val storage=Executors.newSingleThreadExecutor()
    private val connectionFile=AtomicFile(File(app.filesDir,"model-connection.json"))
    private var actor=0L
    private var runtimeError:String?=null
    private var owner="";private var active=false;private var at=0L;private var epoch=0L
    private var face=0L
    private var pendingRequest:JSONObject?=null
    private var pendingTurn:String?=null;private var turnCallback:((String?)->Unit)?=null;private var turnAt=0L
    private var pendingImage:CameraImage?=null;private var cameraRequest:(()->Unit)?=null
    private var signature="";private var state=JSONObject()
    private var delivered=0L;private var declined=0L;private var stale=0L;private var traceEvents=0L
    var settings=ModelSettings();private set
    var ready=false;private set
    var saving=false;private set
    var configurationError:String?=null;private set
    init {
        character.beforeSnapshot={ checkpoint() }
        storage.execute {
            var loaded=ModelSettings();var error:String?=null
            try {
                if (connectionFile.baseFile.exists()||File(connectionFile.baseFile.path+".bak").exists()) {
                    val bytes=connectionFile.openRead().use { require(it.channel.size()<=16384);it.readBytes() }
                    loaded=ModelSettings.parse(JSONObject(bytes.toString(Charsets.UTF_8)))
                }
            } catch (_:Exception) { error="Model settings need recovery. The original file has been kept; the connection is off." }
            main.post { settings=loaded;configurationError=error;ready=true }
        }
    }
    private fun thread()=check(Looper.myLooper()==Looper.getMainLooper())
    private fun wall()=CharacterSession.wallSeconds()
    private fun command(op:String,now:Double=wall(),fill:(JSONObject)->Unit={}):Any {
        val input=JSONObject().put("op",op).put("now",now);fill(input)
        return JSONTokener(NativeAttention.command(actor,input.toString())).nextValue()
    }
    private fun authorized()=active&&owner.isNotEmpty()&&SystemClock.elapsedRealtime()-at in 0..500
    private fun create() {
        if (actor!=0L||!ready||character.handle==0L||runtimeError!=null) return
        val options=JSONObject().put("restored",JSONTokener(NativeCharacter.attention(character.handle)).nextValue())
            .put("conversation_enabled",true).put("timeout",27.0)
            .put("physical_sources",JSONArray().put("android-touch"))
            .put("episode_sources",JSONArray().put("android.light").put("android.accelerometer"))
        try { actor=NativeAttention.create(wall(),options.toString());check(actor!=0L) }
        catch (_:Exception) { runtimeError="Saved attention needs recovery. The character files have been kept." }
    }
    fun configure(body:String,foreground:Boolean,bodyHandle:Long) {
        thread();val now=SystemClock.elapsedRealtime();val revoke=owner!=body||active&&!foreground||active&&foreground&&now-at !in 0..500
        val revokedCallback=if (revoke) turnCallback else null
        if (revoke) {
            epoch++;cancelTurn();transport.cancel();pendingRequest=null
            if (face!=0L) NativeFace.bindAttention(face,0,0,wall())
            if (actor!=0L) { command("pause");state=command("status") as JSONObject;checkpoint() }
        }
        val resume=foreground&&(!active||revoke)
        owner=body;active=foreground;at=now;face=if (foreground) bodyHandle else 0
        transport.configure(body,foreground)
        web.configure(body,foreground)
        if (foreground) {
            create();if (actor!=0L&&resume) command("resume")
        }
        if (bodyHandle!=0L) NativeFace.bindAttention(bodyHandle,if (foreground) actor else 0,environment.handle,wall())
        // A missed main-thread renewal can revoke an otherwise focused turn.
        // Deliver cancellation after authority is updated, avoiding a recursive
        // configure loop when the voice HUD returns to idle.
        revokedCallback?.let { callback -> main.post { callback(null) } }
    }
    fun cancelTurn() {
        thread();val old=pendingTurn;pendingTurn=null;turnCallback=null;pendingImage=null;cameraRequest=null
        web.cancel();webTurn=null;webPresentation=null;webChanged?.invoke(null)
        if (actor!=0L&&old!=null) { command("cancel") { it.put("turn_id",old) };transport.cancel() }
    }
    fun converse(text:String,callback:(String?)->Unit,image:CameraImage?=null,fresh:Boolean=false,onCamera:(()->Unit)?=null) {
        thread()
        if (!authorized()||actor==0L) { callback("My connection is resting. I'm still here with you.");return }
        cancelTurn();val turn=UUID.randomUUID().toString();pendingTurn=turn;turnCallback=callback;turnAt=SystemClock.elapsedRealtime()
        pendingImage=image;cameraRequest=onCamera
        command("converse") { it.put("text",text).put("turn_id",turn).put("visual",image?.metadata(fresh)?:JSONObject.NULL)
            .put("camera_available",onCamera!=null).put("web_available",true)
            .put("search_query",WebPolicy.explicitQuery(text)?:JSONObject.NULL) }
    }
    fun beginCamera(session:String):Boolean {
        thread();if (!authorized()||actor==0L) return false
        cancelTurn();transport.cancel();pendingRequest=null
        command("begin_session") { it.put("session_id",session) };state=command("status") as JSONObject;return true
    }
    fun endCamera() {
        thread();cancelTurn();transport.cancel();pendingRequest=null
        if (actor!=0L) { command("end_session");state=command("status") as JSONObject;checkpoint() }
    }
    fun updateVisual() {
        thread();if (actor==0L) return
        val vision=application.vision
        if (!authorized()||!character.passiveVisionEnabled||!vision.permission()) { command("visual") { it.put("value",JSONObject.NULL) };return }
        val inspection=vision.inspect();val inference=inspection.getJSONObject("inference")
        val stamp=inference.optDouble("last_frame_at",-100.0);val age=SystemClock.uptimeMillis()/1000.0-stamp
        if (inspection.optBoolean("requested")&&!inspection.optBoolean("explicit")&&inference.optBoolean("available")&&
            inference.optLong("generation",-1)==inspection.optLong("generation",-2)&&age in 0.0..1.0) {
            val value=JSONObject().put("at",wall()-age).put("available",true).put("faces",inference.optInt("faces")).put("hands",inference.optInt("hands"))
            command("visual") { it.put("value",value) }
        }
        // A deliberate utterance may pause passive capture. Its genuinely
        // observed last counts remain timestamped and expire in the actor at 3s.
    }
    fun tick() {
        thread();if (!authorized()||actor==0L||face==0L) return
        val now=wall();val body=JSONObject(NativeFace.status(face,SystemClock.uptimeMillis()/1000.0))
        command("sync_touch",now) { it.put("touching",body.getJSONObject("face").optBoolean("touching")) }
        updateVisual()
        val play=body.optJSONObject("independent");val occupied=play!=null&&!play.isNull("id")&&!play.optBoolean("suspended")
        val facts=character.inspect(now).getJSONObject("context")
        val quiet=character.quiet(now)||now<facts.optDouble("quiet_until",0.0)||occupied
        val actions=command("step",now) { it.put("character",facts).put("quiet",quiet).put("body_available",true) } as JSONArray
        for (i in 0 until actions.length()) {
            val action=actions.getJSONObject(i);val accepted=NativeFace.directorAction(face,action.toString(),SystemClock.uptimeMillis()/1000.0)
            if (accepted) delivered++ else declined++
            command("action_result") { it.put("id",action.getString("id")).put("result",JSONObject().put("accepted",accepted).put("reason",if (accepted) "accepted" else "Higher priority body behavior")) }
        }
        // English ambient output has no playback authority; legacy actor output
        // is drained just as the reference consumes it as a silent claim.
        command("ambient")
        if (pendingRequest==null) (command("take") as? JSONObject)?.let { pendingRequest=it }
        pendingRequest?.let { request ->
            if (!transport.busy()&&!saving) {
                val expected=epoch;val requestOwner=owner
                val current=request.optJSONObject("conversation")?.optJSONObject("current")
                val image=if (current?.optString("turn_id")==pendingTurn) pendingImage else null
                val connection=if (BuildConfig.DEBUG&&current!=null&&pendingTurn!=null&&current.optString("turn_id")==pendingTurn) webFixture?.model?:settings else settings
                if (transport.submit(owner,connection,request,image) { result ->
                    if (expected!=epoch||requestOwner!=owner||!authorized()||actor==0L) { stale++;return@submit }
                    command("complete") { it.put("id",request.getLong("request_id")).put("revision",request.getLong("revision"))
                        .put("value",result.decision?:JSONObject.NULL).put("error",if (result.cancelled) "Model request cancelled" else JSONObject.NULL) }
                }) pendingRequest=null
            }
        }
        state=command("status") as JSONObject
        val next=JSONObject();for (key in listOf("activity","suspended","wake_on","review_at","summary")) next.put(key,state.opt(key)?:JSONObject.NULL)
        val value=next.toString()
        if (value!=signature&&state.isNull("session")) { signature=value;checkpoint() }
        traceEvents+=(command("trace") as JSONArray).length()
        pendingTurn?.let { turn ->
            val status=command("conversation") { it.put("turn_id",turn) } as JSONObject
            val callback=turnCallback
            when {
                status.optString("status")=="ready" -> { pendingTurn=null;turnCallback=null;pendingImage=null;cameraRequest=null;callback?.invoke(status.getString("text")) }
                status.optString("status")=="camera_requested" -> {
                    val open=cameraRequest;cancelTurn();if (open!=null) open() else callback?.invoke(null)
                }
                status.optString("status")=="web_requested" -> {
                    if (webTurn!=turn&&!web.busy()) {
                        val query=status.getJSONObject("web").getString("query")
                        val expected=epoch;val requestOwner=owner
                        if (web.submit(owner,query,{ phase ->
                            if (pendingTurn==turn&&epoch==expected&&authorized()) {
                                webPresentation=webPresentation?.copy(phase=phase);webChanged?.invoke(webPresentation)
                            }
                        }) { result ->
                            if (pendingTurn!=turn||epoch!=expected||owner!=requestOwner||!authorized()||actor==0L) return@submit
                            val sources=mutableListOf<WebSource>();val hits=result.getJSONArray("results");val pages=result.getJSONArray("pages")
                            for (i in 0 until hits.length()) {
                                val hit=hits.getJSONObject(i);val url=hit.getString("url")
                                sources.add(WebSource(hit.getString("title"),url,(0 until pages.length()).any { pages.getJSONObject(it).getString("requested_url")==url }))
                            }
                            command("web_result") { it.put("turn_id",turn).put("result",result) }
                            turnAt=SystemClock.elapsedRealtime()
                            webPresentation=WebPresentation(query,"thinking",sources);webChanged?.invoke(webPresentation)
                        }) {
                            webTurn=turn;webPresentation=WebPresentation(query,"searching",emptyList());webChanged?.invoke(webPresentation)
                        }
                    }
                }
                status.optString("status")=="cancelled" -> { pendingTurn=null;turnCallback=null;pendingImage=null;cameraRequest=null;callback?.invoke(null) }
                SystemClock.elapsedRealtime()-turnAt>45000 -> {
                    cancelTurn();callback?.invoke("My connection is taking a little nap. I'm still here.")
                }
            }
        }
    }
    private fun checkpoint() {
        if (actor!=0L&&character.handle!=0L) NativeCharacter.rememberAttention(character.handle,command("persistent").toString())
    }
    fun saveSettings(value:ModelSettings,callback:(Boolean)->Unit) {
        thread();value.validate();if (saving) { callback(false);return };saving=true
        cancelTurn();epoch++;transport.cancel();pendingRequest=null
        if (actor!=0L) { command("pause");if (active) command("resume") }
        storage.execute {
            var stream:java.io.FileOutputStream?=null;var ok=false
            try {
                stream=connectionFile.startWrite();stream.write(value.json().toString().toByteArray(Charsets.UTF_8));connectionFile.finishWrite(stream)
                Os.chmod(connectionFile.baseFile.path,384);ok=true
            } catch (_:Exception) { connectionFile.failWrite(stream) }
            main.post { saving=false;if (ok) { settings=value;configurationError=null } else configurationError="Could not save model connection";callback(ok) }
        }
    }
    fun inspect():JSONObject {
        thread();return JSONObject().put("ready",ready).put("saving",saving).put("foreground",authorized()).put("actor",state).put("transport",transport.inspect())
            .put("configured",settings.configured).put("actions_accepted",delivered).put("actions_declined",declined)
            .put("stale_results",stale).put("trace_events",traceEvents).put("turn_pending",pendingTurn!=null)
            .put("web",web.inspect()).put("configuration_error",configurationError?:JSONObject.NULL).put("runtime_error",runtimeError?:JSONObject.NULL)
    }
    fun testTransport(settings:ModelSettings,request:JSONObject,image:CameraImage?=null,callback:(ModelResult)->Unit):Boolean {
        thread();check(BuildConfig.DEBUG);return authorized()&&transport.submit(owner,settings,request,image,callback)
    }
    fun testCancelTransport() { thread();check(BuildConfig.DEBUG);transport.cancel() }
    fun testHoldTransportLease(milliseconds:Long) { thread();check(BuildConfig.DEBUG);transport.testHoldLease(milliseconds) }
    fun testConsumeWebFixturePlan() {
        thread();check(BuildConfig.DEBUG)
        if (!File(app.cacheDir,"web-fixture-plan.txt").exists()) return
        check(!connectionFile.baseFile.exists()&&!File(connectionFile.baseFile.path+".bak").exists())
        WebFixtureRoute.consume(app)?.let { route -> webFixture=route;web.testRoute(route) }
    }
}
