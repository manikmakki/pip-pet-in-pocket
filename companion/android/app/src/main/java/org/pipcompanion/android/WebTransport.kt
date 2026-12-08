package org.pipcompanion.android

import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.os.SystemClock
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import java.util.concurrent.ConcurrentHashMap

internal fun WebEvidence.json():JSONObject {
    val safe=JSONObject().put("query",WebPolicy.query(query));require(results.size<=4&&pages.size<=2)
    val hits=JSONArray();val reads=JSONArray()
    for (hit in results) hits.put(JSONObject().put("url",WebPolicy.url(hit.url).toString()).put("title",WebPolicy.cut(hit.title,160))
        .put("snippet",WebPolicy.cut(hit.snippet,400)).put("kind","search_snippet"))
    for (page in pages) {
        require(page.content.isNotEmpty()&&page.content.codePointCount(0,page.content.length)<=5000)
        require(page.retrievedAt.isFinite()&&page.retrievedAt>0&&page.retrievedAt<1e12)
        val requested=WebPolicy.url(page.requestedUrl).toString();require(results.any { WebPolicy.url(it.url).toString()==requested })
        reads.put(JSONObject().put("url",WebPolicy.url(page.url).toString()).put("requested_url",requested).put("content",page.content)
            .put("retrieved_at",page.retrievedAt).put("kind","page"))
    }
    safe.put("results",hits).put("pages",reads).put("error",error?.let { WebPolicy.cut(it,160) }?:JSONObject.NULL)
    require(safe.toString().toByteArray(Charsets.UTF_8).size<=30000);return safe
}

// One explicit tool at a time. The separate guard revokes sockets on missed
// foreground renewal even if the UI or search worker is stalled. Diagnostics
// contain counts only; query, sources and page text never enter checkpoints.
internal class WebTransport {
    private data class Authority(val owner:String="",val active:Boolean=false,val renewed:Long=0)
    private class Job(val owner:String,val query:String,val call:WebCall) {
        val cancelled=AtomicBoolean(false)
        val providers=ConcurrentHashMap<String,String>()
    }
    private val authority=AtomicReference(Authority())
    private val current=AtomicReference<Job?>(null)
    private val main=Handler(Looper.getMainLooper())
    private val worker=ThreadPoolExecutor(1,1,0,TimeUnit.SECONDS,ArrayBlockingQueue<Runnable>(1),ThreadPoolExecutor.AbortPolicy())
    private val guard=Handler(HandlerThread("Pip web lease").apply { start() }.looper)
    private val watching=AtomicBoolean(false)
    private var requests=0L;private var completed=0L;private var cancelled=0L;private var failures=0L
    private var lastResults=0;private var lastPages=0
    private var providerStatus=emptyMap<String,String>()
    private var fixture:WebFixtureRoute?=null
    fun testRoute(value:WebFixtureRoute) { thread();check(BuildConfig.DEBUG&&!busy());fixture=value }
    private fun thread()=check(Looper.myLooper()==Looper.getMainLooper())
    private fun authorized(owner:String):Boolean {
        val value=authority.get();val now=SystemClock.elapsedRealtime()
        return value.owner==owner&&value.active&&now-value.renewed in 0..500
    }
    fun configure(owner:String,active:Boolean) {
        thread();val old=authority.get();val now=SystemClock.elapsedRealtime()
        authority.set(Authority(owner,active,now))
        if (old.owner!=owner||!active||old.active&&now-old.renewed !in 0..500) cancel()
    }
    fun busy()=current.get()!=null
    fun cancel() { thread();current.get()?.let { if (it.cancelled.compareAndSet(false,true)) cancelled++;it.call.cancel() } }
    fun submit(owner:String,raw:String,progress:(String)->Unit,callback:(JSONObject)->Unit):Boolean {
        thread();if (!authorized(owner)||busy()) return false
        val query=WebPolicy.query(raw)
        val job=Job(owner,query,WebCall({authorized(owner)},clock={SystemClock.elapsedRealtime()}))
        val route=fixture
        if (!current.compareAndSet(null,job)) return false
        requests++;watch()
        try {
            worker.execute {
                val failure={ WebEvidence(query,emptyList(),emptyList(),"Search unavailable; no verified web evidence").json() }
                val result=try {
                    job.call.remaining()
                    WebSearch.search(query,job.call,{ phase -> main.post {
                        if (current.get()===job&&!job.cancelled.get()&&!job.call.expired()&&authorized(owner)) progress(phase)
                    } },http={call -> route?.http(call)?:WebHttp(call)},diagnostic={name,status -> job.providers[name]=status }).json()
                } catch (_:Exception) { failure() }
                finally { job.call.cancel() }
                main.post {
                    if (!current.compareAndSet(job,null)||job.cancelled.get()||!authorized(owner)) return@post
                    providerStatus=job.providers.toMap()
                    val delivered=if (job.call.expired()) failure() else result
                    completed++;lastResults=delivered.getJSONArray("results").length();lastPages=delivered.getJSONArray("pages").length()
                    if (lastResults==0) failures++
                    callback(delivered)
                }
            }
        } catch (_:Exception) { current.compareAndSet(job,null);job.call.cancel();return false }
        return true
    }
    private fun watch() {
        if (watching.compareAndSet(false,true)) guard.post(object:Runnable {
            override fun run() {
                val job=current.get()
                if (job==null) { watching.set(false);if (current.get()!=null) watch();return }
                try { job.call.remaining() } catch (_:Exception) { job.call.cancel() }
                guard.postDelayed(this,25)
            }
        })
    }
    fun inspect():JSONObject {
        thread();return JSONObject().put("busy",busy()).put("requests",requests).put("completed",completed).put("cancelled",cancelled)
            .put("failures",failures).put("last_results",lastResults).put("last_pages",lastPages).put("sockets",current.get()?.call?.socketCount()?:0)
            .put("providers",JSONObject(current.get()?.providers?.toMap()?:providerStatus))
            .put("fixture_route",BuildConfig.DEBUG&&fixture!=null)
    }
}
