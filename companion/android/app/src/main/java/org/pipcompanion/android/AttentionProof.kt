package org.pipcompanion.android

import android.app.Application
import org.json.JSONArray
import org.json.JSONObject
import org.json.JSONTokener
import java.io.File
import java.security.MessageDigest

// Debug-only standalone actors over fixed public contract fixtures. No live
// character, face, hardware or model/network request enters these actors.
internal class AttentionProof(private val app:Application) {
    fun start() {
        check(BuildConfig.DEBUG);File(app.filesDir,"attention-fixture-report.json").delete()
        Thread {
            var handle=0L
            val report=JSONObject().put("passed",false)
            try {
                val source=File(app.cacheDir,"attention-fixtures/fixtures.json")
                check(source.length() in 1..524288)
                val bytes=source.readBytes();val hash=MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it.toInt() and 255) }
                val specs=JSONObject(bytes.toString(Charsets.UTF_8)).getJSONArray("cases");check(specs.length() in 1..32)
                val outputs=JSONArray();var samples=0
                fun command(input:JSONObject):Any=JSONTokener(NativeAttention.command(handle,input.toString())).nextValue()
                fun operation(op:String,now:Double)=JSONObject().put("op",op).put("now",now)
                for (i in 0 until specs.length()) {
                    val spec=specs.getJSONObject(i);val options=JSONObject().put("simulated",spec.optBoolean("simulated"))
                        .put("conversation_enabled",spec.optBoolean("conversation")).put("restored",spec.opt("restored")?:JSONObject.NULL)
                        .put("perception_config",spec.opt("perception_config")?:JSONObject.NULL)
                    handle=NativeAttention.create(spec.optDouble("start",0.0),options.toString());check(handle!=0L)
                    val requests=mutableListOf<JSONObject>();val timeline=JSONArray();val steps=spec.getJSONArray("steps");check(steps.length() in 1..1024)
                    for (j in 0 until steps.length()) {
                        val input=JSONObject(steps.getJSONObject(j).toString());val op=input.getString("op");val now=input.getDouble("now")
                        val value:Any
                        if (op=="complete") {
                            val request=requests[input.optInt("request",requests.size-1)]
                            val chosen=input.opt("value")?:JSONTokener(NativeAttention.contract(JSONObject().put("op","scripted").put("request",request).toString())).nextValue()
                            input.put("value",chosen).put("id",input.opt("id")?:request.getLong("request_id"))
                                .put("revision",input.opt("revision")?:request.getLong("revision"))
                            value=command(input)
                        } else if (op=="restart") {
                            val restored=command(operation("persistent",input.optDouble("saved_at",now)))
                            NativeAttention.destroy(handle);handle=0
                            options.put("restored",restored);handle=NativeAttention.create(now,options.toString());value=JSONObject.NULL
                        } else {
                            value=command(input)
                            if (op=="take"&&value is JSONObject) requests.add(value)
                        }
                        timeline.put(JSONObject().put("result",value).put("context",command(operation("status",now)))
                            .put("persistent",command(operation("persistent",now))))
                        samples++
                    }
                    NativeAttention.destroy(handle);handle=0
                    outputs.put(JSONObject().put("name",spec.getString("name")).put("value",timeline))
                }
                report.put("passed",true).put("fixture_sha256",hash).put("cases",outputs).put("snapshots",samples)
            } catch (_:Exception) { report.put("error","Attention fixture proof unavailable") }
            finally {
                if (handle!=0L) NativeAttention.destroy(handle)
                val bytes=report.toString().toByteArray(Charsets.UTF_8)
                val bounded=if (bytes.size<=8*1024*1024) bytes else JSONObject().put("passed",false).put("error","Attention fixture report exceeded bound").toString().toByteArray()
                val temporary=File(app.filesDir,"attention-fixture-report.json.new");temporary.writeBytes(bounded)
                check(temporary.renameTo(File(app.filesDir,"attention-fixture-report.json")))
            }
        }.start()
    }
}
