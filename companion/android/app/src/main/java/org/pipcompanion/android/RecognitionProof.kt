package org.pipcompanion.android

import android.app.Application
import android.os.SystemClock
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.MessageDigest

// Fixed public fixtures only. Called on the remote service's single engine worker.
internal class RecognitionProof(private val app:Application) {
    private var decoder=0L
    private var token=0L
    private fun now()=SystemClock.elapsedRealtimeNanos()/1e9
    private fun next()=++token
    private fun load() { if (decoder==0L) decoder=NativeSpeech.create(SpeechAssets(app).recognitionModel().absolutePath) }
    fun run():JSONObject {
        check(BuildConfig.DEBUG)
        val report=JSONObject().put("passed",false).put("simulated",true).put("production_input",false)
            .put("microphone_opened",false).put("character_effects",false)
        var pcm=ByteArray(0)
        try {
            val fixture=File(app.cacheDir,"speech-fixtures/test.wav");require(fixture.length()==265914L)
            val wav=fixture.readBytes()
            val hash=MessageDigest.getInstance("SHA-256").digest(wav).joinToString("") { "%02x".format(it.toInt() and 255) }
            require(hash=="dcfea5712c43a43ba7ae8083afb39d36993e5a69c46e88b68aaa72b65cb615bb")
            pcm=decodeFixture(wav);wav.fill(0)
            val loadStarted=now();load();report.put("load_seconds",now()-loadStarted).put("fixture_sha256",hash)
            val tests=JSONArray()
            fun passed(name:String,result:JSONObject=JSONObject()) { tests.put(result.put("name",name).put("passed",true)) }
            fun rejected(name:String,action:()->Unit) {
                var rejected=false;try { action() } catch (_:IllegalArgumentException) { rejected=true }
                check(rejected) { "Expected rejection: $name" };passed(name)
            }
            val batch=JSONObject(NativeSpeech.recognize(decoder,next(),pcm))
            check(batch.getString("text").isNotBlank())
            check(batch.getDouble("audio_seconds")==pcm.size/32000.0);passed("batch",batch)
            NativeSpeech.begin(decoder,next());val streamStarted=now();val segments=mutableListOf<String>();var partials=0
            for (at in pcm.indices step 4000) {
                val block=pcm.copyOfRange(at,minOf(pcm.size,at+4000))
                val result=JSONObject(NativeSpeech.feed(decoder,block,false));block.fill(0)
                result.getString("text").takeIf { it.isNotEmpty() }?.let { segments.add(it) }
                if (result.getString("partial").isNotEmpty()) partials++
            }
            val final=JSONObject(NativeSpeech.feed(decoder,ByteArray(0),true));final.getString("text").takeIf { it.isNotEmpty() }?.let { segments.add(it) }
            val text=segments.joinToString(" ");check(text==batch.getString("text") && partials>0)
            passed("stream",JSONObject().put("text",text).put("nonempty_partials",partials).put("decode_seconds",now()-streamStarted))
            val empty=JSONObject(NativeSpeech.recognize(decoder,next(),ByteArray(0)))
            check(empty.getString("text").isEmpty() && !JSONObject(NativeSpeech.inspect(decoder)).getBoolean("stream_open"));passed("empty",empty)
            rejected("odd_pcm") { NativeSpeech.recognize(decoder,next(),ByteArray(3)) }
            rejected("over_15_seconds") { NativeSpeech.recognize(decoder,next(),ByteArray(480002)) }
            NativeSpeech.begin(decoder,next())
            rejected("oversized_stream_block") { NativeSpeech.feed(decoder,ByteArray(8002),false) }
            check(!JSONObject(NativeSpeech.inspect(decoder)).getBoolean("stream_open"))
            NativeSpeech.begin(decoder,next())
            repeat(60) { NativeSpeech.feed(decoder,ByteArray(8000),false) }
            check(JSONObject(NativeSpeech.inspect(decoder)).getInt("frames")==240000);passed("exact_15_seconds")
            rejected("cumulative_stream_limit") { NativeSpeech.feed(decoder,ByteArray(2),false) }
            check(!JSONObject(NativeSpeech.inspect(decoder)).getBoolean("stream_open"))
            val cancelled=next();NativeSpeech.cancel(decoder,cancelled)
            rejected("cancel_before_begin") { NativeSpeech.begin(decoder,cancelled) }
            val active=next();NativeSpeech.begin(decoder,active);NativeSpeech.cancel(decoder,active)
            rejected("cancel_live_stream") { NativeSpeech.feed(decoder,pcm.copyOfRange(0,4000),false) }
            check(!JSONObject(NativeSpeech.inspect(decoder)).getBoolean("stream_open"))
            val inFlight=next();val cancellation=Thread { Thread.sleep(20);NativeSpeech.cancel(decoder,inFlight) }
            val longPcm=ByteArray(480000) { pcm[it%pcm.size] };val cancelStarted=now()
            cancellation.start()
            try { rejected("cancel_native_decode") { NativeSpeech.recognize(decoder,inFlight,longPcm) } }
            finally { cancellation.join();longPcm.fill(0) }
            report.put("cancel_seconds",now()-cancelStarted)
            val recovery=JSONObject(NativeSpeech.recognize(decoder,next(),pcm))
            check(recovery.getString("text")==batch.getString("text"));passed("fresh_token_after_cancel")
            rejected("token_reuse") { NativeSpeech.begin(decoder,token) }
            report.put("tests",tests).put("engine",JSONObject(NativeSpeech.inspect(decoder))).put("passed",true)
        } catch (error:Exception) { report.put("error",error.message?.take(300)?:"Isolated recognition proof failed") }
        finally {
            pcm.fill(0)
            // The isolated proof releases its model; normal startup stays lazy.
            if (decoder!=0L) { NativeSpeech.destroy(decoder);decoder=0L }
        }
        return report
    }
    private fun decodeFixture(wav:ByteArray):ByteArray {
        val b=ByteBuffer.wrap(wav).order(ByteOrder.LITTLE_ENDIAN)
        fun tag(at:Int)=String(wav,at,4,Charsets.US_ASCII)
        require(tag(0)=="RIFF" && tag(8)=="WAVE" && b.getInt(4)+8==wav.size)
        var at=12;var format=false;var pcm:ByteArray?=null
        while (at+8<=wav.size) {
            val size=b.getInt(at+4);require(size>=0&&size<=wav.size-at-8)
            if (tag(at)=="fmt ") {
                require(!format && size>=16 && b.getShort(at+8).toInt()==1 && b.getShort(at+10).toInt()==1 && b.getInt(at+12)==16000 && b.getInt(at+16)==32000 && b.getShort(at+20).toInt()==2 && b.getShort(at+22).toInt()==16);format=true
            } else if (tag(at)=="data") { require(pcm==null);pcm=wav.copyOfRange(at+8,at+8+size) }
            at+=8+size+(size and 1)
        }
        require(format);return requireNotNull(pcm).also { require(it.size<=480000 && it.size%2==0) }
    }
}
