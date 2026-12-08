package org.pipcompanion.android

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.os.Process
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.MessageDigest

// Public material only. Uses the same asynchronous client API as conversation.
// Fault injection is explicit and debug-only; it never records or plays audio.
internal class SpeechBrokerProof(private val context:Context,private val speech:SpeechWorker) {
    private val main=Handler(Looper.getMainLooper())
    private val tests=JSONArray()
    private val report=JSONObject().put("passed",false).put("simulated",true).put("production_input",false)
        .put("microphone_opened",false).put("speaker_opened",false).put("main_pid",Process.myPid()).put("tests",tests)
    private var pcm=ByteArray(0)
    private var transcript=""
    private var ended=false
    private var deadline=0L
    private fun checkResult(result:SpeechResult,next:()->Unit) {
        if (ended) { result.audio?.samples?.fill(0);return }
        try { check(result.ok) { result.reason };next() } catch (e:Exception) { finish(e.message?:"Speech proof failed") }
    }
    private fun pass(name:String,detail:JSONObject=JSONObject()) { tests.put(detail.put("name",name).put("passed",true)) }
    fun start() {
        check(BuildConfig.DEBUG);File(context.filesDir,"speech-broker-report.json").delete();deadline=SpeechWire.time()+150000
        main.postDelayed({ if (!ended) finish("Broker proof deadline") },150000)
        Thread {
            try {
                val file=File(context.cacheDir,"speech-fixtures/test.wav");val bytes=file.readBytes()
                check(bytes.size==265914&&MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it.toInt() and 255) }=="dcfea5712c43a43ba7ae8083afb39d36993e5a69c46e88b68aaa72b65cb615bb")
                val b=ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN);var at=12
                while (at+8<=bytes.size) {
                    val size=b.getInt(at+4);require(size>=0&&size<=bytes.size-at-8)
                    if (String(bytes,at,4,Charsets.US_ASCII)=="data") { pcm=bytes.copyOfRange(at+8,at+8+size);break }
                    at+=8+size+(size and 1)
                };bytes.fill(0);check(pcm.isNotEmpty())
                main.post { ready { prepare { batch() } } }
            } catch (e:Exception) { main.post { finish(e.message?:"Public fixture unavailable") } }
        }.start()
    }
    private fun ready(next:()->Unit) {
        if (ended) return
        if (speech.inspect().getBoolean("authorized")) next()
        else if (SpeechWire.time()>deadline) finish("Foreground not ready")
        else main.postDelayed({ ready(next) },100)
    }
    private fun prepare(next:()->Unit) {
        ready { speech.prepare { result -> checkResult(result) {
            val status=speech.inspect();check(status.getInt("worker_pid")!=Process.myPid()&&status.getInt("worker_pid")>0&&!status.getBoolean("body_owners_in_worker"))
            check(result.json.getBoolean("recognizer_ready")&&result.json.getString("voice_engine")=="piper-amy-low")
            pass("remote_models_ready_without_body_owners",status);next()
        } } }
    }
    private fun batch() {
        speech.recognize(pcm) { result -> checkResult(result) {
            transcript=result.json.getString("text");check(transcript.isNotEmpty());pass("public_batch_recognition",JSONObject().put("text",transcript))
            speech.beginStream { begun -> checkResult(begun) { stream(0,mutableListOf(),0) } }
        } }
    }
    private fun stream(offset:Int,segments:MutableList<String>,partials:Int) {
        val final=offset>=pcm.size
        val block=if (final) ByteArray(0) else pcm.copyOfRange(offset,minOf(pcm.size,offset+4000))
        speech.feedStream(block,final) { result -> checkResult(result) {
            result.json.optString("text").takeIf { it.isNotEmpty() }?.let { segments.add(it) }
            val count=partials+if (result.json.optString("partial").isNotEmpty()) 1 else 0
            if (!final) stream(offset+block.size,segments,count)
            else {
                check(segments.joinToString(" ")==transcript&&count>0);pass("remote_stream_matches_batch",JSONObject().put("partials",count))
                synthesis()
            }
        } };block.fill(0)
    }
    private fun synthesis() {
        speech.synthesize("Good morning. Let's play together.") { result -> checkResult(result) {
            val audio=requireNotNull(result.audio);check(audio.engine=="piper-amy-low"&&audio.sampleRate==16000&&audio.samples.any { it.toInt()!=0 })
            pass("remote_amy_pcm_received",JSONObject().put("frames",audio.samples.size));audio.samples.fill(0)
            val instance=speech.inspect().getString("worker_instance")
            speech.synthesize("I can take another quiet look.") { repeated -> checkResult(repeated) {
                val again=requireNotNull(repeated.audio);check(again.samples.isNotEmpty()&&speech.inspect().getString("worker_instance")==instance)
                pass("consecutive_pcm_transfers_on_same_worker",JSONObject().put("frames",again.samples.size));again.samples.fill(0)
                largeSynthesis()
            } }
        } }
    }
    private fun largeSynthesis() {
            speech.testRequest("test_large") { large -> checkResult(large) {
                val clip=requireNotNull(large.audio);check(clip.engine=="espeak-ng"&&clip.samples.size*2>1048576)
                pass("pcm_larger_than_binder_limit_uses_pipe",JSONObject().put("bytes",clip.samples.size*2));clip.samples.fill(0)
                // Keep the fully loaded remote process observable for the
                // independent OS-map inspection; no synthetic audio is played.
                main.postDelayed({ late() },1500)
            } }
    }
    private fun late() {
        var callbacks=0;val before=speech.inspect();speech.testDelayResults(900)
        speech.testRequest("test_late") { result ->
            callbacks++
            if (ended) return@testRequest
            try { check(!result.ok&&result.json.length()==0);pass("cancel_drops_old_output") }
            catch (e:Exception) { finish(e.message?:"Late output accepted") }
        }
        main.postDelayed({ speech.cancel();main.postDelayed({
            if (ended) return@postDelayed
            if (callbacks!=1) { finish("Cancelled callback count");return@postDelayed }
            val after=speech.inspect()
            if (after.getLong("test_held_results")<=before.getLong("test_held_results")||after.getLong("stale_results")<=before.getLong("stale_results")) { finish("No actual obsolete IPC reply was rejected");return@postDelayed }
            pass("actual_in_transit_reply_rejected",JSONObject().put("stale_results",after.getLong("stale_results")))
            prepare { fault("test_stall") { fault("test_wait") { fault("test_crash") { finish() } } } }
        },1100) },100)
    }
    private fun fault(op:String,next:()->Unit) {
        val before=speech.inspect().getInt("worker_pid");val started=SpeechWire.time()
        if (op=="test_wait") speech.testHoldLease(1800)
        speech.testRequest(op) { result ->
            if (ended) return@testRequest
            try {
                check(!result.ok&&result.audio==null&&result.json.length()==0)
                pass(op+"_does_not_complete_old_job",JSONObject().put("previous_pid",before).put("elapsed_ms",SpeechWire.time()-started).put("reason",result.reason))
                main.postDelayed({ prepare {
                    val after=speech.inspect().getInt("worker_pid");check(after>0&&after!=before)
                    pass(op+"_fresh_worker_recovers",JSONObject().put("worker_pid",after));next()
                } },if (op=="test_wait") 1900 else 400)
            } catch (e:Exception) { finish(e.message?:"Fault recovery failed") }
        }
    }
    private fun finish(error:String?=null) {
        if (ended) return;ended=true;main.removeCallbacksAndMessages(null);pcm.fill(0);speech.cancel()
        report.put("passed",error==null);error?.let { report.put("error",it) }
        val temp=File(context.filesDir,"speech-broker-report.json.new");temp.writeText(report.toString());check(temp.renameTo(File(context.filesDir,"speech-broker-report.json")))
    }
}
