package org.pipcompanion.android

import java.net.HttpCookie
import java.net.URI

// Ephemeral search-provider session only. Page reads never receive a jar.
// Domains cannot escape the provider's fixed registrable root; the jar caps
// cookie count and aggregate bytes and dies with this one provider attempt.
internal class WebCookies(private val root:String) {
    private data class Entry(val cookie:HttpCookie,val domain:String,val path:String,val hostOnly:Boolean)
    private val entries=ArrayList<Entry>()
    private fun belongs(host:String)=host==root||host.endsWith(".$root")
    fun receive(url:URI,headers:List<String>) {
        val host=url.host.lowercase();if (!belongs(host)) return
        for (header in headers.take(32)) {
            if (header.length>4096) continue
            val cookies=try { HttpCookie.parse(header) } catch (_:Exception) { continue }
            for (cookie in cookies) {
                val only=cookie.domain.isNullOrEmpty();val domain=if (only) host else cookie.domain.lowercase().removePrefix(".")
                if (!belongs(domain)||host!=domain&&!host.endsWith(".$domain")) continue
                if (!cookie.name.matches(Regex("[a-zA-Z0-9!#$%&'*+.^_`|~-]+"))||cookie.value.any { it.code !in 33..126||it in ";,\"\\" }) continue
                val path=cookie.path?.takeIf { it.startsWith('/') }?:url.path.substringBeforeLast('/',"").ifEmpty { "/" }
                if (path.length>2048) continue
                entries.removeAll { it.domain==domain&&it.path==path&&it.cookie.name==cookie.name }
                if (!cookie.hasExpired()) entries.add(Entry(cookie,domain,path,only))
                while (entries.size>32||entries.sumOf { it.cookie.name.length+it.cookie.value.length+it.domain.length+it.path.length }>16384) entries.removeAt(0)
            }
        }
    }
    fun header(url:URI):String {
        val host=url.host.lowercase();if (!belongs(host)) return ""
        entries.removeAll { it.cookie.hasExpired() }
        val path=url.path.ifEmpty { "/" }
        return entries.filter { (host==it.domain||!it.hostOnly&&host.endsWith(".${it.domain}"))&&
            (!it.cookie.secure||url.scheme=="https")&&(path==it.path||path.startsWith(it.path)&& (it.path.endsWith('/')||path.getOrNull(it.path.length)=='/')) }
            .sortedByDescending { it.path.length }.joinToString("; ") { "${it.cookie.name}=${it.cookie.value}" }.takeIf { it.length<=8192 }?:""
    }
}
