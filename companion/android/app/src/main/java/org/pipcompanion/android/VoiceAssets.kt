package org.pipcompanion.android

import android.app.Application
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import java.util.zip.ZipFile

// Independently repairable public primary/fallback data. No private character,
// recording, spoken text or synthesized audio is stored in these directories.
internal class VoiceAssets(private val app:Application) {
    private fun hash(file:File):String {
        val hash=MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input -> val buffer=ByteArray(32768);while (true) {
            val count=input.read(buffer);if (count<0) break;hash.update(buffer,0,count)
        } };return hash.digest().joinToString("") { "%02x".format(it.toInt() and 255) }
    }
    fun directory(part:String):File {
        require(part in listOf("amy","fallback"))
        val spec=app.assets.open("tts/$part.json").use { input ->
            val data=input.readBytes();require(data.size<=512000);JSONObject(String(data,Charsets.UTF_8))
        }
        require(spec.getInt("version")==1 && spec.getString("part")==part && spec.getString("archive")=="$part.zip")
        require(spec.getLong("bytes") in 1..128_000_000)
        val digest=spec.getString("sha256");require(digest.matches(Regex("[0-9a-f]{64}")))
        val entries=spec.getJSONArray("files");require(entries.length() in 1..1200)
        val expected=linkedMapOf<String,JSONObject>();var total=0L
        for (i in 0 until entries.length()) {
            val e=entries.getJSONObject(i);val path=e.getString("path")
            require(path.length<=180 && path.split('/').none { it==".."||it.isEmpty() } && !path.contains('\\') && !path.contains('\u0000'))
            require(path.startsWith("espeak-ng-data/") || part=="amy"&&path in listOf("en_US-amy-low.onnx","en_US-amy-low.onnx.json","MODEL_CARD"))
            require(!expected.containsKey(path)&&e.getLong("bytes") in 1..64_000_000);total+=e.getLong("bytes");require(total<=128_000_000);expected[path]=e
        }
        val cache=File(app.codeCacheDir,"tts-$part-${digest.take(16)}")
        fun valid(root:File)=expected.all { (path,e) -> val f=File(root,path);f.isFile&&f.length()==e.getLong("bytes")&&hash(f)==e.getString("sha256") }
        if (!valid(cache)) {
            val staging=File(app.codeCacheDir,"tts-$part-preparing");staging.deleteRecursively();check(staging.mkdirs())
            val packed=File(staging,"data.zip")
            try {
                app.assets.open("tts/$part.zip").use { input -> packed.outputStream().use { output ->
                    val buffer=ByteArray(32768);var copied=0L
                    while (true) { val n=input.read(buffer);if (n<0) break;copied+=n;require(copied<=spec.getLong("bytes"));output.write(buffer,0,n) }
                } }
                check(packed.length()==spec.getLong("bytes")&&hash(packed)==digest) { "Voice archive checksum mismatch" }
                ZipFile(packed).use { zip ->
                    for ((path,e) in expected) {
                        val entry=requireNotNull(zip.getEntry(path));require(entry.size==e.getLong("bytes"));val file=File(staging,path)
                        check(file.parentFile!!.isDirectory||file.parentFile!!.mkdirs())
                        zip.getInputStream(entry).use { input -> file.outputStream().use { output ->
                            val buffer=ByteArray(32768);var copied=0L
                            while (true) { val n=input.read(buffer);if (n<0) break;copied+=n;require(copied<=e.getLong("bytes"));output.write(buffer,0,n) }
                        } }
                    }
                }
                check(valid(staging)) { "Voice data checksum mismatch" };check(packed.delete())
                check(!cache.exists()||cache.deleteRecursively());check(staging.renameTo(cache))
            } finally { staging.deleteRecursively() }
        }
        return cache
    }
}
