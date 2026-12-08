package org.pipcompanion.android

import android.app.Application
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.graphics.BitmapFactory
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.Random

// Fixed synthetic pixels only. No camera, microphone, speaker or file image.
// This invokes the same Application model worker used by real conversations.
internal class ModelImageProof(private val app:Application,private val director:DirectorSession) {
    private val main=Handler(Looper.getMainLooper())
    private val cases=listOf("fresh","cached","large","slow","generation","session","frame","path","missing","no_visual","bad_jpeg","dimensions","oversized","cancel","lease")
    private val results=JSONArray();private var index=0;private var ended=false
    private var base="";private var small=ByteArray(0);private var large=ByteArray(0)
    private var largeWidth=0;private var largeHeight=0
    fun start() {
        check(BuildConfig.DEBUG);File(app.filesDir,"model-image-report.json").delete()
        main.postDelayed({ if (!ended) finish("Image fixture deadline") },45000)
        Thread {
            try {
                val file=File(app.cacheDir,"model-fixtures/connection.json");require(file.length() in 1..4096)
                base=JSONObject(file.readText()).getString("base");ModelSettings(base,"fixture-model",2.0).validate()
                val data=ByteArray(64*48*3/2) { 128.toByte() }
                for (y in 0 until 48) for (x in 0 until 64) data[y*64+x]=(if (y<24) 40 else 210).toByte()
                small=NativeVision.encodeCameraImage(data,64,48,0);data.fill(0)
                val noisy=ByteArray(1024*1024*3/2);Random(42).nextBytes(noisy)
                large=NativeVision.encodeCameraImage(noisy,1024,1024,0);noisy.fill(0)
                val b=BitmapFactory.Options().apply { inJustDecodeBounds=true };BitmapFactory.decodeByteArray(large,0,large.size,b)
                largeWidth=b.outWidth;largeHeight=b.outHeight;check(large.size>48000)
                main.post { next() }
            } catch (_:Exception) { main.post { finish("Public image preparation failed") } }
        }.start()
    }
    private fun next() {
        if (ended) return
        if (!director.ready||!director.inspect().optBoolean("foreground")) { main.postDelayed({ next() },50);return }
        if (director.settings.configured) { finish("Image proof requires the normal connection off");return }
        if (index==cases.size) { finish(null);return }
        val name=cases[index]
        val source=CameraImage("public-image-session",1,"public-frame","rear",123.0,45.0,
            if (name=="large") large else small,if (name=="large") largeWidth else 64,if (name=="large") largeHeight else 48)
        val visual=source.metadata(name!="cached")
        when (name) {
            "generation" -> visual.put("camera_generation",2)
            "session" -> visual.put("session_id","stale-session")
            "frame" -> visual.put("frame_id","other-frame")
            "path" -> visual.put("path","/never/read/a/file.jpg")
        }
        val req=JSONObject().put("request_id",index+1).put("revision",index+1).put("at",100.0).put("wake_reason","conversation")
            .put("activity",JSONObject.NULL).put("suspended",JSONObject.NULL).put("changes",JSONArray()).put("results",JSONArray())
            .put("wake_on",JSONArray()).put("review_after_remaining",JSONObject.NULL).put("environment",JSONObject.NULL).put("simulated",false)
            .put("character",JSONObject().put("name","Public image Pip"))
            .put("conversation",JSONObject().put("session_id",source.session).put("recent",JSONArray()).put("current",JSONObject()
                .put("turn_id","public-image-$name").put("text","What is in this public test image?").put("at",100.0)
                .put("visual",if (name=="no_visual") JSONObject.NULL else visual).put("camera_available",false).put("web_available",false).put("web",JSONObject.NULL)))
        val image=when (name) {
            "missing" -> null
            "bad_jpeg" -> source.copy(jpeg=byteArrayOf(-1,-40,-1,0))
            "dimensions" -> source.copy(width=65)
            "oversized" -> source.copy(jpeg=ByteArray(512*1024+1))
            else -> source
        }
        try {
            val accepted=director.testTransport(ModelSettings(base.trimEnd('/')+"/$name/v1","fixture-model",2.0),req,image) { result ->
                if (ended) return@testTransport
                try {
                    val cancelled=name in listOf("cancel","lease");val valid=name in listOf("fresh","cached","large","slow")
                    check(result.cancelled==cancelled)
                    if (cancelled) check(result.decision==null&&!result.fallback)
                    else {
                        check(result.fallback!=valid)
                        check(result.decision!!.getJSONObject("reply").getString("turn_id")=="public-image-$name")
                        if (valid) check(result.decision.getJSONObject("reply").getString("text")=="Public image accepted.")
                    }
                    check(small[0]==0xff.toByte()) // worker disposal cannot erase the cached source
                    results.put(JSONObject().put("name",name).put("passed",true).put("fallback",result.fallback).put("cancelled",result.cancelled))
                    index++;next()
                } catch (_:Exception) { finish("Image fixture failed: $name") }
            }
            if (!accepted) { main.postDelayed({ next() },50);return }
            if (name=="lease") director.testHoldTransportLease(900)
            if (name=="cancel") main.postDelayed({ if (!ended) director.testCancelTransport() },75)
        } catch (_:IllegalArgumentException) {
            if (name!="oversized") { finish("Unexpected image input rejection");return }
            image?.clear();results.put(JSONObject().put("name",name).put("passed",true).put("rejected_before_submit",true));index++;next()
        }
    }
    private fun finish(error:String?) {
        if (ended) return;ended=true;small.fill(0);large.fill(0)
        val value=JSONObject().put("passed",error==null).put("error",error?:JSONObject.NULL).put("tests",results)
            .put("physical_images",false).put("transport",director.inspect().getJSONObject("transport"))
        File(app.filesDir,"model-image-report.json").writeText(value.toString())
    }
}
