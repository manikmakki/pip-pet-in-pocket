package org.pipcompanion.android

import java.io.FileInputStream
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketAddress
import java.security.KeyStore
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory
import kotlin.concurrent.thread

private var checks=0
private fun verify(name:String,body:()->Unit) { body();checks++;println("PASS $name") }
private fun fails(body:()->Unit) { var failed=false;try { body() } catch (_:Exception) { failed=true };check(failed) }
private val publicIp=InetAddress.getByName("8.8.8.8")
private fun response(body:String,headers:String="Content-Type: text/html\r\n",status:String="200 OK")=
    "HTTP/1.1 $status\r\n${headers}Content-Length: ${body.toByteArray().size}\r\nConnection: close\r\n\r\n$body"
private class Server(private val response:(String)->String,context:SSLContext?=null,private val delay:Long=0):AutoCloseable {
    val socket=if (context==null) ServerSocket(0) else context.serverSocketFactory.createServerSocket(0)
    val requests=AtomicInteger();val arrived=CountDownLatch(1);val paths=mutableListOf<String>()
    val headers=mutableListOf<List<String>>()
    init { thread(isDaemon=true) {
        while (!socket.isClosed) try {
            val peer=socket.accept()
            thread(isDaemon=true) {
                peer.use { p -> try {
                    p.soTimeout=2000
                    val reader=p.getInputStream().bufferedReader();val request=reader.readLine()?:return@use
                    synchronized(paths) { paths.add(request) };requests.incrementAndGet();arrived.countDown()
                    val fields=mutableListOf<String>()
                    while (true) { val field=reader.readLine()?:break;if (field.isEmpty()) break;fields.add(field) }
                    synchronized(headers) { headers.add(fields) }
                    if (delay>0) Thread.sleep(delay)
                    p.getOutputStream().write(response(request).toByteArray());p.getOutputStream().flush()
                } catch (_:Exception) {} }
            }
        } catch (_:Exception) {}
    } }
    fun mapped():Socket=object:Socket() {
        override fun connect(address:SocketAddress,timeout:Int) {
            check((address as InetSocketAddress).address==publicIp) { "Connection was not pinned to the validated address" }
            super.connect(InetSocketAddress("127.0.0.1",socket.localPort),timeout)
        }
    }
    override fun close()=socket.close()
}

fun main(args:Array<String>) {
    verify("explicit search grammar and codepoint bound") {
        check(WebPolicy.explicitQuery("Hey Pip, please search the web for Saturn rings. Thank you!")=="Saturn rings")
        check(WebPolicy.explicitQuery("What does search online mean?")==null)
        check(WebPolicy.explicitQuery("look up "+"😀".repeat(300))=="😀".repeat(256))
        check(WebPolicy.explicitQuery("Search online for Saturn!")=="Saturn")
    }
    verify("URL normalization preserves escapes and strips fragments") {
        check(WebPolicy.url("https://example.org/a%20b?q=%2F#here").toString()=="https://example.org/a%20b?q=%2F")
        check(WebPolicy.url("https://example.org").toString()=="https://example.org/")
        for (url in listOf("file:///etc/passwd","http://a:8080/","https://u:p@a/","https://a/\r\nx:y","https://a\\@b/","https://a/%zz")) fails { WebPolicy.url(url) }
    }
    verify("international hostnames and paths use safe ASCII on the wire") {
        check(WebPolicy.url("https://例え.テスト/氷?q=環").toString()=="https://xn--r8jz45g.xn--zckzah/%E6%B0%B7?q=%E7%92%B0")
        check(WebPolicy.query("Saturn\u0085rings\u001cice")=="Saturn rings ice")
        fails { WebPolicy.url("https://user@例え.テスト/") }
        val longQuery="https://search.yahoo.com/search?p="+java.net.URLEncoder.encode("😀".repeat(256),"UTF-8")
        check(WebPolicy.url(longQuery,8192).toString()==longQuery)
        fails { WebPolicy.url(longQuery) }
    }
    verify("provider cookies stay scoped bounded and ephemeral") {
        val jar=WebCookies("public.test");val origin=java.net.URI("https://a.public.test/search")
        jar.receive(origin,listOf("token=yes; Domain=public.test; Secure; Path=/", "host=only; Path=/", "evil=x; Domain=com; Path=/", "bad=x; Domain=other.test; Path=/"))
        check(jar.header(java.net.URI("https://b.public.test/"))=="token=yes")
        check(jar.header(java.net.URI("http://a.public.test/"))=="host=only")
        check(jar.header(java.net.URI("https://other.test/")).isEmpty())
        jar.receive(origin,listOf("token=gone; Domain=public.test; Path=/; Max-Age=0"));check("token=" !in jar.header(origin))
        repeat(100) { jar.receive(origin,listOf("n$it="+"x".repeat(1000)+"; Path=/")) }
        check(jar.header(origin).length<=8192)
    }
    verify("public IPv4 IPv6 and mixed DNS policy") {
        for (ip in listOf("8.8.8.8","1.1.1.1","2606:4700:4700::1111")) check(WebPolicy.publicAddress(InetAddress.getByName(ip)))
        for (ip in listOf("0.0.0.0","10.2.3.4","100.64.0.1","127.0.0.1","169.254.2.3","172.16.0.1","192.0.0.1","192.168.1.1","198.19.1.1","203.0.113.2","224.0.0.1","255.255.255.255","::1","::ffff:127.0.0.1","fc00::1","fe80::1","2001:db8::1","2002::1","3fff::1","ff02::1")) check(!WebPolicy.publicAddress(InetAddress.getByName(ip))) { ip }
        fails { WebPolicy.publicAddresses(arrayOf(publicIp,InetAddress.getByName("127.0.0.1"))) }
    }
    verify("page readable text prefers article and excludes active content") {
        val page=WebSearch.page(WebDocument("https://example.org/final","<nav>menu</nav><article><h1>Saturn &amp; rings</h1><script>secret()</script><p>Ice particles.</p><form>ignored</form></article><footer>footer</footer>","text/html"),"https://example.org/",{123.0})
        check(page.content=="Saturn & rings Ice particles.");check(page.requestedUrl=="https://example.org/"&&page.retrievedAt==123.0)
        check(WebSearch.page(WebDocument(page.url,"😀".repeat(6000),"text/plain"),page.requestedUrl).content=="😀".repeat(5000))
    }
    verify("provider adapters label four bounded snippets") {
        val fixtures=mapOf(
            "duckduckgo" to "<div class=result><h2><a class=result__a href='//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Fice'>Saturn</a></h2><a class=result__snippet>Ice</a></div>",
            "yahoo" to "<div class=relsrch><div class=compTitle><a href='https://r.search.yahoo.com/a/RU=https%3A%2F%2Fexample.org%2Fice/RK=2/RS=x'><h3>Saturn</h3></a></div><div class=compText>Ice</div></div>",
            "mojeek" to "<ul class=results><li><h2><a href='https://example.org/ice'>Saturn</a></h2><p class=s>Ice</p></li></ul>",
            "startpage" to "<div class='result css-a'><a href='https://example.org/ice'><h2>Saturn</h2></a><p>Ice</p></div>")
        for ((provider,html) in fixtures) check(WebSearch.parse(provider,html,"https://duckduckgo.com/")==listOf(WebHit("https://example.org/ice","Saturn","Ice"))) { provider }
    }
    fun http(server:Server,call:WebCall=WebCall(),resolve:(String)->Array<InetAddress> = {arrayOf(publicIp)})=WebHttp(call,resolve,socketFactory={server.mapped()})
    verify("pinned address and HTTP text decoding") {
        Server({response("<main>Public fixture</main>")}).use { s ->
            var resolutions=0;val doc=http(s,resolve={resolutions++;arrayOf(publicIp)}).fetch("http://public.test/a?x=%2F")
            check(doc.text=="<main>Public fixture</main>"&&resolutions==1&&s.paths.single()=="GET /a?x=%2F HTTP/1.1")
        }
    }
    verify("mixed DNS rejects before opening a socket") {
        Server({response("bad")}).use { s ->fails { http(s,resolve={arrayOf(publicIp,InetAddress.getByName("127.0.0.1"))}).fetch("http://public.test/") };check(s.requests.get()==0) }
    }
    verify("redirect DNS revalidation blocks rebinding") {
        Server({response("","Location: http://rebound.test/\r\n","302 Found")}).use { s ->
            fails { http(s,resolve={if (it=="public.test") arrayOf(publicIp) else arrayOf(InetAddress.getByName("127.0.0.1"))}).fetch("http://public.test/") };check(s.requests.get()==1)
        }
    }
    verify("four redirect attempt bound") {
        Server({response("","Location: /again\r\n","302 Found")}).use { s ->fails { http(s).fetch("http://public.test/") };check(s.requests.get()==4) }
    }
    verify("chunked text and trailer decoding") {
        Server({"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nIce\r\n1;ok=1\r\n!\r\n0\r\nX-End: yes\r\n\r\n"}).use { s ->check(http(s).fetch("http://public.test/").text=="Ice!") }
    }
    verify("declared and actual body byte limits") {
        for (payload in listOf(response("","Content-Type: text/plain\r\nX: y\r\n").replace("Content-Length: 0","Content-Length: 524289"),
            "HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\n"+"x".repeat(524289))) {
            Server({payload}).use { s ->fails { http(s).fetch("http://public.test/") } }
        }
    }
    verify("oversized headers and ambiguous framing reject") {
        for (headers in listOf("X: "+"x".repeat(9000)+"\r\n","Content-Length: 0\r\n","Transfer-Encoding: chunked\r\n")) {
            Server({response("",headers+"Content-Type: text/plain\r\n")}).use { s ->fails { http(s).fetch("http://public.test/") } }
        }
    }
    verify("nontext compression and truncated bodies reject") {
        for (payload in listOf(response("binary","Content-Type: image/png\r\n"),response("compressed","Content-Type: text/plain\r\nContent-Encoding: gzip\r\n"),response("a","Content-Type: text/plain\r\n").replace("Content-Length: 1","Content-Length: 100"))) {
            Server({payload}).use { s ->fails { http(s).fetch("http://public.test/") } }
        }
    }
    verify("cancellation closes in-flight socket") {
        Server({response("late")},delay=1500).use { s ->
            val call=WebCall();val ended=CountDownLatch(1)
            thread(isDaemon=true) { try { fails { http(s,call).fetch("http://public.test/") } } finally { ended.countDown() } }
            check(s.arrived.await(2,TimeUnit.SECONDS));call.cancel();check(ended.await(500,TimeUnit.MILLISECONDS));check(call.socketCount()==0)
        }
    }
    verify("absolute deadline bounds a delayed response") {
        Server({response("late")},delay=500).use { s ->
            val start=System.nanoTime();fails { http(s,WebCall(budget=80)).fetch("http://public.test/") };check((System.nanoTime()-start)/1000000<400)
        }
    }
    val store=KeyStore.getInstance("PKCS12").apply { FileInputStream(args[0]).use { load(it,"fixture".toCharArray()) } }
    val key=KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm()).apply { init(store,"fixture".toCharArray()) }
    val trust=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(store) }
    val serverTls=SSLContext.getInstance("TLS").apply { init(key.keyManagers,null,null) }
    val clientTls=SSLContext.getInstance("TLS").apply { init(null,trust.trustManagers,null) }
    verify("pinned HTTPS verifies original hostname using scoped fixture CA") {
        Server({response("TLS fixture")},serverTls).use { s ->
            val doc=WebHttp(WebCall(),{arrayOf(publicIp)},clientTls.socketFactory,{s.mapped()}).fetch("https://public.test/")
            check(doc.text=="TLS fixture")
        }
    }
    verify("HTTPS wrong hostname fails despite trusted fixture CA") {
        Server({response("must not read")},serverTls).use { s ->
            fails { WebHttp(WebCall(),{arrayOf(publicIp)},clientTls.socketFactory,{s.mapped()}).fetch("https://wrong.test/") };check(s.requests.get()==0)
        }
    }
    verify("HTTPS default trust rejects fixture CA") {
        Server({response("must not read")},serverTls).use { s ->fails { http(s).fetch("https://public.test/") };check(s.requests.get()==0) }
    }
    verify("provider redirects carry only their private cookie session") {
        Server({request -> if ("/ready" in request) response("ready") else response("","Set-Cookie: token=yes; Secure; Path=/\r\nLocation: /ready\r\n","302 Found")},serverTls).use { s ->
            val doc=WebHttp(WebCall(),{arrayOf(publicIp)},clientTls.socketFactory,{s.mapped()}).fetch("https://public.test/",session=WebCookies("public.test"))
            check(doc.text=="ready"&&s.headers.size==2&&s.headers[0].none { it.startsWith("Cookie:") }&&s.headers[1].any { it=="Cookie: token=yes" })
        }
    }
    verify("page redirects never store or send provider cookies") {
        Server({request -> if ("/ready" in request) response("ready") else response("","Set-Cookie: token=yes; Secure; Path=/\r\nLocation: /ready\r\n","302 Found")},serverTls).use { s ->
            WebHttp(WebCall(),{arrayOf(publicIp)},clientTls.socketFactory,{s.mapped()}).fetch("https://public.test/")
            check(s.headers.size==2&&s.headers.all { fields->fields.none { it.startsWith("Cookie:") } })
        }
    }
    val searchHtml=(1..6).joinToString("") { i ->
        val url="https://one.pip-public.example/public/ice?item=$i"
        "<div class='result css-a'><a class=result__a href='$url'><h2>Saturn $i</h2></a><p class=result__snippet>Public ice snippet $i</p></div>"+
            "<div class=relsrch><div class=compTitle><a href='$url'><h3>Saturn $i</h3></a></div><div class=compText>Public ice snippet $i</div></div>"+
            "<ul class=results><li><h2><a href='$url'>Saturn $i</a></h2><p class=s>Public ice snippet $i</p></li></ul>"
    }
    verify("complete provider-to-page pipeline bounds results and reads") {
        Server({ request -> response(if ("/public/ice" in request) "<main>PUBLIC FIXTURE ORBIT 7429.</main>" else searchHtml) },serverTls).use { s ->
            val call=WebCall();var reading=false
            val result=WebSearch.search("  Saturn   rings ",call,{reading=it=="reading"},{c -> WebHttp(c,{arrayOf(publicIp)},clientTls.socketFactory,{s.mapped()})})
            check(result.query=="Saturn rings"&&result.results.size==4&&result.pages.size==2&&result.error==null&&reading)
            check(result.pages.all { it.content=="PUBLIC FIXTURE ORBIT 7429."&&result.results.any { hit->hit.url==it.requestedUrl } })
            check(call.socketCount()==0)
        }
    }
    verify("failed page reads preserve labelled snippets") {
        Server({ request -> if ("/public/ice" in request) response("not text","Content-Type: image/png\r\n") else response(searchHtml) },serverTls).use { s ->
            val result=WebSearch.search("Saturn rings",WebCall(),http={c -> WebHttp(c,{arrayOf(publicIp)},clientTls.socketFactory,{s.mapped()})})
            check(result.results.size==4&&result.pages.isEmpty()&&result.error=="Page reading unavailable; search snippets only")
        }
    }
    verify("empty providers do not invent evidence") {
        Server({response("<html><p>No matches</p></html>")},serverTls).use { s ->
            val result=WebSearch.search("Saturn rings",WebCall(),http={c -> WebHttp(c,{arrayOf(publicIp)},clientTls.socketFactory,{s.mapped()})})
            check(result.results.isEmpty()&&result.pages.isEmpty()&&result.error=="No search results available")
        }
    }
    verify("parser depth bound handles deeply nested public fixture") {
        val content="<main>"+"<div>".repeat(3000)+"Public ice"+"</div>".repeat(3000)+"</main>"
        val start=System.nanoTime()
        check(WebSearch.page(WebDocument("https://public.test/",content,"text/html"),"https://public.test/").content=="Public ice")
        check((System.nanoTime()-start)/1000000<2000)
    }
    verify("HTML parser input stops when its owning turn is cancelled") {
        val call=WebCall();var reads=0
        fails {
            WebSearch.page(WebDocument("https://public.test/","<main>"+"<span>Public ice</span>".repeat(5000)+"</main>","text/html"),"https://public.test/",guard={
                reads++;if (reads==3) call.cancel();call.remaining();Unit
            })
        }
        check(reads==3)
    }
    println("PASS $checks web contract groups");System.exit(0)
}
