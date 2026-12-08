package org.pipcompanion.android

import java.io.BufferedInputStream
import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.nio.charset.Charset
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import javax.net.ssl.SNIHostName
import javax.net.ssl.SSLSocket
import javax.net.ssl.SSLSocketFactory

internal class WebCall(val alive:()->Boolean={true},val clock:()->Long={System.nanoTime()/1000000},val budget:Long=18000) {
    private val started=clock()
    private val cancelled=AtomicBoolean(false)
    private val sockets=ConcurrentHashMap.newKeySet<Socket>()
    private val children=ConcurrentHashMap.newKeySet<WebCall>()
    fun remaining():Long {
        if (cancelled.get()) throw WebHttpFailure("cancelled")
        if (!alive()) throw WebHttpFailure("authority")
        return (budget-(clock()-started)).also { if (it<=0) throw WebHttpFailure("deadline") }
    }
    fun attach(socket:Socket) { sockets.add(socket);try { remaining() } catch (e:Exception) { detach(socket);throw e } }
    fun detach(socket:Socket) { sockets.remove(socket);try { socket.close() } catch (_:Exception) {} }
    fun cancel() { cancelled.set(true);children.toList().forEach { it.cancel() };sockets.toList().forEach(::detach) }
    fun expired()=clock()-started>=budget
    fun child():WebCall=WebCall({ remaining()>0 },clock,remaining()).also { children.add(it) }
    fun release(child:WebCall) { children.remove(child);child.cancel() }
    fun socketCount():Int=sockets.size+children.sumOf { it.socketCount() }
}

internal data class WebDocument(val url:String,val text:String,val mime:String)
internal class WebHttpFailure(val code:String):java.io.IOException(code)

// A single HTTP/1.1 exchange at a time per instance. No proxy, cookies, cache,
// redirects in a library, or hidden DNS lookup. HTTPS wraps the pinned socket
// using the original hostname for system trust, hostname verification and SNI.
internal class WebHttp(
    private val call:WebCall,
    private val resolve:(String)->Array<InetAddress> = { InetAddress.getAllByName(it) },
    private val tls:SSLSocketFactory=SSLSocketFactory.getDefault() as SSLSocketFactory,
    private val socketFactory:()->Socket={Socket()}
) {
    companion object {
        const val MAX_BYTES=512*1024
        // DNS cannot reliably be interrupted on all supported Android releases.
        // A fixed pool and bounded queue cap stalled lookups across all turns.
        private val dns=ThreadPoolExecutor(2,2,0,TimeUnit.SECONDS,ArrayBlockingQueue<Runnable>(2),ThreadPoolExecutor.AbortPolicy())
    }
    fun fetch(raw:String,form:String?=null,referer:String?=null,maxBytes:Int=MAX_BYTES,session:WebCookies?=null):WebDocument {
        require(maxBytes in listOf(MAX_BYTES,2*1024*1024))
        val urlLimit=if (session==null) 2048 else 8192
        var url=WebPolicy.url(raw,urlLimit);var data=form
        repeat(if (session==null) 4 else 8) {
            call.remaining()
            val host=url.host.removePrefix("[").removeSuffix("]")
            val lookup=dns.submit<Array<InetAddress>> { resolve(host) }
            val addresses=try { WebPolicy.publicAddresses(lookup.get(minOf(4000,call.remaining()),TimeUnit.MILLISECONDS)) }
                finally { lookup.cancel(true);dns.purge() }
            val socket=socketFactory();call.attach(socket)
            var live=socket
            try {
                val port=if (url.scheme=="https") 443 else 80
                socket.soTimeout=minOf(4000,call.remaining()).toInt()
                socket.connect(InetSocketAddress(addresses[0],port),minOf(4000,call.remaining()).toInt())
                if (url.scheme=="https") {
                    val secure=tls.createSocket(socket,host,port,true) as SSLSocket
                    live=secure;call.attach(secure)
                    secure.sslParameters=secure.sslParameters.apply {
                        endpointIdentificationAlgorithm="HTTPS"
                        if (!host.contains(':')&&!host.matches(Regex("[0-9.]+"))) serverNames=listOf(SNIHostName(host))
                    }
                    secure.soTimeout=minOf(4000,call.remaining()).toInt();secure.startHandshake()
                }
                val body=data?.toByteArray(Charsets.UTF_8)
                require(body==null||body.size<=16384)
                val path=(url.rawPath?:"/")+(url.rawQuery?.let { "?$it" }?:"")
                val headers=buildString {
                    append(if (body==null) "GET " else "POST ");append(path);append(" HTTP/1.1\r\nHost: ");append(url.rawAuthority)
                    append("\r\nUser-Agent: ")
                    append(if (session!=null) "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36" else "PipCompanion/0.1 (page reader)")
                    append("\r\nAccept: text/html,text/plain,application/xhtml+xml\r\nAccept-Encoding: identity\r\nConnection: close\r\n")
                    append("Accept-Language: en-US,en;q=0.9\r\n")
                    session?.header(url)?.takeIf { it.isNotEmpty() }?.let { append("Cookie: $it\r\n") }
                    if (referer!=null) { append("Referer: ");append(WebPolicy.url(referer,urlLimit));append("\r\n") }
                    if (body!=null) append("Content-Type: application/x-www-form-urlencoded\r\nContent-Length: ${body.size}\r\n")
                    append("\r\n")
                }
                live.getOutputStream().apply { write(headers.toByteArray(Charsets.US_ASCII));if (body!=null) write(body);flush() }
                val input=BufferedInputStream(live.getInputStream(),8192)
                val checkRead={ live.soTimeout=minOf(4000,call.remaining()).toInt();Unit }
                val response=readHeaders(input,checkRead)
                session?.receive(url,response.second["set-cookie"]?.split('\n')?:emptyList())
                if (response.first in listOf(301,302,303,307,308)) {
                    val location=response.second["location"]?:error("Missing redirect")
                    url=WebPolicy.url(url.resolve(location).toString(),urlLimit)
                    if (response.first==303||response.first in listOf(301,302)&&data!=null) data=null
                } else {
                    if (response.first!=200) throw WebHttpFailure("HTTP_${response.first}")
                    val type=response.second["content-type"]?.lowercase()?:""
                    if (type.substringBefore(';').trim() !in listOf("text/html","text/plain","application/xhtml+xml")) throw WebHttpFailure("mime")
                    if ((response.second["content-encoding"]?:"identity").lowercase()!="identity") throw WebHttpFailure("encoding")
                    val rawBytes=readBody(input,response.second,checkRead,maxBytes)
                    val charset=Regex("charset=[\"']?([\\w-]+)").find(type)?.groupValues?.get(1)
                    val encoding=try { Charset.forName(charset?:"UTF-8") } catch (_:Exception) { Charsets.UTF_8 }
                    return WebDocument(url.toString(),String(rawBytes,encoding),type.substringBefore(';').trim())
                }
            } finally { call.detach(live);if (live!==socket) call.detach(socket) }
        }
        throw WebHttpFailure("redirect_limit")
    }
    private fun line(input:InputStream,max:Int,guard:()->Unit):String {
        val out=ByteArrayOutputStream()
        while (true) {
            guard();val b=input.read();check(b>=0) { "Truncated HTTP headers" }
            if (b==10) { val bytes=out.toByteArray();check(bytes.isNotEmpty()&&bytes.last()==13.toByte());return String(bytes,0,bytes.size-1,Charsets.ISO_8859_1) }
            if (out.size()>=max) throw WebHttpFailure("header_limit");out.write(b)
        }
    }
    private fun readHeaders(input:InputStream,guard:()->Unit):Pair<Int,Map<String,String>> {
        val status=line(input,8192,guard)
        val match=Regex("HTTP/1\\.[01] ([0-9]{3})(?: .*|)").matchEntire(status)?:error("Invalid HTTP status")
        var total=status.length;val headers=mutableMapOf<String,String>()
        repeat(100) {
            val item=line(input,8192,guard);total+=item.length+2;check(total<=32768)
            if (item.isEmpty()) return match.groupValues[1].toInt() to headers
            val split=item.indexOf(':');check(split>0&&item.first()!=' '&&item.first()!='\t')
            val key=item.substring(0,split).lowercase();val value=item.substring(split+1).trim()
            check(key.matches(Regex("[a-z0-9!#$%&'*+.^_`|~-]+")))
            if (key in listOf("content-length","transfer-encoding","content-type","content-encoding","location")) check(key !in headers) { "Ambiguous HTTP headers" }
            headers[key]=if (key=="set-cookie"&&key in headers) headers.getValue(key)+"\n"+value else value
        }
        error("Too many HTTP headers")
    }
    private fun readBody(input:InputStream,headers:Map<String,String>,guard:()->Unit,maxBytes:Int):ByteArray {
        val length=headers["content-length"]?.let { check(it.matches(Regex("[0-9]+")));it.toLong().also { n->if (n>maxBytes) throw WebHttpFailure("body_limit") } }
        val transfer=headers["transfer-encoding"]?.lowercase()
        check(transfer==null||transfer=="chunked");check(transfer==null||length==null)
        val out=ByteArrayOutputStream();val buffer=ByteArray(8192)
        fun copy(count:Long?) {
            var left=count
            while (left==null||left>0) {
                guard();val n=input.read(buffer,0,minOf(buffer.size.toLong(),left?:buffer.size.toLong(),(maxBytes+1L-out.size())).toInt())
                if (n<0) { check(left==null||left==0L) { "Truncated HTTP body" };break }
                check(n>0);out.write(buffer,0,n);if (out.size()>maxBytes) throw WebHttpFailure("body_limit")
                left=left?.minus(n)
            }
        }
        if (transfer=="chunked") {
            repeat(4096) {
                val size=line(input,1024,guard).substringBefore(';').trim()
                check(size.matches(Regex("[0-9a-fA-F]{1,8}")))
                val n=size.toLong(16);if (n>maxBytes-out.size()) throw WebHttpFailure("body_limit")
                if (n==0L) {
                    var trailers=0
                    repeat(32) { val v=line(input,2048,guard);trailers+=v.length+2;check(trailers<=2048);if (v.isEmpty()) return out.toByteArray() }
                    error("Too many HTTP trailers")
                }
                copy(n);check(line(input,2,guard).isEmpty())
            }
            error("Too many HTTP chunks")
        }
        copy(length);return out.toByteArray()
    }
}
