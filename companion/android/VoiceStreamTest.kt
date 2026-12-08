package org.pipcompanion.android

fun main() {
    var checks=0
    fun proof(name:String,body:()->Unit) { body();checks++;println("PASS $name") }
    fun samples(first:Int,n:Int)=ShortArray(n) { (first+it).toShort() }
    fun decoded(bytes:ByteArray)=ShortArray(bytes.size/2) { ((bytes[it*2].toInt() and 255) or (bytes[it*2+1].toInt() shl 8)).toShort() }
    proof("small microphone polls combine into a reference 125ms feed") {
        val s=VoiceStream();check(s.append(samples(0,800),0,800,1.05));check(s.take(1.05,false)==null)
        check(s.append(samples(800,1200),0,1200,1.125));check(decoded(requireNotNull(s.take(1.125,false))).contentEquals(samples(0,2000)))
    }
    proof("FIFO wraps without replay, reordering or loss across sustained streaming") {
        val s=VoiceStream()
        for (i in 0 until 96) {
            val t=1.0+(i+1)*.125;check(s.append(samples(i*2000,2000),0,2000,t))
            check(decoded(requireNotNull(s.take(t,false))).contentEquals(samples(i*2000,2000)));check(s.size()==0)
        }
    }
    proof("recognizer requests never exceed the 250ms native feed bound") {
        val s=VoiceStream();check(s.append(samples(0,6000),0,6000,1.375))
        val first=requireNotNull(s.take(1.375,true));val last=requireNotNull(s.take(1.375,true))
        check(first.size==8000&&last.size==4000);check(decoded(first).contentEquals(samples(0,4000)));check(decoded(last).contentEquals(samples(4000,2000)))
        check(requireNotNull(s.take(1.375,true)).isEmpty())
    }
    proof("slow decoding preserves a bounded fresh utterance backlog") {
        val s=VoiceStream()
        for (i in 0 until 8) check(s.append(samples(i*2000,2000),0,2000,1.0+(i+1)*.125))
        check(s.peak()==32000)
        for (i in 0 until 4) check(decoded(requireNotNull(s.take(2.0,false))).contentEquals(samples(i*4000,4000)))
        check(s.size()==0)
    }
    proof("whole utterance stays inside the reference twelve-second PCM bound") {
        val s=VoiceStream();check(s.append(samples(0,192000),0,192000,13.0));check(!s.append(samples(0,1),0,1,13.0));s.clear()
    }
    proof("capture plus recognition budget bounds a decoder that never progresses") {
        val s=VoiceStream();check(s.append(samples(0,2000),0,2000,1.125))
        check(runCatching { s.take(28.001,false) }.isFailure);check(!s.append(samples(0,1),0,1,28.001));s.clear()
    }
    proof("subthreshold final audio is drained exactly once") {
        val s=VoiceStream();check(s.append(samples(0,51),0,51,1.0));check(s.take(1.0,false)==null)
        check(decoded(requireNotNull(s.take(1.0,true))).contentEquals(samples(0,51)));check(s.size()==0)
    }
    proof("cancellation rejects late producers and consumers") {
        val s=VoiceStream();check(s.append(samples(0,2000),0,2000,1.0));s.clear();s.clear()
        check(s.size()==0&&!s.append(samples(0,2000),0,2000,1.125));check(runCatching { s.take(1.125,true) }.isFailure)
    }
    proof("renewal after a watchdog clock sample cannot expire a healthy camera") {
        var beat=1000L
        val snapshot=CameraLeaseSample.read(990,{ beat },{ beat=1001;1000L })
        check(!snapshot.expired&&snapshot.workerAge==0L&&beat==1001L)
    }
    proof("foreground and worker stalls still expire at the unchanged 500ms bound") {
        check(!CameraLeaseSample.read(0,{ 0 },{ 500 }).expired)
        check(CameraLeaseSample.read(0,{ 501 },{ 501 }).expired)
        check(CameraLeaseSample.read(501,{ 0 },{ 501 }).expired)
    }
    proof("a future timestamp already present in the snapshot is still invalid") {
        check(CameraLeaseSample.read(1000,{ 1001 },{ 1000 }).expired)
    }
    println("$checks streaming PCM and camera lease groups passed")
}
