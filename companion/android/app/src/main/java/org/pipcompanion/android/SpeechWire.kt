package org.pipcompanion.android

import android.os.Bundle
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.system.Os
import android.system.OsConstants
import android.system.StructPollfd
import java.io.ByteArrayOutputStream
import java.io.IOException

internal object SpeechWire {
    const val HELLO=1;const val WELCOME=2;const val REQUEST=3;const val RESULT=4
    const val CANCEL=5;const val LEASE=6;const val STARTED=7
    const val MAX_AUDIO=22050*300*2
    fun time()=SystemClock.elapsedRealtime() // Includes suspend; a sleeping body cannot renew an old request.
    @Suppress("DEPRECATION")
    fun pipe(bundle:Bundle)=bundle.getParcelable<ParcelFileDescriptor>("output")
    private fun ready(pipe:ParcelFileDescriptor,events:Int,current:()->Boolean) {
        while (current()) {
            val poll=StructPollfd().apply { fd=pipe.fileDescriptor;this.events=events.toShort() }
            if (Os.poll(arrayOf(poll),100)>0) {
                if (poll.revents.toInt() and OsConstants.POLLNVAL!=0) throw IOException("Speech pipe closed")
                return
            }
        };throw IOException("Speech request expired")
    }
    fun read(pipe:ParcelFileDescriptor,current:()->Boolean,progress:(Int)->Unit={}):ByteArray {
        val output=ByteArrayOutputStream();val chunk=ByteArray(8192)
        pipe.use {
            while (current()) {
                ready(pipe,OsConstants.POLLIN,current)
                val count=Os.read(pipe.fileDescriptor,chunk,0,chunk.size)
                if (count==0) { pipe.checkError();chunk.fill(0);return output.toByteArray() }
                require(count>0 && output.size()+count<=MAX_AUDIO) { "Speech output exceeds bound" }
                output.write(chunk,0,count)
                progress(output.size())
            }
        };chunk.fill(0);throw IOException("Speech request expired")
    }
    fun write(pipe:ParcelFileDescriptor,samples:ShortArray,current:()->Boolean) {
        // One writer, at most Linux PIPE_BUF (4096) bytes per write after
        // POLLOUT: atomic writes cannot block waiting for more pipe capacity.
        // This keeps API 26 support without API-30 fcntlInt or hidden APIs.
        val bytes=ByteArray(4096);var at=0
        pipe.use {
            while (at<samples.size) {
                if (!current()) throw IOException("Speech request expired")
                val count=minOf(bytes.size/2,samples.size-at)
                for (i in 0 until count) { val value=samples[at+i].toInt();bytes[2*i]=value.toByte();bytes[2*i+1]=(value shr 8).toByte() }
                var sent=0
                while (sent<count*2) {
                    ready(pipe,OsConstants.POLLOUT,current)
                    try { sent+=Os.write(pipe.fileDescriptor,bytes,sent,count*2-sent) }
                    catch (e:android.system.ErrnoException) { if (e.errno!=OsConstants.EAGAIN) throw e }
                };at+=count
            }
        };bytes.fill(0)
    }
}
