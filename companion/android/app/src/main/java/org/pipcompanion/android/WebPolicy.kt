package org.pipcompanion.android

import java.net.InetAddress
import java.net.URI
import java.net.IDN

// Pure contracts shared by the device worker and JVM fixtures. Never resolve a
// hostname in URL validation: resolution happens once at the socket boundary.
internal object WebPolicy {
    fun cut(value:String,limit:Int):String = if (value.codePointCount(0,value.length)<=limit) value else value.substring(0,value.offsetByCodePoints(0,limit))
    fun compact(value:String)=value.replace(Regex("[\\s\\p{Z}\\u0085\\u001c-\\u001f]+")," ").trim()
    fun query(value:String):String=compact(value).also { require(it.codePointCount(0,it.length) in 1..256) }
    fun explicitQuery(text:String):String? {
        val match=Regex("^(?:hey pip[, ]+)?(?:please )?(?:search (?:the web|online|the internet)(?: for)?|look up|look online for)\\s+(.+)",RegexOption.IGNORE_CASE).find(text.trim())?:return null
        return cut(compact(match.groupValues[1].split(Regex("[.!?](?:\\s|$)"),2)[0]),256).takeIf { it.isNotEmpty() }
    }
    fun url(value:String,maxLength:Int=2048):URI {
        require(maxLength in listOf(2048,8192))
        require(value.isNotEmpty()&&value.codePointCount(0,value.length)<=maxLength&&value.none { it.code<33 })
        var u=URI(value);val scheme=u.scheme?.lowercase()
        require(scheme in listOf("http","https")&&u.rawAuthority!=null&&'@' !in u.rawAuthority)
        if (u.host==null&&!u.rawAuthority.startsWith('[')) {
            val parts=u.rawAuthority.split(':');require(parts.size in 1..2)
            val host=IDN.toASCII(parts[0],IDN.USE_STD3_ASCII_RULES)
            val port=parts.getOrNull(1)?.also { require(it.matches(Regex("[0-9]+"))) }
            u=URI("$scheme://$host${port?.let { ":$it" }?:""}${u.rawPath?:""}${u.rawQuery?.let { "?$it" }?:""}")
        }
        require(scheme in listOf("http","https")&&!u.host.isNullOrEmpty()&&u.rawUserInfo==null)
        require(u.port==-1||u.port==if (scheme=="http") 80 else 443)
        // Retain percent escaping exactly; URI's component constructor would
        // quote an existing percent a second time.
        val normalized=URI("$scheme://${u.rawAuthority}${u.rawPath.takeUnless { it.isNullOrEmpty() }?:"/"}${u.rawQuery?.let { "?$it" }?:""}").toASCIIString()
        require(normalized.length<=maxLength);return URI(normalized)
    }
    private fun prefix(raw:ByteArray,base:IntArray,bits:Int):Boolean {
        for (i in 0 until bits) if ((((raw[i/8].toInt() and 255) shr (7-i%8)) and 1) != ((base[i/8] shr (7-i%8)) and 1)) return false
        return true
    }
    fun publicAddress(address:InetAddress):Boolean {
        val b=address.address
        if (address.isAnyLocalAddress||address.isLoopbackAddress||address.isLinkLocalAddress||address.isSiteLocalAddress||address.isMulticastAddress) return false
        if (b.size==4) {
            val denied=listOf(
                intArrayOf(0,0,0,0) to 8,intArrayOf(10,0,0,0) to 8,intArrayOf(100,64,0,0) to 10,
                intArrayOf(127,0,0,0) to 8,intArrayOf(169,254,0,0) to 16,intArrayOf(172,16,0,0) to 12,
                intArrayOf(192,0,0,0) to 24,intArrayOf(192,0,2,0) to 24,intArrayOf(192,168,0,0) to 16,
                intArrayOf(198,18,0,0) to 15,intArrayOf(198,51,100,0) to 24,intArrayOf(203,0,113,0) to 24,
                intArrayOf(224,0,0,0) to 3)
            return denied.none { prefix(b,it.first,it.second) }
        }
        if (b.size!=16||!prefix(b,intArrayOf(0x20),3)) return false
        // Ordinary global unicast only; excludes transition/tunnel/documentation
        // ranges as in the Fairphone reader's ipaddress checks.
        return listOf(intArrayOf(0x20,1,0) to 23,intArrayOf(0x20,1,0x0d,0xb8) to 32,
            intArrayOf(0x20,2) to 16,intArrayOf(0x3f,0xff,0) to 20).none { prefix(b,it.first,it.second) }
    }
    fun publicAddresses(values:Array<InetAddress>):Array<InetAddress> = values.also {
        require(it.isNotEmpty()&&it.all(::publicAddress)) { "Page address is not public" }
    }
}
