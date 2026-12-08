package org.pipcompanion.android

import android.app.Application
import android.os.SystemClock
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.MessageDigest
import java.util.concurrent.CancellationException
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.math.sqrt

// Explicit debug proof only. Every text/PCM export below is fixed public fixture
// material; production LocalVoice has no recording or transcript persistence.
internal object VoiceProof {
    private const val phrase="Good morning. Let's play together."
    private val phonemeTexts=listOf(phrase,"Hello, friend; how are you? Let's play!","I see 12 pebbles and 3 fireflies.",
        "Café naïve déjà vu — hello, 世界.","Say [[həˈloʊ]] again.","[[həˈloʊ]]","One.\nTwo!","[[\u0085həˈloʊ\u0085]]")
    private fun now()=SystemClock.elapsedRealtimeNanos()/1e9
    fun run(app:Application):JSONObject {
        check(BuildConfig.DEBUG)
        val report=JSONObject().put("passed",false).put("simulated",true).put("production_input",false)
            .put("microphone_opened",false).put("speaker_opened",false).put("character_effects",false)
        val tests=JSONArray();report.put("tests",tests);var token=0L
        fun next()=++token
        fun passed(name:String,detail:JSONObject=JSONObject()) { tests.put(detail.put("name",name).put("passed",true)) }
        fun rejected(name:String,action:()->Unit) { var rejected=false;try { action() } catch (_:IllegalArgumentException) { rejected=true };check(rejected) { name };passed(name) }
        val folder=File(app.cacheDir,"voice-fixtures");check(folder.isDirectory||folder.mkdirs())
        try {
            LocalVoice(app).use { voice ->
                val phonemes=JSONArray();val loadStart=now()
                for (text in phonemeTexts) {
                    val sentences=JSONArray()
                    for ((phones,ids) in voice.phonemeProof(text)) sentences.put(JSONObject().put("phones",JSONArray(phones)).put("ids",JSONArray(ids.toList())))
                    phonemes.put(JSONObject().put("text",text).put("sentences",sentences))
                }
                report.put("phonemes",phonemes).put("phoneme_load_seconds",now()-loadStart);passed("phoneme_vectors")
                fun synth(name:String,text:String=phrase,fallback:Boolean=false,save:Boolean=false):SpokenAudio {
                    val start=now();val clip=voice.synthesize(next(),text,fallback)
                    check(clip.samples.isNotEmpty()&&clip.samples.any { it.toInt()!=0 })
                    if (fallback) check(clip.engine=="espeak-ng"&&clip.sampleRate==22050) else check(clip.engine=="piper-amy-low"&&clip.sampleRate==16000)
                    val stats=statistics(clip).put("synthesis_seconds",now()-start)
                    if (save) { writeWav(File(folder,"$name.wav"),clip);stats.put("file","$name.wav") }
                    passed(name,stats);return clip
                }
                synth("amy",save=true).samples.fill(0)
                synth("fallback",fallback=true,save=true).samples.fill(0)
                synth("amy_after_fallback").samples.fill(0)
                synth("unicode_400_codepoint_boundary","a"+" ".repeat(399)).samples.fill(0)
                LocalVoice.validate("😀".repeat(400));passed("400_supplementary_codepoints_accepted")
                rejected("401_codepoints_rejected") { LocalVoice.validate("a".repeat(401)) }
                rejected("empty_rejected") { LocalVoice.validate("") }
                rejected("unicode_whitespace_rejected") { LocalVoice.validate("\u0085\u2003\u3000") }
                rejected("unpaired_surrogate_rejected") { LocalVoice.validate("\ud800") }
                val cancelled=next();voice.cancel(cancelled);var rejected=false
                try { voice.synthesize(cancelled,phrase) } catch (_:CancellationException) { rejected=true }
                check(rejected);passed("cancel_before_synthesis")
                for (primary in listOf(true,false)) {
                    val id=next();val observed=AtomicBoolean(false);val stop=AtomicBoolean(false)
                    val canceller=Thread {
                        val deadline=now()+5
                        while (!stop.get()&&now()<deadline) {
                            if (voice.testNativeRunning(primary)) { observed.set(true);voice.cancel(id);break };Thread.sleep(1)
                        }
                    }
                    val start=now();var cancelledNative=false;canceller.start()
                    try { voice.synthesize(id,"Let us play together. ".repeat(18),!primary).samples.fill(0) }
                    catch (_:CancellationException) { cancelledNative=true }
                    finally { stop.set(true);canceller.join() }
                    check(observed.get()&&cancelledNative) { "Native cancellation was not observed" }
                    passed(if (primary) "cancel_running_amy" else "cancel_running_fallback",JSONObject().put("seconds",now()-start).put("native_active_observed",observed.get()))
                    synth(if (primary) "amy_recovers_after_cancel" else "fallback_recovers_after_cancel",fallback=!primary).samples.fill(0)
                }
            }
            // An actual ORT missing-model failure must select the independent
            // fallback without a native exit, speaker access or stale Amy audio.
            LocalVoice(app,true).use { voice ->
                val clip=voice.synthesize(next(),phrase)
                check(clip.engine=="espeak-ng"&&clip.fallbackReason!=null&&clip.samples.any { it.toInt()!=0 })
                passed("actual_model_load_failure_falls_back",statistics(clip));clip.samples.fill(0)
            }
            LocalVoice(app).use { voice ->
                val clip=voice.synthesize(next(),phrase);check(clip.engine=="piper-amy-low");clip.samples.fill(0)
                passed("engines_reopen_after_close_and_load_failure")
            }
            report.put("passed",true)
        } catch (error:Exception) { report.put("error",error.message?.take(300)?:"Isolated voice proof failed") }
        catch (error:LinkageError) { report.put("error",error.message?.take(300)?:"Native voice library unavailable") }
        return report
    }
    private fun statistics(clip:SpokenAudio):JSONObject {
        var peak=0;var energy=0.0
        for (sample in clip.samples) { val value=sample.toInt();peak=maxOf(peak,kotlin.math.abs(value));energy+=value.toDouble()*value }
        val pcm=ByteBuffer.allocate(clip.samples.size*2).order(ByteOrder.LITTLE_ENDIAN);pcm.asShortBuffer().put(clip.samples)
        val bytes=pcm.array();val hash=MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it.toInt() and 255) };bytes.fill(0)
        return JSONObject().put("engine",clip.engine).put("sample_rate",clip.sampleRate).put("frames",clip.samples.size)
            .put("audio_seconds",clip.samples.size.toDouble()/clip.sampleRate).put("peak",peak).put("rms",sqrt(energy/clip.samples.size)/32768)
            .put("pcm_sha256",hash).put("fallback_reason",clip.fallbackReason).put("provider",if (clip.engine=="piper-amy-low") "CPUExecutionProvider" else "local eSpeak")
            .put("inference_threads",1)
    }
    private fun writeWav(file:File,clip:SpokenAudio) {
        val bytes=clip.samples.size*2;val header=ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
        header.put("RIFF".toByteArray()).putInt(bytes+36).put("WAVEfmt ".toByteArray()).putInt(16).putShort(1).putShort(1)
            .putInt(clip.sampleRate).putInt(clip.sampleRate*2).putShort(2).putShort(16).put("data".toByteArray()).putInt(bytes)
        file.outputStream().use { out -> out.write(header.array());val pcm=ByteBuffer.allocate(bytes).order(ByteOrder.LITTLE_ENDIAN);pcm.asShortBuffer().put(clip.samples);out.write(pcm.array());pcm.array().fill(0) }
    }
}
