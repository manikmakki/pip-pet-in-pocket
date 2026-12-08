package org.pipcompanion.android

import android.app.Application
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.Message
import android.os.Messenger
import android.os.ParcelFileDescriptor
import android.os.Process
import org.json.JSONObject
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.UUID
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong

internal data class SpeechResult(val ok:Boolean,val token:Long,val reason:String="",val json:JSONObject=JSONObject(),val audio:SpokenAudio?=null)

// Main-thread broker only. Native engines live in :speech; this process retains
// body/turn authority, bounded IPC and the sole character/audio owners.
internal class SpeechWorker(private val app:Application) {
    private val main=Handler(Looper.getMainLooper())
    private val io=ThreadPoolExecutor(1,1,0,TimeUnit.SECONDS,ArrayBlockingQueue<Runnable>(1),ThreadPoolExecutor.AbortPolicy())
    private val nonce=UUID.randomUUID().toString()
    private var owner=""
    private var active=false
    private var at=0L
    private var epoch=0L
    private var counter=0L
    private var remote:Messenger?=null
    private var replies:Messenger?=null
    private var connection:ServiceConnection?=null
    private var binder:IBinder?=null
    private var pid=0
    private var instance=""
    private var welcomed=false
    private var remoteBodyOwners=false
    private var pending:Job?=null
    private var stream=0L
    private var fixture:String?=null
    private var reason="Speech is idle"
    private var lastStage="idle";private var lastPipeBytes=0L
    private var completed=0L
    private var cancelled=0L
    private var failures=0L
    private var dropped=0L
    private var heldLeaseUntil=0L
    private var heldResultsUntil=0L
    private var heldResults=0L
    private data class Job(val id:Long,val token:Long,val owner:String,val op:String,val input:Bundle,val deadline:Long,
        val callback:(SpeechResult)->Unit,val live:AtomicBoolean=AtomicBoolean(true),var sent:Boolean=false,
        var metadata:Bundle?=null,var pcm:ByteArray?=null,var ioDone:Boolean=false,var stage:String="queued",val bytesRead:AtomicLong=AtomicLong(0))
    private fun thread()=check(Looper.myLooper()==Looper.getMainLooper())
    private fun authorized()=active&&owner.isNotEmpty()&&SpeechWire.time()-at in 0..500
    fun attach(body:String) { thread();configure(body,false) }
    fun configure(body:String,foreground:Boolean) {
        thread();val now=SpeechWire.time()
        val revoke=owner!=body||active&&!foreground||active&&foreground&&now-at !in 0..500
        owner=body;active=foreground;at=now
        if (revoke) reset("Speech ownership changed",true)
        if (authorized()) {
            val proof=fixture
            if (proof!=null&&pending==null) { fixture=null;submit(proof,Bundle(),45000,callback={}) }
        }
    }
    fun detach(body:String) { thread();if (owner!=body) return;fixture=null;configure(body,false);owner="" }
    fun prepare(callback:(SpeechResult)->Unit)=submit("prepare",Bundle(),15000,callback)
    fun recognize(pcm:ByteArray,callback:(SpeechResult)->Unit):Long {
        require(pcm.size<=480000&&pcm.size%2==0)
        return submit("recognize",Bundle().apply { putByteArray("pcm",pcm.copyOf()) },15000,callback)
    }
    fun synthesize(text:String,callback:(SpeechResult)->Unit):Long {
        LocalVoice.validate(text)
        return submit("synthesize",Bundle().apply { putString("text",text) },60000,callback)
    }
    fun beginStream(callback:(SpeechResult)->Unit)=submit("stream_begin",Bundle(),15000,callback)
    fun feedStream(pcm:ByteArray,final:Boolean,callback:(SpeechResult)->Unit):Long {
        require(pcm.size<=8000&&pcm.size%2==0)
        return submit(if (final) "stream_end" else "stream_feed",Bundle().apply { putByteArray("pcm",pcm.copyOf()) },10000,callback,stream)
    }
    fun cancel() { thread();fixture=null;reset("Speech request cancelled",true) }
    fun inspect():JSONObject {
        thread();return JSONObject().put("bound",connection!=null).put("ready",welcomed).put("worker_pid",pid).put("worker_instance",instance)
            .put("main_pid",Process.myPid()).put("body_owners_in_worker",remoteBodyOwners).put("active",pending!=null).put("stream_open",stream!=0L)
            .put("owner",owner).put("authorized",authorized()).put("op",pending?.op?:"").put("request",pending?.id?:0)
            .put("reason",reason).put("completed",completed).put("cancelled",cancelled).put("failures",failures).put("stale_results",dropped)
            .put("stage",pending?.stage?:lastStage).put("pipe_bytes",pending?.bytesRead?.get()?:lastPipeBytes)
            .put("test_held_results",heldResults)
    }
    fun proveRecognitionFixtures()=proof("proof_recognition","speech-fixture-report.json")
    fun proveVoiceFixtures()=proof("proof_voice","voice-fixture-report.json")
    fun testWarm() { thread();check(BuildConfig.DEBUG);fixture="prepare";if (authorized()) configure(owner,true) }
    private fun proof(op:String,file:String) { thread();check(BuildConfig.DEBUG);File(app.filesDir,file).delete();fixture=op;if (authorized()) configure(owner,true) }
    fun testRequest(op:String,callback:(SpeechResult)->Unit):Long {
        thread();check(BuildConfig.DEBUG&&op in setOf("test_crash","test_stall","test_late","test_large","test_wait"))
        return submit(op,Bundle(),if (op=="test_stall") 1200 else 15000,callback)
    }
    fun testHoldLease(milliseconds:Int) { thread();check(BuildConfig.DEBUG&&milliseconds in 1..2000);heldLeaseUntil=SpeechWire.time()+milliseconds }
    fun testDelayResults(milliseconds:Int) { thread();check(BuildConfig.DEBUG&&milliseconds in 1..2000);heldResultsUntil=SpeechWire.time()+milliseconds }
    private fun submit(op:String,input:Bundle,timeout:Long,callback:(SpeechResult)->Unit,nativeToken:Long=0):Long {
        thread();val id=++counter;val token=if (nativeToken>0) nativeToken else id
        if (!authorized()||pending!=null||((op=="stream_feed"||op=="stream_end")&&nativeToken==0L)||
            (stream!=0L&&op !in setOf("stream_feed","stream_end"))) {
            input.getByteArray("pcm")?.fill(0);callback(SpeechResult(false,token,"Speech is not ready"));return token
        }
        val job=Job(id,token,owner,op,input,SpeechWire.time()+timeout,callback);pending=job;reason="Preparing speech worker"
        if (connection==null) bind() else dispatch()
        main.removeCallbacks(pulse);main.post(pulse);return token
    }
    private fun bind() {
        val expected=++epoch
        replies=Messenger(Handler(Looper.getMainLooper()) { message ->
            val delay=heldResultsUntil-SpeechWire.time()
            if (BuildConfig.DEBUG&&expected==epoch&&message.what==SpeechWire.RESULT&&pending?.op=="test_late"&&delay>0) {
                // Hold an actual received IPC reply, not a fabricated result.
                // Recheck the original binding epoch when delivery resumes.
                val copy=Message.obtain(message);heldResults++
                main.postDelayed({ try { if (expected==epoch) receive(copy) else dropped++ } finally { copy.recycle() } },delay)
            } else if (expected==epoch) receive(message) else dropped++
            true
        })
        val created=object:ServiceConnection {
            override fun onServiceConnected(name:ComponentName,service:IBinder) {
                if (expected!=epoch) return
                binder=service;remote=Messenger(service)
                send(SpeechWire.HELLO,Bundle().apply { putLong("lease_until",at+750) })
            }
            override fun onServiceDisconnected(name:ComponentName) { if (expected==epoch) fail("Speech worker stopped") }
            override fun onBindingDied(name:ComponentName) { if (expected==epoch) fail("Speech binding stopped") }
            override fun onNullBinding(name:ComponentName) { if (expected==epoch) fail("Speech worker unavailable") }
        }
        connection=created
        try { if (!app.bindService(Intent(app,SpeechEngineService::class.java),created,Context.BIND_AUTO_CREATE)) fail("Speech worker unavailable") }
        catch (_:Exception) { fail("Speech worker unavailable") }
    }
    private fun send(what:Int,data:Bundle):Boolean {
        data.putString("nonce",nonce)
        return try { remote?.send(Message.obtain(null,what).apply { this.data=data;replyTo=replies });remote!=null }
        catch (_:Exception) { fail("Speech connection unavailable");false }
    }
    private fun receive(message:Message) {
        val data=message.data
        if (data.getString("nonce")!=nonce) { dropped++;return }
        if (message.what==SpeechWire.WELCOME) {
            val workerPid=data.getInt("pid")
            if (data.getInt("protocol")!=1||workerPid<=0||workerPid==Process.myPid()||data.getBoolean("body_owners_initialized")) { fail("Invalid speech worker");return }
            pid=workerPid;instance=data.getString("instance")?:"";remoteBodyOwners=data.getBoolean("body_owners_initialized");welcomed=true
            dispatch();return
        }
        if (data.getString("instance")!=instance||data.getInt("pid")!=pid) { dropped++;return }
        val job=pending
        if (job==null||data.getLong("request")!=job.id||data.getLong("token")!=job.token||!job.live.get()||job.owner!=owner||!authorized()) { dropped++;return }
        when (message.what) {
            SpeechWire.STARTED -> {
                job.stage=data.getString("stage")?.takeIf { it in setOf("engine","synthesis","transfer") }?:"engine"
                reason="Speech engine ${job.op}"
            }
            SpeechWire.RESULT -> { job.metadata=data;finish(job) }
        }
    }
    private fun dispatch() {
        val job=pending ?: return
        if (!welcomed||job.sent) return
        if (!authorized()||job.owner!=owner||SpeechWire.time()>=job.deadline) { reset("Speech request expired",true);return }
        val data=Bundle(job.input).apply { putLong("request",job.id);putLong("token",job.token);putString("op",job.op) }
        var writer:ParcelFileDescriptor?=null
        if (job.op in setOf("synthesize","test_large")) {
            val pipe=ParcelFileDescriptor.createReliablePipe();writer=pipe[1];data.putParcelable("output",writer)
            try {
                io.execute {
                    var bytes:ByteArray?=null
                    try { bytes=SpeechWire.read(pipe[0],{ job.live.get() }) { job.bytesRead.set(it.toLong()) } }
                    catch (_:Exception) { runCatching { pipe[0].close() } }
                    val received=bytes
                    main.post {
                        if (pending!==job||!job.live.get()) { received?.fill(0);return@post }
                        job.ioDone=true;job.pcm=received;finish(job)
                    }
                }
            } catch (_:Exception) { pipe.forEach { runCatching { it.close() } };fail("Speech transfer unavailable");return }
        }
        job.sent=true
        try { send(SpeechWire.REQUEST,data) } finally { runCatching { writer?.close() };job.input.getByteArray("pcm")?.fill(0);job.input.clear() }
    }
    private fun finish(job:Job) {
        val metadata=job.metadata ?: return
        if (metadata.getBoolean("ok")&&job.op in setOf("synthesize","test_large")&&!job.ioDone) return
        var audio:SpokenAudio?=null;var json=JSONObject();var ok=metadata.getBoolean("ok")
        try {
            val raw=metadata.getString("json")?:"{}";require(raw.length<=32768);json=JSONObject(raw)
            if (ok&&job.op in setOf("synthesize","test_large")) {
                val pcm=requireNotNull(job.pcm);val frames=json.getInt("frames");val rate=json.getInt("sample_rate")
                require(rate in listOf(16000,22050)&&frames in 1..rate*300&&pcm.size==frames*2)
                val samples=ShortArray(frames);ByteBuffer.wrap(pcm).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().get(samples)
                audio=SpokenAudio(samples,rate,json.getString("engine"),json.optString("fallback_reason").takeIf { it.isNotEmpty()&&it!="null" })
            }
        } catch (_:Exception) { ok=false }
        job.pcm?.fill(0);job.pcm=null
        if (!authorized()||job.owner!=owner||SpeechWire.time()>=job.deadline) { audio?.samples?.fill(0);reset("Speech request expired",true);return }
        pending=null;job.live.set(false)
        lastStage=job.stage;lastPipeBytes=job.bytesRead.get()
        if (ok) {
            if (job.op=="stream_begin") stream=job.token
            if (job.op=="stream_end") stream=0
            completed++;reason="Speech is ready";job.callback(SpeechResult(true,job.token,json=json,audio=audio))
        } else { audio?.samples?.fill(0);failures++;reason=metadata.getString("reason")?.take(100)?.takeIf { it.isNotBlank() }?:"Speech engine unavailable";closeBinding();job.callback(SpeechResult(false,job.token,reason)) }
    }
    private fun fail(message:String) { failures++;reset(message,false) }
    private fun reset(message:String,cancellation:Boolean) {
        val job=pending;pending=null;stream=0
        if (job!=null) { lastStage=job.stage;lastPipeBytes=job.bytesRead.get() }
        job?.live?.set(false);job?.pcm?.fill(0);job?.input?.getByteArray("pcm")?.fill(0);job?.input?.clear()
        if (job!=null&&cancellation) cancelled++
        reason=message;closeBinding()
        job?.callback?.invoke(SpeechResult(false,job.token,message))
    }
    private fun closeBinding() {
        epoch++;welcomed=false
        val previousBinder=binder;val previousPid=pid
        binder=null;pid=0;instance="";remote=null;replies=null
        // Only the authenticated currently-live service PID can be terminated.
        if (previousPid>0&&previousPid!=Process.myPid()&&previousBinder?.isBinderAlive==true) runCatching { Process.killProcess(previousPid) }
        connection?.let { runCatching { app.unbindService(it) } };connection=null
        main.removeCallbacks(pulse)
    }
    private val pulse=object:Runnable {
        override fun run() {
            if (connection==null) return
            if (!authorized()) { reset("Speech foreground lease expired",true);return }
            if (pending?.let { SpeechWire.time()>=it.deadline }==true) { fail("Speech request timed out");return }
            if (remote!=null&&SpeechWire.time()>=heldLeaseUntil) send(SpeechWire.LEASE,Bundle().apply { putLong("lease_until",at+750) })
            if (connection!=null) main.postDelayed(this,100)
        }
    }
}
