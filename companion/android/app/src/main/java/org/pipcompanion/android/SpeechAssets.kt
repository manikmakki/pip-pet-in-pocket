package org.pipcompanion.android

import android.app.Application
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import java.util.zip.ZipFile

// Public model data only. Character checkpoints and user audio never enter this
// replaceable code cache. Run on the speech worker, including cache validation.
internal class SpeechAssets(private val app:Application) {
    private fun hash(file:File):String {
        val hash=MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input -> val buffer=ByteArray(32768);while (true) {
            val count=input.read(buffer);if (count<0) break;hash.update(buffer,0,count)
        } }
        return hash.digest().joinToString("") { "%02x".format(it.toInt() and 255) }
    }
    fun recognitionModel():File {
        val manifest=app.assets.open("speech/manifest.json").use { input ->
            val data=input.readBytes();require(data.size<=65536);JSONObject(String(data,Charsets.UTF_8))
        }
        val model=manifest.getJSONObject("model");val archiveName=model.getString("name")
        require(archiveName=="vosk-model-small-en-us-0.15.zip")
        val entries=manifest.getJSONArray("files");require(entries.length() in 1..64)
        val expected=linkedMapOf<String,JSONObject>()
        for (i in 0 until entries.length()) {
            val entry=entries.getJSONObject(i);val path=entry.getString("path")
            require(path.startsWith("vosk-model-small-en-us-0.15/") && path.matches(Regex("[A-Za-z0-9_./-]+")) && path.split('/').none { it==".."||it.isEmpty() })
            require(entry.getLong("bytes") in 1..64_000_000 && !expected.containsKey(path));expected[path]=entry
        }
        val cache=File(app.codeCacheDir,"speech-vosk-${model.getString("sha256")}")
        fun valid(root:File)=expected.all { (path,entry) ->
            val file=File(root,path);file.isFile && file.length()==entry.getLong("bytes") && hash(file)==entry.getString("sha256")
        }
        if (!valid(cache)) {
            val staging=File(app.codeCacheDir,"speech-vosk-preparing");staging.deleteRecursively();check(staging.mkdirs())
            val zip=File(staging,"model.zip")
            try {
                app.assets.open("speech/$archiveName").use { input -> zip.outputStream().use { output ->
                    val buffer=ByteArray(32768);var total=0L
                    while (true) {
                        val count=input.read(buffer);if (count<0) break;total+=count
                        require(total<=model.getLong("bytes"));output.write(buffer,0,count)
                    }
                } }
                check(zip.length()==model.getLong("bytes") && hash(zip)==model.getString("sha256")) { "Speech archive checksum mismatch" }
                ZipFile(zip).use { archive ->
                    for ((path,entry) in expected) {
                        val source=requireNotNull(archive.getEntry(path));require(source.size==entry.getLong("bytes"))
                        val destination=File(staging,path);check(destination.parentFile!!.isDirectory||destination.parentFile!!.mkdirs())
                        archive.getInputStream(source).use { input -> destination.outputStream().use { output ->
                            val buffer=ByteArray(32768);var total=0L
                            while (true) {
                                val count=input.read(buffer);if (count<0) break;total+=count
                                require(total<=entry.getLong("bytes"));output.write(buffer,0,count)
                            }
                        } }
                    }
                }
                check(valid(staging)) { "Speech model checksum mismatch" };check(zip.delete())
                check(!cache.exists()||cache.deleteRecursively());check(staging.renameTo(cache))
            } finally { staging.deleteRecursively() }
        }
        return File(cache,"vosk-model-small-en-us-0.15")
    }
}
