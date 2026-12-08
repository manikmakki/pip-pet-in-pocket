package org.pipcompanion.android

import android.app.Application
import org.json.JSONObject
import java.io.File
import java.util.concurrent.CancellationException
import java.util.concurrent.atomic.AtomicLong

internal data class SpokenAudio(val samples:ShortArray,val sampleRate:Int,val engine:String,val fallbackReason:String?=null)

// All synthesis/data operations belong to SpeechWorker. cancel() alone is
// thread-safe; it never waits for a model load or decoder/inference completion.
// This class produces RAM PCM only, with no output or character authority.
internal class LocalVoice(private val app:Application,private val testMissingModel:Boolean=false):AutoCloseable {
    private val gate=Any()
    private val cancelledThrough=AtomicLong(0)
    private var amy=0L
    private var fallback=0L
    private var primaryLoadFailed=false
    private var phonemizer:AmyPhonemes?=null
    private fun current(token:Long) { if (token<=cancelledThrough.get()) throw CancellationException("Voice utterance cancelled") }
    fun cancel(through:Long) {
        require(through>0);cancelledThrough.accumulateAndGet(through,::maxOf)
        synchronized(gate) {
            if (amy!=0L) NativeAmy.cancel(amy,through)
            if (fallback!=0L) NativeFallback.cancel(fallback,through)
        }
    }
    fun testNativeRunning(primary:Boolean):Boolean {
        check(BuildConfig.DEBUG)
        return synchronized(gate) { if (primary) amy!=0L&&NativeAmy.isRunning(amy) else fallback!=0L&&NativeFallback.isRunning(fallback) }
    }
    private fun loadAmy() {
        if (amy!=0L) return
        check(!primaryLoadFailed) { "Amy unavailable" }
        try {
            check(!testMissingModel||BuildConfig.DEBUG)
            val directory=VoiceAssets(app).directory("amy")
            val created=NativeAmy.create(File(directory,"espeak-ng-data").absolutePath,File(directory,if (testMissingModel) "missing-model.onnx" else "en_US-amy-low.onnx").absolutePath)
            synchronized(gate) { amy=created;cancelledThrough.get().takeIf { it>0 }?.let { NativeAmy.cancel(created,it) } }
            phonemizer=AmyPhonemes(JSONObject(File(directory,"en_US-amy-low.onnx.json").readText())) { NativeAmy.clauses(created,it) }
        } catch (error:Exception) { primaryLoadFailed=true;releaseAmy();throw error }
        catch (error:LinkageError) { primaryLoadFailed=true;releaseAmy();throw error }
    }
    private fun loadFallback() {
        if (fallback!=0L) return
        val directory=VoiceAssets(app).directory("fallback")
        val created=NativeFallback.create(directory.absolutePath)
        synchronized(gate) { fallback=created;cancelledThrough.get().takeIf { it>0 }?.let { NativeFallback.cancel(created,it) } }
    }
    fun prepare():String {
        try { loadAmy();return "piper-amy-low" }
        catch (_:Exception) { loadFallback();return "espeak-ng" }
        catch (_:LinkageError) { loadFallback();return "espeak-ng" }
    }
    fun phonemeProof(text:String):List<Pair<List<String>,LongArray>> {
        validate(text);loadAmy();return phonemizer!!.phonemes(text).map { it to phonemizer!!.ids(it) }
    }
    fun synthesize(token:Long,text:String,forceFallback:Boolean=false):SpokenAudio {
        require(token>0);validate(text);current(token);check(!forceFallback||BuildConfig.DEBUG)
        var reason:String?=null
        if (!forceFallback) {
            try {
                loadAmy();current(token);NativeAmy.begin(amy,token)
                val chunks=mutableListOf<ShortArray>();var total=0
                try {
                    for (sentence in phonemizer!!.phonemes(text)) {
                        if (sentence.isEmpty()) continue
                        current(token);val pcm=NativeAmy.infer(amy,phonemizer!!.ids(sentence));chunks.add(pcm);total+=pcm.size
                        check(total<=16000*300) { "Voice output exceeds bound" };current(token)
                    }
                    check(total>0) { "Amy produced no audio" }
                    val combined=ShortArray(total);var at=0
                    for (chunk in chunks) { chunk.copyInto(combined,at);at+=chunk.size };current(token)
                    return SpokenAudio(combined,16000,"piper-amy-low")
                } finally { chunks.forEach { it.fill(0) } }
            } catch (error:CancellationException) { throw error }
            catch (_:Exception) { current(token);reason="Amy synthesis unavailable" }
            catch (_:LinkageError) { current(token);reason="Amy runtime unavailable" }
        }
        loadFallback();current(token)
        val pcm=try { NativeFallback.synthesize(fallback,token,text) }
            catch (error:Exception) { current(token);throw error }
        try { current(token) } catch (error:CancellationException) { pcm.fill(0);throw error }
        return SpokenAudio(pcm,22050,"espeak-ng",reason)
    }
    override fun close() {
        val handles=synchronized(gate) { Pair(amy,fallback).also { amy=0;fallback=0;phonemizer=null } }
        if (handles.first!=0L) NativeAmy.destroy(handles.first)
        if (handles.second!=0L) NativeFallback.destroy(handles.second)
    }
    private fun releaseAmy() {
        val handle=synchronized(gate) { amy.also { amy=0;phonemizer=null } }
        if (handle!=0L) NativeAmy.destroy(handle)
    }
    companion object {
        fun pythonSpace(p:Int)=p in 9..13||p in 28..32||p==0x85||p==0xa0||p==0x1680||p in 0x2000..0x200a||p in listOf(0x2028,0x2029,0x202f,0x205f,0x3000)
        fun validate(text:String) {
            val points=text.codePoints().toArray()
            require(points.size in 1..400 && points.any { !pythonSpace(it) } && points.none { it==0||it in 0xd800..0xdfff }) { "Expected bounded spoken text" }
        }
    }
}
