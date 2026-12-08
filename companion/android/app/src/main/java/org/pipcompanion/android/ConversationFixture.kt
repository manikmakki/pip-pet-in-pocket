package org.pipcompanion.android

import android.content.Context
import android.os.Handler
import android.os.Looper
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.security.MessageDigest

// Debug-only, hash-pinned public recording. No intent can select a path, text or
// audio payload. Lifecycle changes invalidate even this fixed test submission.
internal object ConversationFixture {
    fun start(context:Context,conversation:ConversationSession,streaming:Boolean=false) {
        check(BuildConfig.DEBUG)
        val generation=conversation.inspect().getLong("generation")
        Thread {
            var pcm:ByteArray?=null
            try {
                val file=File(context.cacheDir,"speech-fixtures/test.wav");check(file.length()==265914L)
                val bytes=file.readBytes()
                check(MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it.toInt() and 255) }==
                    "dcfea5712c43a43ba7ae8083afb39d36993e5a69c46e88b68aaa72b65cb615bb")
                val b=ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN);var at=12
                while (at+8<=bytes.size) {
                    val size=b.getInt(at+4);require(size>=0&&size<=bytes.size-at-8)
                    if (String(bytes,at,4,Charsets.US_ASCII)=="data") { pcm=bytes.copyOfRange(at+8,at+8+size);break }
                    at+=8+size+(size and 1)
                };bytes.fill(0)
                val captured=requireNotNull(pcm);check(captured.size in 3200..384000&&captured.size%2==0)
                Handler(Looper.getMainLooper()).post {
                    val state=conversation.inspect()
                    if (state.optBoolean("foreground")&&state.optLong("generation")==generation&&(!streaming||state.optBoolean("camera_ready")&&state.optBoolean("camera_muted"))) {
                        if (streaming) conversation.testPublicStream(captured) else conversation.testPublicTurn(captured)
                    }
                    else captured.fill(0)
                }
            } catch (_:Exception) { pcm?.fill(0) }
        }.start()
    }
}
