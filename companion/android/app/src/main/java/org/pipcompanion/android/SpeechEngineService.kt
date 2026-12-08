package org.pipcompanion.android

import android.app.Service
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.Message
import android.os.Messenger
import android.os.ParcelFileDescriptor
import android.os.Process
import org.json.JSONObject
import java.io.File
import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean

// Bound only, unexported, in :speech. No character/session owner or hardware is
// constructed here. A responsive control thread can cancel a stuck engine;
// expiry also terminates this process if native work does not return.
class SpeechEngineService:Service() {
    private val instance=UUID.randomUUID().toString()
    private val createdAt=SpeechWire.time()
    private val controlThread=HandlerThread("Pip speech control").apply { start() }
    private val engineThread=HandlerThread("Pip speech engine",Process.THREAD_PRIORITY_BACKGROUND).apply { start() }
    private val control=Handler(controlThread.looper) { receive(it);true }
    private val worker=Handler(engineThread.looper)
    private val messenger=Messenger(control)
    private var client:Messenger?=null
    private var nonce=""
    private var leaseUntil=0L
    private var lastRequest=0L
    private var stream=0L
    private var busy:Job?=null
    @Volatile private var engine:SpeechEngine?=null // Engine-thread owner, cancel() is safe on control.
    private data class Job(val request:Long,val token:Long,val op:String,val pipe:ParcelFileDescriptor?,val active:AtomicBoolean=AtomicBoolean(true))
    override fun onCreate() {
        super.onCreate();check(!(application as PipApplication).bodyOwnersInitialized)
        control.post(watch)
    }
    override fun onBind(intent:Intent):IBinder=messenger.binder
    override fun onUnbind(intent:Intent):Boolean { control.post { Process.killProcess(Process.myPid()) };return false }
    override fun onDestroy() { control.post { Process.killProcess(Process.myPid()) };super.onDestroy() }
    private fun send(what:Int,data:Bundle) {
        data.putString("nonce",nonce);data.putString("instance",instance);data.putInt("pid",Process.myPid())
        try { client?.send(Message.obtain(null,what).apply { this.data=data }) } catch (_:Exception) { Process.killProcess(Process.myPid()) }
    }
    private fun result(request:Long,token:Long,ok:Boolean,reason:String="",json:JSONObject=JSONObject()) {
        send(SpeechWire.RESULT,Bundle().apply { putLong("request",request);putLong("token",token);putBoolean("ok",ok);putString("reason",reason);putString("json",json.toString()) })
    }
    private fun stage(job:Job,value:String) {
        control.post { if (busy===job&&job.active.get()) send(SpeechWire.STARTED,Bundle().apply {
            putLong("request",job.request);putLong("token",job.token);putString("op",job.op);putString("stage",value)
        }) }
    }
    private fun renew(data:Bundle) {
        val now=SpeechWire.time();leaseUntil=minOf(data.getLong("lease_until"),now+750)
        if (leaseUntil<=now) Process.killProcess(Process.myPid())
    }
    private fun receive(message:Message) {
        val data=message.data
        if (message.sendingUid!=Process.myUid()) { SpeechWire.pipe(data)?.close();return }
        if (message.what==SpeechWire.HELLO) {
            if (client!=null&&SpeechWire.time()>=leaseUntil) { Process.killProcess(Process.myPid());return }
            val incoming=message.replyTo ?: return
            if (client!=null && client!!.binder!=incoming.binder) { if (!client!!.binder.isBinderAlive) Process.killProcess(Process.myPid());return }
            val id=data.getString("nonce") ?: return
            if (id.length!=36) return
            client=incoming;nonce=id;renew(data)
            send(SpeechWire.WELCOME,Bundle().apply { putInt("protocol",1);putBoolean("body_owners_initialized",(application as PipApplication).bodyOwnersInitialized) });return
        }
        if (data.getString("nonce")!=nonce || message.replyTo?.binder!=client?.binder) { SpeechWire.pipe(data)?.close();return }
        when (message.what) {
            SpeechWire.LEASE -> if (SpeechWire.time()>=leaseUntil) Process.killProcess(Process.myPid()) else renew(data)
            SpeechWire.CANCEL -> cancel(data.getLong("token"))
            // Android 13's lazy Bundle can retain the parcel's duplicate of the
            // writer after getParcelable(). request() has copied/extracted all
            // fields before returning; recycle the Bundle now so pipe EOF does
            // not depend on a later GC. The Job still owns its extracted PFD.
            SpeechWire.REQUEST -> try { request(data) } finally { data.clear() }
        }
    }
    private fun cancel(through:Long) {
        if (through<=0) return
        val job=busy
        if (job!=null&&job.token<=through) {
            job.active.set(false);runCatching { job.pipe?.closeWithError("Cancelled") }
            runCatching { engine?.cancel(through) }
            control.postDelayed({ if (busy===job) Process.killProcess(Process.myPid()) },500)
        }
        if (stream in 1..through) { stream=0;runCatching { engine?.cancel(through) } }
    }
    private fun request(data:Bundle) {
        val request=data.getLong("request");val token=data.getLong("token");val op=data.getString("op")?:""
        val pipe=SpeechWire.pipe(data)
        if (request<=lastRequest||token<=0||SpeechWire.time()>=leaseUntil||busy!=null) {
            pipe?.close();result(request,token,false,"Speech worker busy or expired");return
        }
        lastRequest=request
        val allowed=setOf("prepare","recognize","synthesize","stream_begin","stream_feed","stream_end")
        if (op !in allowed && !(BuildConfig.DEBUG&&op in setOf("proof_voice","proof_recognition","test_crash","test_stall","test_late","test_large","test_wait"))) {
            pipe?.close();result(request,token,false,"Unknown speech operation");return
        }
        if ((op=="stream_feed"||op=="stream_end")&&stream!=token) { pipe?.close();result(request,token,false,"Obsolete stream");return }
        if (op !in setOf("stream_feed","stream_end")&&stream!=0L) { pipe?.close();result(request,token,false,"Speech stream still open");return }
        val pcm=data.getByteArray("pcm")
        if (pcm!=null && (pcm.size>480000||pcm.size%2!=0||(op=="stream_feed"&&pcm.size>8000))) { pcm.fill(0);pipe?.close();result(request,token,false,"Invalid PCM");return }
        val text=data.getString("text")?:""
        if (op=="synthesize") try { LocalVoice.validate(text);require(pipe!=null) } catch (_:Exception) { pipe?.close();result(request,token,false,"Invalid spoken request");return }
        val job=Job(request,token,op,pipe);busy=job
        send(SpeechWire.STARTED,Bundle().apply { putLong("request",request);putLong("token",token);putString("op",op) })
        worker.post {
            var ok=false;var response=JSONObject();var reason="Speech engine unavailable"
            try {
                if (!job.active.get()) throw IllegalStateException("Cancelled")
                if (engine==null) engine=SpeechEngine(application)
                when (op) {
                    "prepare" -> response=engine!!.prepare()
                    "recognize" -> response=engine!!.recognize(token,pcm?:ByteArray(0))
                    "synthesize","test_large" -> {
                        stage(job,"synthesis")
                        val clip=engine!!.synthesize(token,if (op=="test_large") "1 ".repeat(200) else text,op=="test_large")
                        try {
                            stage(job,"transfer")
                            response=JSONObject().put("engine",clip.engine).put("sample_rate",clip.sampleRate).put("frames",clip.samples.size)
                                .put("fallback_reason",clip.fallbackReason)
                            SpeechWire.write(pipe!!,clip.samples) { job.active.get() }
                        } finally { clip.samples.fill(0) }
                    }
                    "stream_begin" -> engine!!.begin(token)
                    "stream_feed","stream_end" -> response=engine!!.feed(pcm?:ByteArray(0),op=="stream_end")
                    "proof_voice","proof_recognition" -> {
                        engine!!.close();engine=null
                        val proof=if (op=="proof_voice") VoiceProof.run(application) else RecognitionProof(application).run()
                        proof.put("worker_pid",Process.myPid()).put("worker_instance",instance).put("body_owners_initialized",(application as PipApplication).bodyOwnersInitialized)
                        val name=if (op=="proof_voice") "voice-fixture-report.json" else "speech-fixture-report.json"
                        if (job.active.get()) { val target=File(filesDir,name);val temp=File(target.path+".new");temp.writeText(proof.toString());check(temp.renameTo(target)) }
                        response.put("proof_passed",proof.getBoolean("passed"))
                    }
                    "test_crash" -> NativeSpeech.testAbort()
                    "test_stall" -> NativeSpeech.testHang(5000)
                    "test_late" -> response.put("text","obsolete public fixture")
                    "test_wait" -> Thread.sleep(2500)
                }
                ok=job.active.get();if (ok) reason=""
            } catch (_:Exception) { reason=if (job.active.get()) "Speech engine unavailable" else "Speech request cancelled" }
            catch (_:LinkageError) { reason="Speech runtime unavailable" }
            finally { pcm?.fill(0);runCatching { pipe?.close() } }
            control.post {
                if (busy!==job) return@post
                busy=null
                if (ok&&job.active.get()&&SpeechWire.time()<leaseUntil) {
                    if (op=="stream_begin") stream=token
                    if (op=="stream_end") stream=0
                    result(request,token,true,json=response)
                } else { stream=0;result(request,token,false,if (reason.isEmpty()) "Speech request expired" else reason) }
            }
        }
    }
    private val watch=object:Runnable {
        override fun run() {
            if (client==null&&SpeechWire.time()-createdAt>1500) { Process.killProcess(Process.myPid());return }
            if (client!=null&&(!client!!.binder.isBinderAlive||SpeechWire.time()>=leaseUntil)) {
                // No job, model, stream or client survives a lost body lease.
                Process.killProcess(Process.myPid());return
            }
            control.postDelayed(this,100)
        }
    }
}
