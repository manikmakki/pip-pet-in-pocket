package org.pipcompanion.android

// Shared only by the audio owner and the main-thread streaming coordinator.
// One reference-sized utterance ring; no Handler queue of microphone blocks.
// Fresh capture may wait for a slow decoder while the same foreground authority
// remains valid. Revocation clears the ring; a capture+recognition deadline also
// bounds the lifetime of a segment that never makes progress.
internal class VoiceStream {
    private val bytes=ByteArray(384000) // at most 12 s of 16 kHz mono PCM
    private var start=0
    private var count=0
    private var total=0
    private var peak=0
    private var deadline=Double.POSITIVE_INFINITY
    private var closed=false
    @Synchronized fun append(samples:ShortArray,offset:Int,length:Int,at:Double):Boolean {
        if (closed||!at.isFinite()||length<0||total+length*2>bytes.size||at>deadline) return false
        if (total==0) deadline=at-length/16000.0+27 // existing 12 s capture + 15 s recognition budget
        for (i in offset until offset+length) {
            val n=samples[i].toInt();bytes[(start+count++)%bytes.size]=n.toByte();bytes[(start+count++)%bytes.size]=(n shr 8).toByte()
        }
        total+=length*2;peak=maxOf(peak,count)
        return true
    }
    @Synchronized fun size()=count
    @Synchronized fun peak()=peak
    @Synchronized fun expired(at:Double)=at>deadline
    @Synchronized fun take(at:Double,final:Boolean):ByteArray? {
        check(!closed&&at<=deadline) { "Speech segment took too long" }
        if (!final&&count<4000) return null
        val n=minOf(8000,count);val result=ByteArray(n)
        for (i in 0 until n) { result[i]=bytes[start];bytes[start]=0;start=(start+1)%bytes.size }
        count-=n
        return result
    }
    @Synchronized fun clear() { closed=true;bytes.fill(0);count=0;start=0 }
}
