package org.pipcompanion.android

import android.app.Application
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Typeface
import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.Locale

// Direct configured-server vision probe. The only image is a fixed public code
// drawn here; no camera, current character context, microphone or speech output.
internal class LiveModelImageProof(private val app:Application,private val director:DirectorSession) {
    private val main=Handler(Looper.getMainLooper());private var ended=false;private var submitted=false
    private var image:CameraImage?=null;private var settings=ModelSettings()
    fun start() {
        check(BuildConfig.DEBUG);File(app.filesDir,"live-model-image-report.json").delete()
        main.postDelayed({ if (!ended) finish(false,false,"Public model image deadline") },40000)
        Thread {
            try {
                val config=File(app.cacheDir,"model-live-image/connection.json");require(config.length() in 1..4096)
                val value=JSONObject(config.readText());settings=ModelSettings(value.getString("base_url"),value.getString("model"),value.getDouble("timeout")).validate()
                check(settings.configured)
                val bitmap=Bitmap.createBitmap(512,256,Bitmap.Config.ARGB_8888)
                val canvas=Canvas(bitmap);canvas.drawColor(Color.WHITE)
                val paint=Paint(Paint.ANTI_ALIAS_FLAG).apply { color=Color.BLACK;textSize=64f;typeface=Typeface.create(Typeface.MONOSPACE,Typeface.BOLD) }
                canvas.drawText("ORBIT 7429",64f,156f,paint)
                val output=ByteArrayOutputStream();check(bitmap.compress(Bitmap.CompressFormat.JPEG,75,output));bitmap.recycle()
                image=CameraImage("public-live-image-session",1,"public-code-frame","rear",123.0,45.0,output.toByteArray(),512,256)
                main.post { next() }
            } catch (_:Exception) { main.post { finish(false,false,"Public model image preparation unavailable") } }
        }.start()
    }
    private fun next() {
        if (ended) return
        if (!director.ready||!director.inspect().optBoolean("foreground")) { main.postDelayed({ next() },50);return }
        if (director.settings.configured) { finish(false,false,"Normal connection must be off for this public probe");return }
        val request=JSONObject().put("request_id",1).put("revision",1).put("at",100.0).put("wake_reason","conversation")
            .put("activity",JSONObject.NULL).put("suspended",JSONObject.NULL).put("changes",JSONArray()).put("results",JSONArray())
            .put("wake_on",JSONArray()).put("review_after_remaining",JSONObject.NULL).put("environment",JSONObject.NULL).put("simulated",false)
            .put("character",JSONObject().put("name","Public image Pip"))
            .put("conversation",JSONObject().put("session_id","public-live-image-session").put("recent",JSONArray()).put("current",JSONObject()
                .put("turn_id","public-live-code").put("text","Please read the code shown in this public test image. Reply in one short sentence.")
                .put("at",100.0).put("visual",image!!.metadata(true)).put("camera_available",false).put("web_available",false).put("web",JSONObject.NULL)))
        if (director.testTransport(settings,request,image) { result ->
            submitted=false
            val text=result.decision?.optJSONObject("reply")?.optString("text")?.lowercase(Locale.ROOT)?:""
            val valid=!result.fallback&&!result.cancelled&&result.decision?.optJSONObject("reply")?.optString("turn_id")=="public-live-code"
            val matched="orbit" in text&&"7429" in text
            finish(valid,matched,if (valid&&matched) null else "Configured model did not return the public image code")
        }) submitted=true else main.postDelayed({ next() },50)
    }
    private fun finish(valid:Boolean,matched:Boolean,error:String?) {
        if (ended) return;ended=true
        if (submitted) director.testCancelTransport()
        image?.clear();image=null
        File(app.filesDir,"live-model-image-report.json").writeText(JSONObject().put("passed",valid&&matched).put("valid_model_reply",valid)
            .put("public_code_read",matched).put("error",error?:JSONObject.NULL).put("physical_images",false)
            .put("transport",director.inspect().getJSONObject("transport")).toString())
    }
}
