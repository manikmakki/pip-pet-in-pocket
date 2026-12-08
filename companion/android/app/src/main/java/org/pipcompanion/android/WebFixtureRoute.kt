package org.pipcompanion.android

import android.app.Application
import java.io.File
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.net.SocketAddress
import java.net.UnknownHostException
import java.security.KeyStore
import java.security.MessageDigest
import java.security.cert.CertificateFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory

// Debug-only public-fixture routing. Cannot be armed by an Activity intent or
// broadcast. The ADB runner must write the exact one-shot private-cache plan
// and pinned public test certificate while the app is stopped. No system CA,
// DNS, proxy or normal model setting changes. Normal clients use system trust.
internal class WebFixtureRoute private constructor(private val tls:SSLContext) {
    val model=ModelSettings("http://127.0.0.1:31866/v1","public-web-fixture",2.0)
    fun http(call:WebCall):WebHttp {
        check(BuildConfig.DEBUG)
        val names=setOf("html.duckduckgo.com","search.yahoo.com","www.mojeek.com","www.startpage.com",
            "one.pip-public.example","two.pip-public.example","redirect.pip-public.example","wrong.pip-public.example")
        val public=InetAddress.getByAddress(byteArrayOf(8,8,8,8))
        return WebHttp(call,{ host -> if (host in names) arrayOf(public) else if (host=="127.0.0.1") arrayOf(InetAddress.getByAddress(byteArrayOf(127,0,0,1))) else throw UnknownHostException() },tls.socketFactory,{
            object:Socket() {
                override fun connect(address:SocketAddress,timeout:Int) {
                    check((address as InetSocketAddress).address==public)
                    super.connect(InetSocketAddress("127.0.0.1",31865),timeout)
                }
            }
        })
    }
    companion object {
        fun consume(app:Application):WebFixtureRoute? {
            check(BuildConfig.DEBUG)
            val plan=File(app.cacheDir,"web-fixture-plan.txt")
            if (!plan.exists()) return null
            val length=plan.length();val text=if (length in 1..16) plan.readText().trim() else "";check(plan.delete())
            check(text=="fixture")
            val source=File(app.cacheDir,"web-fixture/public-cert.pem");check(source.length() in 1..4096)
            val bytes=source.readBytes()
            val hash=MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it.toInt() and 255) }
            check(hash=="772478ee6ddf18216f9883acd9f13349a2f61d1c991eb850da6992188feb3fb2")
            val cert=CertificateFactory.getInstance("X.509").generateCertificate(bytes.inputStream())
            val store=KeyStore.getInstance(KeyStore.getDefaultType()).apply { load(null);setCertificateEntry("public-fixture",cert) }
            val trust=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(store) }
            return WebFixtureRoute(SSLContext.getInstance("TLS").apply { init(null,trust.trustManagers,null) })
        }
    }
}
