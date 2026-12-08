package org.pipcompanion.android

import org.jsoup.Jsoup
import org.jsoup.parser.Parser
import java.net.URLDecoder
import java.net.URLEncoder
import java.io.StringReader
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.ExecutorCompletionService
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit

internal data class WebHit(val url:String,val title:String,val snippet:String)
internal data class WebPage(val url:String,val requestedUrl:String,val content:String,val retrievedAt:Double)
internal data class WebEvidence(val query:String,val results:List<WebHit>,val pages:List<WebPage>,val error:String?)

// Provider templates ported from the reference's pinned DDGS 9.16.1 (MIT,
// packaged license), including its canonical Yahoo URL/first-field adapter.
// jsoup parses already bounded text; it never fetches URLs or subresources.
internal object WebSearch {
    private val providers=ThreadPoolExecutor(2,2,0,TimeUnit.SECONDS,ArrayBlockingQueue<Runnable>(2),ThreadPoolExecutor.AbortPolicy())
    private fun form(vararg values:Pair<String,String>)=values.joinToString("&") { encode(it.first)+"="+encode(it.second) }
    private fun encode(value:String)=URLEncoder.encode(value,"UTF-8")
    private fun dom(text:String,base:String="",guard:()->Unit={}):org.jsoup.nodes.Document {
        val reader=object:StringReader(text) {
            override fun read(buffer:CharArray,offset:Int,length:Int):Int { guard();return super.read(buffer,offset,minOf(length,4096)) }
            override fun read():Int { guard();return super.read() }
        }
        return reader.use { Parser.htmlParser().setMaxDepth(256).parseInput(it,base) }.also { guard() }
    }
    fun page(document:WebDocument,requested:String,wall:()->Double={System.currentTimeMillis()/1000.0},guard:()->Unit={}):WebPage {
        val text=if (document.mime.contains("html")) {
            val dom=dom(document.text,document.url,guard)
            dom.select("script,style,noscript,svg,template,nav,footer,form").remove()
            val main=dom.selectFirst("main,article")
            main?.text()?.takeIf { it.isNotBlank() }?:dom.text()
        } else document.text
        guard();val content=WebPolicy.cut(WebPolicy.compact(text),5000);check(content.isNotEmpty()) { "Page contains no readable text" }
        return WebPage(WebPolicy.url(document.url).toString(),WebPolicy.url(requested).toString(),content,wall())
    }
    fun parse(provider:String,html:String,base:String,guard:()->Unit={}):List<WebHit> {
        val dom=dom(html,base,guard)
        val selector=when(provider) {
            "duckduckgo" -> ".result"
            "yahoo" -> "div[class*=relsrch]"
            "mojeek" -> "ul.results > li"
            "startpage" -> "div.result"
            else -> error("Unknown search provider")
        }
        val found=LinkedHashMap<String,WebHit>()
        for (item in dom.select(selector)) {
            guard()
            val heading=item.selectFirst("h2,h3")?:continue
            val anchor=when(provider) {
                "duckduckgo" -> item.selectFirst("a.result__a")?:heading.selectFirst("a")
                "yahoo" -> item.selectFirst("div[class*=Title] a")
                else -> heading.selectFirst("a")?:item.children().firstOrNull { it.tagName()=="a" }
            }?:continue
            var href=anchor.absUrl("href")
            if (provider=="yahoo"&&"/RU=" in href) href=URLDecoder.decode(href.substringAfter("/RU=").substringBefore("/RK=").substringBefore("/RS="),"UTF-8")
            if (provider=="duckduckgo"&&"duckduckgo.com/l/" in href) {
                href=java.net.URI(href).rawQuery?.split('&')?.firstOrNull { it.startsWith("uddg=") }?.substringAfter('=')?.let { URLDecoder.decode(it,"UTF-8") }?:continue
            }
            if (href.startsWith("https://www.bing.com/aclick?")||href.startsWith("https://duckduckgo.com/y.js?")||provider=="startpage"&&href.startsWith("https://www.google.com")) continue
            val url=try { WebPolicy.url(href).toString() } catch (_:Exception) { continue }
            val snippet=when(provider) {
                "duckduckgo" -> item.selectFirst(".result__snippet")
                "yahoo" -> item.selectFirst("div[class*=Text]")
                "mojeek" -> item.selectFirst("p.s")
                else -> item.selectFirst("p")
            }?.text()?:""
            found.putIfAbsent(url,WebHit(url,WebPolicy.cut(WebPolicy.compact(heading.text()),160),WebPolicy.cut(WebPolicy.compact(snippet),400)))
            if (found.size==4) break
        }
        return found.values.toList()
    }
    private fun provider(name:String,query:String,http:WebHttp,guard:()->Unit):List<WebHit> {
        val session=WebCookies(when(name) { "duckduckgo"->"duckduckgo.com";"yahoo"->"yahoo.com";"mojeek"->"mojeek.com";"startpage"->"startpage.com";else->error("Unknown provider") })
        fun fetch(url:String,form:String?=null,referer:String?=null)=http.fetch(url,form,referer,maxBytes=2*1024*1024,session=session)
        val document=when(name) {
            "duckduckgo" -> fetch("https://html.duckduckgo.com/html/",form("q" to query,"b" to "","l" to "us-en","kp" to "-1"))
            "yahoo" -> fetch("https://search.yahoo.com/search?"+form("p" to query,"vm" to "r"))
            "mojeek" -> fetch("https://www.mojeek.com/search?"+form("q" to query))
            "startpage" -> {
                val landing=fetch("https://www.startpage.com/")
                val token=dom(landing.text,guard=guard).selectFirst("form#search input[name=sc]")?.attr("value")?:""
                fetch("https://www.startpage.com/sp/search",form("query" to query,"cat" to "web","t" to "device","sc" to token,
                    "lui" to "english","language" to "english","abp" to "1","abd" to "0","abe" to "0","qsr" to "en_US","qadf" to "moderate","segment" to "organic"),"https://www.startpage.com/")
            }
            else -> error("Unknown provider")
        }
        return parse(name,document.text,document.url,guard)
    }
    fun search(raw:String,call:WebCall,progress:(String)->Unit={},http:(WebCall)->WebHttp={WebHttp(it)},diagnostic:(String,String)->Unit={_,_->}):WebEvidence {
        val query=WebPolicy.query(raw);val hits=mutableListOf<WebHit>();val pages=mutableListOf<WebPage>()
        try {
            for (names in listOf(listOf("duckduckgo","yahoo"),listOf("mojeek","startpage"),listOf("yahoo"))) {
                val completion=ExecutorCompletionService<List<WebHit>>(providers)
                val children=mutableListOf<WebCall>();val futures=mutableListOf<java.util.concurrent.Future<List<WebHit>>>()
                try {
                    for (name in names) {
                        val child=call.child();children.add(child)
                        futures.add(completion.submit(java.util.concurrent.Callable {
                            try { provider(name,query,http(child),{child.remaining();Unit}).also { diagnostic(name,if (it.isEmpty()) "empty" else "results") } }
                            catch (error:Exception) {
                                val frame=error.stackTrace.firstOrNull { it.className.startsWith("org.pipcompanion.android.") }
                                diagnostic(name,if (error is WebHttpFailure) error.code else error.javaClass.simpleName+(frame?.let { "@${it.fileName}:${it.lineNumber}" }?:""));emptyList()
                            }
                        }))
                    }
                    for (ignored in names) {
                        val future=completion.poll(call.remaining(),TimeUnit.MILLISECONDS)?:error("Search deadline")
                        val result=future.get()
                        if (hits.isEmpty()&&result.isNotEmpty()) hits.addAll(result.take(4))
                        // First successful provider, like DDGS's bounded engine
                        // selection. Stop other sockets before reading pages.
                        if (hits.isNotEmpty()) break
                    }
                } finally { children.forEach(call::release);futures.forEach { it.cancel(true) };providers.purge() }
                if (hits.isNotEmpty()) break
            }
            progress("reading")
            for (hit in hits.take(2)) {
                call.remaining()
                try { pages.add(page(http(call).fetch(hit.url),hit.url,guard={call.remaining();Unit})) } catch (_:Exception) { call.remaining() }
            }
            return WebEvidence(query,hits,pages,when { hits.isEmpty()->"No search results available";pages.isEmpty()->"Page reading unavailable; search snippets only";else->null })
        } catch (_:Exception) { return WebEvidence(query,emptyList(),emptyList(),"Search unavailable; no verified web evidence") }
    }
}
