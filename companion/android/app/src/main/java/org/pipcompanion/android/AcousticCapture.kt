package org.pipcompanion.android

import android.Manifest
import android.app.Application
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTimestamp
import android.media.MediaRecorder
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import org.json.JSONObject
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.atomic.AtomicReference

// Private component of the sole AudioOutput owner. Only its worker opens, reads
// and releases a recorder. A separate lease watchdog may stop that same recorder
// if foreground/consent expires or the audio worker stalls. It never acquires one.
internal class AcousticCapture(private val app:Application) {
    private data class Context(val owner:String="",val active:Boolean=false,val enabled:Boolean=false,val generation:Long=0,
        val revision:Long=0,val interaction:Double=0.0,val at:Long=0)
    private class Recorder(val audio:AudioRecord,val owner:String,val generation:Long,val serial:Long,val opened:Double,val speechToken:Long=0) {
        val lock=Any();val stopped=AtomicBoolean(false);val deadline=AtomicLong(0)
        var frames=0L;var lastPoll=opened;var lastData=opened
        fun stop()=synchronized(lock) {
            if (!stopped.get()) { if (audio.recordingState==AudioRecord.RECORDSTATE_RECORDING) audio.stop();stopped.set(true) }
        }
    }
    private val context=AtomicReference(Context())
    private data class VoiceAuthority(val owner:String="",val active:Boolean=false,val at:Long=0)
    private val voiceAuthority=AtomicReference(VoiceAuthority())
    private val voiceToken=AtomicLong(0)
    private val voiceRelease=AtomicLong(0)
    private var speechId=0L
    private var speechPcm=ByteArray(0)
    private var speechBytes=0
    private var speechDiscard=0
    private var speechDone:((ByteArray?,String)->Unit)?=null
    private var speechStream:VoiceStream?=null
    private var speechFrames=0L
    private val leased=AtomicReference<Recorder?>(null)
    private val pending=AtomicReference<String?>(null)
    private val report=AtomicReference("{}")
    private val suppressedUntil=AtomicLong(0)
    private val guardStops=AtomicLong(0)
    private val guardFault=AtomicReference<String?>(null)
    private val guardThread=HandlerThread("Pip microphone lease").apply { start() }
    private val guard=Handler(guardThread.looper)
    private val guarded=AtomicBoolean(false)
    private val manager=app.getSystemService(AudioManager::class.java)
    private var record:Recorder?=null // Audio owner worker only, including revoked handles awaiting release.
    private var native=0L
    private var sequence=0L
    private var opened=0L
    private var blocks=0L
    private var samples=0L
    private var resumeAt=0.0
    private var retryAt=0.0
    private var lastCaptureAt=0.0
    private var timestampAvailable=false
    private var partialCount=0
    private val partial=ShortArray(800)
    private val drain=ShortArray(6400)
    private var reason="Sound awareness is off"
    private var fault:String?=null
    private var teardownBlocked=false
    private var lastPublish=0.0
    private fun now()=SystemClock.uptimeMillis()/1000.0
    fun permission()=app.checkSelfPermission(Manifest.permission.RECORD_AUDIO)==PackageManager.PERMISSION_GRANTED
    fun configureVoice(owner:String,active:Boolean) {
        val old=voiceAuthority.get();val time=SystemClock.elapsedRealtime()
        if (old.owner!=owner||!active||old.active&&time-old.at !in 0..500) voiceToken.set(0)
        voiceAuthority.set(VoiceAuthority(owner,active,time))
    }
    private fun voiceAllowed(owner:String,token:Long):Boolean {
        val c=voiceAuthority.get()
        return token>0&&voiceToken.get()==token&&c.owner==owner&&c.active&&SystemClock.elapsedRealtime()-c.at in 0..500
    }
    fun requestVoice(owner:String,token:Long):Boolean {
        val c=voiceAuthority.get()
        if (token<=0||c.owner!=owner||!c.active||SystemClock.elapsedRealtime()-c.at !in 0..500) return false
        voiceToken.set(token);voiceRelease.set(0);return true
    }
    fun releaseVoice(token:Long) { if (voiceToken.get()==token) voiceRelease.set(token) }
    fun revokeVoice(token:Long=voiceToken.get()) { voiceToken.compareAndSet(token,0) }
    // Audio owner worker only. The existing open/read/release path is reused.
    fun beginVoice(owner:String,token:Long,stream:VoiceStream?=null,done:(ByteArray?,String)->Unit):Boolean {
        if (!voiceAllowed(owner,token)||!stop("Hold to talk")) return false
        if (speechId!=0L) finishVoice(false,"Superseded")
        speechId=token;speechDone=done;speechStream=stream;speechPcm=ByteArray(if (stream==null) 384000 else 0);speechBytes=0
        speechDiscard=(minOf(.3,maxOf(0.0,suppressedUntil.get()/1000.0-now()))*16000).toInt()
        try {
            check(permission()&&!manager.isMicrophoneMute&&manager.mode==AudioManager.MODE_NORMAL)
            open(Context(owner=owner),now(),token)
            check(record?.speechToken==token)
        } catch (_:Exception) { finishVoice(false,"Microphone unavailable");return false }
        return true
    }
    private fun finishVoice(submit:Boolean,message:String="") {
        val id=speechId;val done=speechDone;val owner=record?.owner?:voiceAuthority.get().owner
        val allowed=submit&&voiceAllowed(owner,id)
        val pcm=if (allowed) (if (speechStream==null) speechPcm.copyOf(speechBytes) else ByteArray(0)) else null
        if (!allowed) speechStream?.clear()
        speechId=0;speechDone=null;speechStream=null;voiceToken.compareAndSet(id,0);voiceRelease.compareAndSet(id,0)
        speechPcm.fill(0);speechPcm=ByteArray(0);speechBytes=0
        val stopped=stop(if (submit) "Utterance complete" else message)
        if (!stopped) pcm?.fill(0)
        done?.invoke(if (stopped) pcm else null,if (!stopped) "Microphone teardown unavailable" else message)
    }
    fun update(owner:String,active:Boolean,enabled:Boolean,revision:Long,interaction:Double):Boolean {
        val old=context.get();val changed=old.owner!=owner||old.active!=active||old.enabled!=enabled
        val next=Context(owner,active,enabled,old.generation+(if (changed) 1 else 0),revision,interaction,SystemClock.uptimeMillis())
        context.set(next)
        if (changed||old.revision!=revision) pending.set(null)
        return changed||active&&enabled
    }
    fun revoke(owner:String) { val c=context.get();if (c.owner==owner) update(owner,false,false,c.revision,c.interaction) }
    fun suppress(until:Double) {
        if (!until.isFinite()) return
        suppressedUntil.updateAndGet { maxOf(it,(until*1000).toLong()) };pending.set(null)
    }
    fun suppressed()=SystemClock.uptimeMillis()<suppressedUntil.get()
    private fun authorized(c:Context,time:Long)=c.active&&c.enabled&&c.owner.isNotEmpty()&&time-c.at in 0..500&&!suppressed()
    private fun authorized(r:Recorder):Boolean {
        if (r.speechToken>0) return voiceAllowed(r.owner,r.speechToken)&&!r.stopped.get()
        // As with the camera lease, sample the cross-thread authority before
        // its clock; a concurrent fresh renewal must not appear to be future.
        val c=context.get();return authorized(c,SystemClock.uptimeMillis())&&c.owner==r.owner&&c.generation==r.generation&&!r.stopped.get()
    }
    private val watch=object:Runnable {
        override fun run() {
            val r=leased.get();val time=SystemClock.uptimeMillis()
            if (r!=null && (!authorized(r)||time>=r.deadline.get())) {
                if (leased.compareAndSet(r,null)) {
                    pending.set(null);guardStops.incrementAndGet()
                    try { r.stop() } catch (_:Exception) { guardFault.set("Microphone teardown unavailable") }
                }
            }
            if (leased.get()!=null) guard.postDelayed(this,25)
            else { guarded.set(false);if (leased.get()!=null) startGuard() }
        }
    }
    private fun startGuard() { if (guarded.compareAndSet(false,true)) guard.post(watch) }
    // Worker only. A failed teardown retains its handle and prevents another
    // capture/output owner from being started over an unconfirmed recorder.
    fun stop(message:String,settle:Double=.3):Boolean {
        reason=message;resumeAt=maxOf(resumeAt,now()+settle);partialCount=0;partial.fill(0);drain.fill(0);pending.set(null)
        if (native!=0L) NativeAcoustic.pause(native)
        val r=record ?: return true
        r.deadline.set(0);leased.compareAndSet(r,null)
        try {
            synchronized(r.lock) { r.stop();r.audio.release();check(r.audio.state==AudioRecord.STATE_UNINITIALIZED) }
            record=null;teardownBlocked=false;guardFault.set(null)
        } catch (_:Exception) { teardownBlocked=true;fault="Microphone teardown unavailable";return false }
        return true
    }
    private fun unavailable(message:String,at:Double) {
        stop(message);fault=message;retryAt=at+5
    }
    fun tick(at:Double,busy:Boolean,settlingUntil:Double) {
        if (speechId!=0L) {
            val r=record
            try {
                check(r!=null&&r.speechToken==speechId&&voiceAllowed(r.owner,speechId)&&leased.get()==r&&!r.stopped.get())
                check(permission()&&!manager.isMicrophoneMute&&manager.mode==AudioManager.MODE_NORMAL)
                if (Build.VERSION.SDK_INT>=29) check(r.audio.activeRecordingConfiguration?.isClientSilenced!=true)
                check(at-r.lastPoll<=.4&&at-r.lastData<=.4)
                r.deadline.set(SystemClock.uptimeMillis()+500);startGuard();readVoice(r,at)
                if (speechId!=0L&&(voiceRelease.get()==speechId||at-r.opened>=12||speechBytes>=384000)) finishVoice(true)
            } catch (_:Exception) { finishVoice(false,"Microphone unavailable or paused") }
            publish(at);return
        }
        val c=context.get();val time=SystemClock.uptimeMillis()
        try {
            when {
                !c.enabled || !c.active || time-c.at !in 0..500 -> stop(if (!c.enabled) "Sound awareness is off" else "Sound awareness paused")
                suppressed() -> stop("Pausing for Pip's own sounds")
                busy -> stop("Explicit interaction")
                at<settlingUntil -> stop("Settling",0.0)
                at<resumeAt -> stop("Settling",0.0)
                at<retryAt -> stop("Microphone unavailable",0.0)
                !permission() -> stop("Microphone permission needed")
                manager.isMicrophoneMute || manager.mode!=AudioManager.MODE_NORMAL -> stop("Microphone paused by Android")
                else -> {
                    val old=record
                    if (old!=null && (!authorized(old)||leased.get()!=old)) { stop("Capture lease expired");return }
                    if (record==null) open(c,at)
                    val r=record
                    if (r!=null) {
                        if (Build.VERSION.SDK_INT>=29 && r.audio.activeRecordingConfiguration?.isClientSilenced==true) {
                            unavailable("Microphone silenced by Android",at);return
                        }
                        if (at-r.lastPoll>.4 || at-r.lastData>.4) { stop("Discarding delayed audio");return }
                        r.deadline.set(minOf(c.at+500,time+500));startGuard();read(r,c,at)
                    }
                }
            }
        } catch (_:Exception) { unavailable("Microphone capture unavailable",at) }
        finally { if (at-lastPublish>=.1||record==null) publish(at) }
    }
    private fun open(c:Context,at:Double,token:Long=0) {
        if (teardownBlocked) return
        check(record==null)
        if (token==0L) { if (native==0L) native=NativeAcoustic.create();check(native!=0L) }
        val minimum=AudioRecord.getMinBufferSize(16000,AudioFormat.CHANNEL_IN_MONO,AudioFormat.ENCODING_PCM_16BIT)
        require(minimum>0&&minimum<=12800)
        val builder=AudioRecord.Builder().setAudioSource(MediaRecorder.AudioSource.VOICE_RECOGNITION)
            .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(16000).setChannelMask(AudioFormat.CHANNEL_IN_MONO).build())
            .setBufferSizeInBytes(maxOf(minimum,6400))
        // Passive capture uses ordinary nonexclusive OS arbitration and yields
        // when Android silences it. Deliberate speech will join this same owner.
        if (Build.VERSION.SDK_INT>=30) builder.setPrivacySensitive(token>0)
        if (app.checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED) return
        val audio=builder.build();val r=Recorder(audio,c.owner,c.generation,++opened,at,token);record=r
        check(audio.state==AudioRecord.STATE_INITIALIZED&&audio.sampleRate==16000&&audio.channelCount==1)
        r.deadline.set(if (token>0) SystemClock.uptimeMillis()+500 else minOf(c.at+500,SystemClock.uptimeMillis()+500));leased.set(r);startGuard()
        synchronized(r.lock) {
            check(authorized(r)&&leased.get()==r)
            audio.startRecording();check(audio.recordingState==AudioRecord.RECORDSTATE_RECORDING)
        }
        fault=null;reason=if (token>0) "Listening" else "Local sound awareness";partialCount=0;if (native!=0L) NativeAcoustic.pause(native)
    }
    private fun readVoice(r:Recorder,at:Double) {
        r.lastPoll=at;var count=0
        while (count<drain.size) {
            val n=r.audio.read(drain,count,drain.size-count,AudioRecord.READ_NON_BLOCKING)
            check(n>=0);if (n==0) break;count+=n
        }
        check(count<drain.size)
        if (count==0) return
        r.lastData=at;r.frames+=count;speechFrames+=count
        val timestamp=AudioTimestamp()
        var capturedAt=at
        if (r.audio.getTimestamp(timestamp,AudioTimestamp.TIMEBASE_MONOTONIC)==AudioRecord.SUCCESS) {
            val age=(System.nanoTime()-timestamp.nanoTime)/1e9+(timestamp.framePosition-r.frames)/16000.0
            check(age in -.02.. .4)
            capturedAt=at-maxOf(0.0,age)
        }
        val skip=minOf(speechDiscard,count);speechDiscard-=skip
        val length=minOf(count-skip,(384000-speechBytes)/2)
        val stream=speechStream
        if (stream!=null) {
            check(at-capturedAt+length/16000.0<=.4)
            check(stream.append(drain,skip,length,capturedAt));speechBytes+=length*2
        } else for (i in skip until skip+length) {
            val sample=drain[i].toInt();speechPcm[speechBytes++]=sample.toByte();speechPcm[speechBytes++]=(sample shr 8).toByte()
        }
        drain.fill(0);reason="Listening"
    }
    private fun read(r:Recorder,c:Context,at:Double) {
        r.lastPoll=at;var total=0
        while (total<drain.size) {
            val count=r.audio.read(drain,total,drain.size-total,AudioRecord.READ_NON_BLOCKING)
            if (count<0) throw IllegalStateException("Audio read unavailable")
            if (count==0) break
            total+=count
        }
        if (total==drain.size||total+partialCount>drain.size) { stop("Discarding delayed audio");return }
        if (total==0) return
        r.lastData=at;val before=r.frames;r.frames+=total;var captured=at
        val timestamp=AudioTimestamp();timestampAvailable=r.audio.getTimestamp(timestamp,AudioTimestamp.TIMEBASE_MONOTONIC)==AudioRecord.SUCCESS
        if (timestampAvailable) {
            captured=at-(System.nanoTime()-timestamp.nanoTime)/1e9-(timestamp.framePosition-r.frames)/16000.0
            if (at-captured !in -.02.. .4) { stop("Discarding delayed audio");return }
            captured=minOf(captured,at)
        }
        if (at-captured+(total+partialCount)/16000.0>.4) { stop("Discarding delayed audio");return }
        lastCaptureAt=captured;samples+=total
        var consumed=0
        while (consumed<total) {
            val count=minOf(partial.size-partialCount,total-consumed)
            System.arraycopy(drain,consumed,partial,partialCount,count);partialCount+=count;consumed+=count
            if (partialCount==partial.size) {
                if (leased.get()!=r||!authorized(r)||context.get().revision!=c.revision) { partialCount=0;return }
                val result=NativeAcoustic.feed(native,partial,partial.size,at,false);blocks++;partialCount=0
                if (result!="null") {
                    val event=JSONObject(result);val captureEnd=captured-(r.frames-(before+consumed))/16000.0
                    if (captureEnd>=c.interaction&&leased.get()==r&&authorized(r)) {
                        event.put("captured_at",captureEnd).put("owner",c.owner).put("generation",c.generation).put("revision",c.revision)
                            .put("sequence",++sequence).put("simulated",false).put("capture_serial",r.serial)
                        pending.set(event.toString())
                    }
                }
            }
        }
        reason="Local sound awareness"
    }
    private fun publish(at:Double) {
        lastPublish=at
        val state=if (native!=0L) JSONObject(NativeAcoustic.inspect(native)) else JSONObject()
        val status=JSONObject().put("available",fault==null&&!teardownBlocked).put("reason",reason).put("sampled_at",at)
            .put("level",state.optDouble("level",0.0)).put("floor",state.optDouble("floor",.002)).put("events",state.optLong("events"))
            .put("blocks",blocks).put("samples",samples).put("recorders_opened",opened).put("last_capture_at",lastCaptureAt)
            .put("hardware_timestamp",timestampAvailable).put("audio_session",record?.audio?.audioSessionId ?: 0)
            .put("sample_rate",16000).put("channels",1).put("pcm_retained",speechId!=0L).put("speech_recognition",speechId!=0L)
            .put("utterance_frames",speechBytes/2).put("speech_samples",speechFrames)
        fault?.let { status.put("error",it) };report.set(status.toString())
    }
    fun inspect():JSONObject {
        val c=context.get();val r=leased.get();val time=SystemClock.uptimeMillis()
        return JSONObject(report.get()).put("active",r!=null&&r.speechToken==0L&&authorized(r)&&time<r.deadline.get())
            .put("voice_active",r!=null&&r.speechToken>0L&&authorized(r)&&time<r.deadline.get()).put("voice_token",r?.speechToken?:0)
            .put("owner",c.owner).put("generation",c.generation).put("revision",c.revision).put("requested",c.active&&c.enabled)
            .put("permission",permission()).put("suppressed",suppressed()).put("guard_stops",guardStops.get())
            .put("guard_error",guardFault.get() ?: JSONObject.NULL)
    }
    fun controls(foreground:Boolean,busy:Boolean):String {
        val c=context.get();val status=inspect()
        return JSONObject().put("owner",c.owner).put("generation",c.generation).put("revision",c.revision)
            .put("interaction_at",c.interaction).put("enabled",c.enabled).put("foreground",foreground).put("busy",busy)
            .put("source_active",status.getBoolean("active")).put("source_at",status.optDouble("sampled_at",-100.0))
            .put("own_sound",suppressed()).toString()
    }
    fun drain():String=pending.getAndSet(null) ?: "null"
    fun needsTicks():Boolean { val c=context.get();return speechId!=0L||record!=null||c.active&&c.enabled&&SystemClock.uptimeMillis()-c.at in 0..500 }
}
