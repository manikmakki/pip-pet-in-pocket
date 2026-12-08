package org.pipcompanion.android

import android.app.Application
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

// Fixed public requests exercise the actual Application network owner, never a
// second HTTP worker or the live character context. Debug cache selects only a
// fixture-server address. The model connection settings are not changed.
internal class ModelHttpProof(private val app:Application,private val director:DirectorSession) {
    private val main=Handler(Looper.getMainLooper())
    private val results=JSONArray()
    private var ended=false
    private var base=""
    private var index=0
    private var started=0L
    private val cases=listOf("valid","unicode","incomplete","wrong_turn","ambient","camera","web","oversize","bad_utf8","malformed","long_content","timeout","redirect","post307","redirect_loop","cancel","lease")
    fun start() {
        check(BuildConfig.DEBUG);File(app.filesDir,"model-http-report.json").delete();started=SystemClock.elapsedRealtime()
        main.postDelayed({ if (!ended) finish("Model fixture deadline") },45000)
        try {
            val file=File(app.cacheDir,"model-fixtures/connection.json");require(file.length() in 1..4096)
            base=JSONObject(file.readText()).getString("base");ModelSettings(base,"fixture-model",1.0).validate()
            next()
        } catch (_:Exception) { finish("Model fixture server unavailable") }
    }
    private fun request(name:String):JSONObject {
        return JSONObject().put("request_id",index+1).put("revision",index+1).put("at",100.0).put("wake_reason","conversation")
            .put("activity",JSONObject.NULL).put("suspended",JSONObject.NULL).put("changes",JSONArray()).put("results",JSONArray())
            .put("wake_on",JSONArray()).put("review_after_remaining",JSONObject.NULL).put("environment",JSONObject.NULL).put("simulated",false)
            .put("character",JSONObject().put("name","Public fixture Pip"))
            .put("conversation",JSONObject().put("session_id",JSONObject.NULL).put("recent",JSONArray())
                .put("current",JSONObject().put("turn_id","public-wire-$name").put("text","Hello Pip 🌙").put("at",100.0)
                    .put("visual",JSONObject.NULL).put("camera_available",false).put("web_available",false).put("web",JSONObject.NULL)))
    }
    private fun next() {
        if (ended) return
        if (!director.inspect().optBoolean("foreground")||!director.ready) { main.postDelayed({ next() },50);return }
        if (director.settings.configured) { finish("Fixture proof requires the normal model connection off");return }
        if (index==cases.size) { finish(null);return }
        val name=cases[index];val req=request(name)
        val timeout=if (name=="timeout") .2 else 2.0
        val settings=ModelSettings(base.trimEnd('/')+"/$name/v1","fixture-model",timeout)
        val accepted=director.testTransport(settings,req) { result ->
            if (ended) return@testTransport
            try {
                val cancel=name=="cancel"||name=="lease"
                val valid=name in listOf("valid","unicode","redirect")
                check(result.cancelled==cancel)
                if (cancel) check(result.decision==null&&!result.fallback)
                else {
                    check(result.fallback!=valid)
                    val reply=result.decision!!.getJSONObject("reply")
                    check(reply.getString("turn_id")=="public-wire-$name")
                    check(reply.getString("text")==if (valid) (if (name=="unicode") "Hello 🌙" else "Hello from the public fixture.") else "My connection is taking a little nap. I'm still here with you.")
                }
                results.put(JSONObject().put("name",name).put("passed",true).put("cancelled",result.cancelled).put("fallback",result.fallback).put("latency_ms",result.latency))
                index++;next()
            } catch (_:Exception) { finish("Model fixture case failed: $name") }
        }
        if (!accepted) { main.postDelayed({ next() },50);return }
        if (name=="lease") director.testHoldTransportLease(900)
        if (name=="cancel") main.postDelayed({ if (!ended) director.testCancelTransport() },75)
    }
    private fun finish(error:String?) {
        if (ended) return;ended=true
        val report=JSONObject().put("passed",error==null).put("tests",results).put("error",error?:JSONObject.NULL)
            .put("elapsed_ms",SystemClock.elapsedRealtime()-started).put("transport",director.inspect().getJSONObject("transport"))
        val file=File(app.filesDir,"model-http-report.json.new");file.writeText(report.toString());check(file.renameTo(File(app.filesDir,"model-http-report.json")))
    }
}
