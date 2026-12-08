package org.pipcompanion.android

import android.app.Application
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.os.SystemClock
import android.util.Base64
import android.graphics.BitmapFactory
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URI
import java.net.URL
import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import java.util.concurrent.atomic.AtomicLong

internal data class ModelSettings(val base:String="",val model:String="",val timeout:Double=15.0) {
    val configured get()=base.isNotEmpty()&&model.isNotEmpty()
    fun validate():ModelSettings {
        require(timeout.isFinite()&&timeout in .2..25.0) { "Timeout must be between 0.2 and 25 seconds" }
        require(base.length<=2048&&model.codePointCount(0,model.length)<=256) { "Model address or name is too long" }
        if (base.isEmpty()&&model.isEmpty()) return this
        val parsed=URI(base)
        require(parsed.scheme?.lowercase() in listOf("http","https")&&!parsed.host.isNullOrEmpty()&&parsed.rawUserInfo==null&&model.isNotEmpty()) { "Enter an HTTP(S) base URL without credentials and a model ID" }
        return this
    }
    fun json()=JSONObject().put("version",1).put("base_url",base).put("model",model).put("timeout",timeout)
    companion object {
        fun parse(value:JSONObject):ModelSettings {
            require(value.opt("version")==1&&value.opt("base_url") is String&&value.opt("model") is String&&value.opt("timeout") is Number) { "Invalid model connection settings" }
            return ModelSettings(value.getString("base_url"),value.getString("model"),value.getDouble("timeout")).validate()
        }
    }
}

// Python-compatible ASCII JSON strings keep request-size limits and compact
// factual JSON in message content consistent with JsonChat. No text is logged.
internal object ModelJson {
    fun encode(value:Any?,spaces:Boolean=true):String {
        val comma=if (spaces) ", " else ",";val colon=if (spaces) ": " else ":"
        return when (value) {
            null,JSONObject.NULL -> "null"
            is String -> buildString {
                append('"')
                for (c in value) when (c) {
                    '"' -> append("\\\"");'\\' -> append("\\\\");'\b' -> append("\\b");'\u000c' -> append("\\f")
                    '\n' -> append("\\n");'\r' -> append("\\r");'\t' -> append("\\t")
                    else -> if (c.code<32||c.code>=127) append("\\u"+c.code.toString(16).padStart(4,'0')) else append(c)
                };append('"')
            }
            is Boolean -> value.toString()
            is Number -> { require(value.toDouble().isFinite()) { "Non-finite model input" };value.toString() }
            is JSONObject -> value.keys().asSequence().joinToString(comma,"{","}") { encode(it,spaces)+colon+encode(value.get(it),spaces) }
            is JSONArray -> (0 until value.length()).joinToString(comma,"[","]") { encode(value.get(it),spaces) }
            else -> error("Unsupported model input")
        }
    }
}

internal data class ModelResult(val decision:JSONObject?,val fallback:Boolean,val cancelled:Boolean=false,val reason:String="",val latency:Long=0,val errorKind:String="")

// One network worker, no backlog or automatic retry. A separate lease guard can
// revoke/disconnect the current HTTP exchange; it never starts another request.
// Cancellation never turns into a fallback spoken reply. Actor access stays on
// main; worker-side native calls use copied JSON and pure contract functions.
internal class ModelTransport(private val app:Application) {
    private data class Authority(val owner:String="",val active:Boolean=false,val at:Long=0)
    private class Job(val owner:String,val request:JSONObject,val settings:ModelSettings,val image:CameraImage?,val callback:(ModelResult)->Unit) {
        val cancelled=AtomicBoolean(false);val connection=AtomicReference<HttpURLConnection?>(null)
        val started=SystemClock.elapsedRealtime();val deadline=started+27000
    }
    private val authority=AtomicReference(Authority())
    private val current=AtomicReference<Job?>(null)
    private val main=Handler(Looper.getMainLooper())
    private val worker=Handler(HandlerThread("Pip model HTTP").apply { start() }.looper)
    private val guard=Handler(HandlerThread("Pip model lease").apply { start() }.looper)
    private val guarded=AtomicBoolean(false)
    private var requests=0L;private var successes=0L;private var fallbacks=0L;private var cancelled=0L
    private var turnSuccesses=0L;private var turnFallbacks=0L
    private val httpRequests=AtomicLong(0)
    private val turnHistoryMessages=AtomicLong(0)
    private val httpStatus=AtomicLong(0)
    private val imageRequests=AtomicLong(0)
    private var heldLeaseUntil=0L
    private var lastReason="Model connection is not configured";private var latency=0L
    private var errorKind=""
    private fun thread()=check(Looper.myLooper()==Looper.getMainLooper())
    fun configure(owner:String,active:Boolean) {
        thread();val old=authority.get();val now=SystemClock.elapsedRealtime()
        if (BuildConfig.DEBUG&&active&&now<heldLeaseUntil) return
        authority.set(Authority(owner,active,now))
        if (old.owner!=owner||!active||old.active&&now-old.at !in 0..500) cancel()
    }
    fun cancel() { thread();current.get()?.cancelled?.set(true);watch() }
    fun busy()=current.get()!=null
    fun testHoldLease(milliseconds:Long) { thread();check(BuildConfig.DEBUG&&milliseconds in 1..2000);heldLeaseUntil=SystemClock.elapsedRealtime()+milliseconds }
    private fun allowed(job:Job):Boolean {
        val a=authority.get();val now=SystemClock.elapsedRealtime()
        return !job.cancelled.get()&&a.owner==job.owner&&a.active&&now-a.at in 0..500&&now<job.deadline
    }
    private fun requireCurrent(job:Job) { if (!allowed(job)) throw java.util.concurrent.CancellationException() }
    fun submit(owner:String,settings:ModelSettings,request:JSONObject,image:CameraImage?=null,callback:(ModelResult)->Unit):Boolean {
        thread();require(image==null||image.jpeg.size in 1..512*1024)
        val job=Job(owner,JSONObject(request.toString()),settings.validate().let { if (image==null) it else it.copy(timeout=25.0) },image?.copy(jpeg=image.jpeg.copyOf()),callback)
        if (!allowed(job)||!current.compareAndSet(null,job)) { job.image?.clear();return false }
        requests++;watch()
        worker.post {
            val result=try { requireCurrent(job);decide(job) }
                catch (_:java.util.concurrent.CancellationException) { ModelResult(null,false,true,"Model request cancelled") }
                catch (error:Exception) { if (allowed(job)) ModelResult(fallback(job.request),true,reason="Model connection is resting",errorKind=error.javaClass.simpleName) else ModelResult(null,false,true,"Model request cancelled") }
            finally { job.connection.getAndSet(null)?.disconnect();job.image?.clear() }
            val ended=result.copy(latency=SystemClock.elapsedRealtime()-job.started)
            main.post {
                if (!current.compareAndSet(job,null)) return@post
                latency=ended.latency;errorKind=ended.errorKind
                if (!allowed(job)||ended.cancelled) { cancelled++;lastReason="Model request cancelled";callback(ModelResult(null,false,true,lastReason,latency)) }
                else {
                    if (ended.fallback) fallbacks++ else successes++
                    if (job.request.optJSONObject("conversation")?.optJSONObject("current")!=null) {
                        if (ended.fallback) turnFallbacks++ else turnSuccesses++
                    }
                    lastReason=ended.reason.ifBlank { "Model decision received" };callback(ended)
                }
            }
        }
        return true
    }
    private fun watch() { if (current.get()!=null&&guarded.compareAndSet(false,true)) guard.post(object:Runnable {
        override fun run() {
            val job=current.get()
            if (job!=null) {
                if (!allowed(job)) { job.cancelled.set(true);runCatching { job.connection.get()?.disconnect() } }
                guard.postDelayed(this,25)
            } else { guarded.set(false);watch() }
        }
    }) }
    private fun contract(op:String,request:JSONObject,extra:(JSONObject)->Unit={}):JSONObject {
        val input=JSONObject().put("op",op).put("request",request);extra(input)
        return JSONObject(NativeAttention.contract(input.toString()))
    }
    private fun fallback(request:JSONObject)=contract("fallback",request)
    private fun decide(job:Job):ModelResult {
        val turn=job.request.optJSONObject("conversation")?.optJSONObject("current")
        val web=turn?.optJSONObject("web")
        if (web!=null&&web.optJSONArray("results")?.length()==0) return ModelResult(fallback(job.request),true,reason="Search evidence unavailable")
        if (!job.settings.configured) return ModelResult(fallback(job.request),true,reason="Model connection is not configured")
        val bundle=app.assets.open("director/contract.json").bufferedReader().use { JSONObject(it.readText()) }
        val schema=contract("schema",job.request) { it.put("base",bundle.getJSONObject("schema")) }
        val visual=turn?.optJSONObject("visual");val image=job.image
        check((visual==null)==(image==null)) { "Image context is unavailable" }
        var content:Any=ModelJson.encode(job.request,false)
        if (image!=null&&visual!=null) {
            check(image.matches(visual,job.request.getJSONObject("conversation").getString("session_id"))) { "Image authority changed" }
            check(image.jpeg.size in 3..512*1024&&image.jpeg[0]==0xff.toByte()&&image.jpeg[1]==0xd8.toByte()&&image.jpeg[2]==0xff.toByte()) { "Image bytes unavailable" }
            val bounds=BitmapFactory.Options().apply { inJustDecodeBounds=true };BitmapFactory.decodeByteArray(image.jpeg,0,image.jpeg.size,bounds)
            check(bounds.outWidth in 16..1024&&bounds.outHeight in 16..1024&&bounds.outWidth==image.width&&bounds.outHeight==image.height) { "Image dimensions unavailable" }
            content=JSONArray().put(JSONObject().put("type","text").put("text",content))
                .put(JSONObject().put("type","image_url").put("image_url",JSONObject().put("url","data:image/jpeg;base64,"+Base64.encodeToString(image.jpeg,Base64.NO_WRAP))))
        }
        val messages=JSONArray().put(JSONObject().put("role","system").put("content",bundle.getString("prompt")))
            .put(JSONObject().put("role","user").put("content",content))
        val payload=JSONObject().put("model",job.settings.model).put("messages",messages).put("temperature",.45).put("max_tokens",768)
            .put("response_format",JSONObject().put("type","json_schema").put("json_schema",JSONObject().put("name","pip_decision").put("strict",true).put("schema",schema)))
            .put("chat_template_kwargs",JSONObject().put("enable_thinking",false))
        val bytes=ModelJson.encode(payload).toByteArray(Charsets.UTF_8)
        require(bytes.size<=(if (image==null) 48000 else 1024*1024)) { "Model request exceeds bound" }
        try {
            if (turn!=null) turnHistoryMessages.set(job.request.optJSONObject("conversation")?.optJSONArray("recent")?.length()?.toLong()?:0)
            httpRequests.incrementAndGet();if (image!=null) imageRequests.incrementAndGet();val raw=exchange(job,bytes)
            try {
                val decoded=Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(raw)).toString().removePrefix("\ufeff")
                requireCurrent(job)
                return ModelResult(contract("response",job.request) { it.put("raw",decoded) },false)
            } finally { raw.fill(0) }
        } finally { bytes.fill(0) }
    }
    private fun exchange(job:Job,bytes:ByteArray):ByteArray {
        var url=URL(job.settings.base.trimEnd('/')+"/chat/completions");var method="POST";val visited=mutableMapOf<String,Int>()
        while (true) {
            requireCurrent(job);check(url.protocol in listOf("http","https")&&url.userInfo==null)
            val connection=url.openConnection(Proxy.NO_PROXY) as HttpURLConnection;job.connection.set(connection)
            try {
                connection.instanceFollowRedirects=false;connection.useCaches=false;connection.connectTimeout=(job.settings.timeout*1000).toInt()
                connection.readTimeout=connection.connectTimeout;connection.requestMethod=method
                connection.setRequestProperty("Accept-Encoding","identity")
                if (method=="POST") {
                    connection.doOutput=true;connection.setRequestProperty("Content-Type","application/json");connection.setFixedLengthStreamingMode(bytes.size)
                    requireCurrent(job);connection.outputStream.use { output -> var at=0;while (at<bytes.size) { requireCurrent(job);val n=minOf(4096,bytes.size-at);output.write(bytes,at,n);at+=n } }
                }
                requireCurrent(job);val status=connection.responseCode;httpStatus.set(status.toLong());requireCurrent(job)
                if (status in listOf(301,302,303,307,308)) {
                    check(method=="GET"||status in listOf(301,302,303)) { "Model redirect unavailable" }
                    val location=connection.getHeaderField("Location")?:connection.getHeaderField("URI")?:error("Missing model redirect")
                    val next=URL(url,location.replace(" ","%20"));val count=visited[next.toString()]?:0
                    check(count<4&&visited.size<10) { "Model redirect loop" };visited[next.toString()]=count+1
                    url=next;method="GET";continue
                }
                check(status in 200..299) { "Model HTTP error" }
                val output=ByteArrayOutputStream();val buffer=ByteArray(4096)
                connection.inputStream.use { input ->
                    while (output.size()<=65536) {
                        requireCurrent(job);val n=input.read(buffer,0,minOf(buffer.size,65537-output.size()))
                        if (n<0) break;output.write(buffer,0,n)
                    }
                };buffer.fill(0);check(output.size()<=65536) { "Model response exceeds bound" };requireCurrent(job)
                return output.toByteArray()
            } finally { job.connection.compareAndSet(connection,null);connection.disconnect() }
        }
    }
    fun inspect():JSONObject {
        thread();return JSONObject().put("active",busy()).put("jobs",requests).put("requests",httpRequests.get()).put("successes",successes).put("fallbacks",fallbacks)
            .put("turn_active",current.get()?.request?.optJSONObject("conversation")?.optJSONObject("current")!=null)
            .put("turn_successes",turnSuccesses).put("turn_fallbacks",turnFallbacks)
            .put("cancelled",cancelled).put("reason",lastReason).put("latency_ms",latency)
            .put("turn_history_messages",turnHistoryMessages.get())
            .put("image_requests",imageRequests.get())
            .put("http_status",httpStatus.get()).put("error_kind",errorKind)
    }
}
