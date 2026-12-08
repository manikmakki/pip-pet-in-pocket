package org.pipcompanion.android

import android.app.Application
import org.json.JSONObject

// Native handles belong to the service engine thread. Only cancel() crosses
// threads; handle publication/removal is brief and never covers model loading.
internal class SpeechEngine(private val app:Application) : AutoCloseable {
    private val gate=Any()
    private var decoder=0L
    private val voice=LocalVoice(app)
    private var cancelledThrough=0L
    private fun load() {
        if (decoder!=0L) return
        val created=NativeSpeech.create(SpeechAssets(app).recognitionModel().absolutePath)
        synchronized(gate) { decoder=created;if (cancelledThrough>0) NativeSpeech.cancel(created,cancelledThrough) }
    }
    fun prepare():JSONObject {
        val result=JSONObject().put("recognizer_ready",false)
        try { load();result.put("recognizer_ready",true) } catch (_:Exception) { result.put("recognizer_error","Recognition unavailable") }
        catch (_:LinkageError) { result.put("recognizer_error","Recognition runtime unavailable") }
        try { result.put("voice_engine",voice.prepare()) } catch (_:Exception) { result.put("voice_error","Voice unavailable") }
        catch (_:LinkageError) { result.put("voice_error","Voice runtime unavailable") }
        return result
    }
    fun recognize(token:Long,pcm:ByteArray):JSONObject { load();return JSONObject(NativeSpeech.recognize(decoder,token,pcm)) }
    fun begin(token:Long) { load();NativeSpeech.begin(decoder,token) }
    fun feed(pcm:ByteArray,final:Boolean)=JSONObject(NativeSpeech.feed(decoder,pcm,final))
    fun synthesize(token:Long,text:String,forceFallback:Boolean=false)=voice.synthesize(token,text,forceFallback)
    fun cancel(through:Long) {
        synchronized(gate) { cancelledThrough=maxOf(cancelledThrough,through);if (decoder!=0L) NativeSpeech.cancel(decoder,through) }
        voice.cancel(through)
    }
    override fun close() {
        val handle=synchronized(gate) { decoder.also { decoder=0 } }
        if (handle!=0L) NativeSpeech.destroy(handle);voice.close()
    }
}
