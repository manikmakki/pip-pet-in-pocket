package org.pipcompanion.android

import android.app.Application
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.system.Os
import android.system.OsConstants
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.nio.channels.FileChannel
import java.nio.channels.FileLock
import java.util.UUID
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference

// Optional body-local calibration has its own lock/store and lifetime. It never
// touches the character checkpoint, even during recovery or hardware changes.
internal class EnvironmentSession(private val app:Application) {
    private val worker=Executors.newSingleThreadExecutor()
    private val main=Handler(Looper.getMainLooper())
    private val listeners=mutableSetOf<()->Unit>()
    private val folder=File(app.filesDir,"body")
    private val file=File(folder,"calibration.json")
    private var channel:FileChannel?=null
    private var lock:FileLock?=null
    private val latest=AtomicReference<String?>(null)
    private val writing=AtomicBoolean(false)
    private var lastRequest=0L
    private var hardware=JSONObject()
    private var fingerprint=""
    var handle=0L
        private set
    var recovery="loading"
        private set
    var error:String?=null
        private set
    @Volatile var savedAt=0.0
        private set
    private val session=UUID.randomUUID().toString()
    init {
        worker.execute {
            var created=0L
            try {
                check(folder.isDirectory || folder.mkdirs());Os.chmod(folder.path,448)
                channel=FileOutputStream(File(folder,"writer.lock"),true).channel
                lock=channel!!.tryLock() ?: error("Another calibration writer is active")
                val foundHardware=SensorHardware.describe(app);val signature=SensorHardware.signature(foundHardware)
                var warning:String?=null
                val defaultPolicy=app.assets.open("environment-policy.json").bufferedReader().use { it.readText() }
                var policy=defaultPolicy;var config="{}"
                for (name in listOf("environment-policy.json","perception.json")) {
                    val options=File(folder,name)
                    if (options.exists()) try {
                        val text=read(options)
                        NativeEnvironment.validate("null",if (name=="environment-policy.json") text else policy,if (name=="perception.json") text else config)
                        if (name=="environment-policy.json") policy=text else config=text
                    } catch (failure:Exception) { preserve(options,"$name.corrupt");warning="Invalid body policy preserved; defaults are active." }
                }
                var restored="null";var status="new"
                if (file.exists()) try {
                    val text=read(file);val wrapper=JSONObject(text)
                    require(wrapper.opt("version")==1) { "Unsupported calibration wrapper" }
                    if (wrapper.getString("hardware_signature")!=signature) {
                        atomic(File(folder,"calibration.previous-body.json"),text);status="new_hardware"
                    } else {
                        restored=JSONObject(NativeEnvironment.validate(wrapper.getJSONObject("calibration").toString(),policy,config)).getJSONObject("calibration").toString()
                        status="revalidating"
                    }
                } catch (failure:Exception) { preserve(file,"calibration.corrupt.json");warning="Invalid calibration preserved; a fresh steady window is needed.";status="recovered_new" }
                created=NativeEnvironment.create(restored,policy,config,session,false)
                check(created!=0L) { "Environmental initialization failed" }
                val initial=wrap(NativeEnvironment.snapshot(created),signature,foundHardware)
                atomic(file,initial);val ready=created
                main.post {
                    hardware=foundHardware;fingerprint=signature;handle=ready;recovery=status;error=warning
                    savedAt=CharacterSession.wallSeconds();listeners.toList().forEach { it() }
                }
            } catch (failure:Exception) {
                if (created!=0L) NativeEnvironment.destroy(created)
                main.post { recovery="failed_preserved";error=failure.message ?: "Environmental sensing unavailable";listeners.toList().forEach { it() } }
            }
        }
    }
    fun addListener(listener:()->Unit) { listeners.add(listener) }
    fun removeListener(listener:()->Unit) { listeners.remove(listener) }
    fun delivered(expectedSession:String,id:String,accepted:Boolean) {
        if (handle!=0L && session==expectedSession) NativeEnvironment.delivered(handle,expectedSession,id,accepted)
    }
    fun checkpoint(force:Boolean=false) {
        if (handle==0L) return
        val time=SystemClock.uptimeMillis();if (!force && time-lastRequest<30000) return
        lastRequest=time;latest.set(wrap(NativeEnvironment.snapshot(handle),fingerprint,hardware));save()
    }
    private fun save() {
        if (!writing.compareAndSet(false,true)) return
        worker.execute {
            try { latest.getAndSet(null)?.let { atomic(file,it);savedAt=CharacterSession.wallSeconds() } }
            catch (failure:Exception) { main.post { error="Could not save body calibration: ${failure.message}" } }
            finally { writing.set(false);if (latest.get()!=null) save() }
        }
    }
    fun inspect(now:Double):JSONObject {
        val state=if (handle!=0L) JSONObject(NativeEnvironment.inspect(handle,now)) else JSONObject()
        state.put("recovery",recovery).put("saved_at",savedAt).put("hardware_signature",fingerprint)
        error?.let { state.put("storage_error",it) };return state
    }
    private fun wrap(calibration:String,signature:String,description:JSONObject)=JSONObject().put("version",1)
        .put("hardware_signature",signature).put("hardware",description).put("calibration",JSONObject(calibration)).toString()
    private fun read(path:File):String { require(path.length()<=524288) { "Body file exceeds size limit" };return path.readText(Charsets.UTF_8) }
    private fun preserve(path:File,name:String) {
        if (path.length()<=524288) atomic(File(folder,name),read(path))
        else Os.rename(path.path,File(folder,name).path)
    }
    private fun atomic(path:File,text:String) {
        val temporary=File(path.parentFile,path.name+".new")
        FileOutputStream(temporary).use { output -> Os.chmod(temporary.path,384);output.write(text.toByteArray(Charsets.UTF_8));output.fd.sync() }
        Os.rename(temporary.path,path.path)
        val fd=Os.open(path.parentFile!!.path,OsConstants.O_RDONLY,0)
        try { Os.fsync(fd) } finally { Os.close(fd) }
    }
}
