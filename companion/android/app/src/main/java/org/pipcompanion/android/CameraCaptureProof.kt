package org.pipcompanion.android

import android.app.Application
import android.graphics.BitmapFactory
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.UUID

// Local physical camera proof. Only dimensions, bounds and counters are saved.
// Images are cleared in RAM, never sent to the model or written to storage.
internal class CameraCaptureProof(private val app:Application,private val vision:VisionInput,private val owner:String) {
    private val main=Handler(Looper.getMainLooper())
    private val report=File(app.filesDir,"camera-capture-report.json")
    private val tests=JSONArray()
    private val session=UUID.randomUUID().toString()
    private var ended=false
    private var phase=0
    private var requested=0.0
    private var expected=""
    private var previousAt=0.0
    private fun record(name:String,extra:JSONObject=JSONObject()) { tests.put(extra.put("name",name).put("passed",true)) }
    private fun publish(stage:String,passed:Boolean=false,error:String?=null) {
        report.writeText(JSONObject().put("stage",stage).put("passed",passed).put("error",error?:JSONObject.NULL)
            .put("worker_stalled_until_ms",vision.inspect().getLong("test_stall_until_ms"))
            .put("tests",tests).put("images_saved",false).put("images_sent",false).toString())
    }
    private fun fail() { if (!ended) { ended=true;vision.stopCamera(owner,session);publish("complete",error="Local camera verification failed") } }
    fun start() {
        check(BuildConfig.DEBUG);report.delete();publish("encoding")
        Thread {
            try {
                // Public synthetic 64x48 I420: dark top, bright bottom. Decoded
                // endpoint pixels verify all four clockwise rotations.
                val w=64;val h=48;val data=ByteArray(w*h*3/2) { 128.toByte() }
                for (y in 0 until h) for (x in 0 until w) data[y*w+x]=(if (y<h/2) 40 else 210).toByte()
                for (rotation in listOf(0,90,180,270)) {
                    val bytes=NativeVision.encodeCameraImage(data,w,h,rotation)
                    val image=requireNotNull(BitmapFactory.decodeByteArray(bytes,0,bytes.size))
                    check(image.width==if (rotation%180==0) w else h);check(image.height==if (rotation%180==0) h else w)
                    val first=when (rotation) { 0->image.getPixel(w/2,8);90->image.getPixel(8,w/2);180->image.getPixel(w/2,8);else->image.getPixel(8,w/2) } and 255
                    check(if (rotation in listOf(0,270)) first<70 else first>180)
                    image.recycle();bytes.fill(0)
                }
                var rejected=false;try { NativeVision.encodeCameraImage(data,w,h,45) } catch (_:IllegalArgumentException) { rejected=true };check(rejected)
                rejected=false;try { NativeVision.encodeCameraImage(ByteArray(1),w,h,0) } catch (_:IllegalArgumentException) { rejected=true };check(rejected)
                data.fill(0)
                main.post { record("public I420 JPEG dimensions rotation pixels and invalid bounds");open("rear",1) }
            } catch (_:Exception) { main.post { fail() } }
        }.start()
        main.postDelayed({ if (!ended) fail() },30000)
    }
    private fun capture() {
        expected=UUID.randomUUID().toString();requested=SystemClock.uptimeMillis()/1000.0
        check(vision.captureCamera(owner,session,expected))
    }
    private fun open(facing:String,generation:Long) {
        if (ended) return
        try {
            check(vision.startCamera(owner,session,generation,facing) { event ->
                if (ended) { event.image?.clear();return@startCamera }
                try {
                    when (event.state) {
                        "error" -> if (phase!=3||event.reason!="Camera foreground lease expired") fail()
                        "ready" -> { record("$facing camera ready");capture() }
                        "frame" -> {
                            val image=requireNotNull(event.image)
                            try {
                                check(image.session==session&&image.generation==generation&&image.id==expected&&image.facing==facing)
                                check(image.elapsedAt>=requested&&image.elapsedAt>previousAt&&SystemClock.uptimeMillis()/1000.0-image.elapsedAt<5)
                                check(image.jpeg.size in 1..512*1024&&image.width in 16..1024&&image.height in 16..1024)
                                check(image.jpeg[0]==0xff.toByte()&&image.jpeg[1]==0xd8.toByte())
                                previousAt=image.elapsedAt
                                record("fresh $facing JPEG",JSONObject().put("width",image.width).put("height",image.height).put("bytes",image.jpeg.size))
                            } finally { image.clear() }
                            when (phase++) {
                                0 -> main.postDelayed({ try { capture() } catch (_:Exception) { fail() } },150)
                                1 -> open("front",2)
                                2 -> {
                                    vision.testStallCameraWorker(2000)
                                    main.postDelayed({
                                        try { if (!ended) { check(!vision.inspect().getBoolean("lease_camera_open"));check(vision.inspect().getLong("test_stall_until_ms")>SystemClock.elapsedRealtime());record("independent guard revokes camera and requests closure during worker stall");publish("lease-expired") } }
                                        catch (_:Exception) { fail() }
                                    },900)
                                    main.postDelayed({ if (!ended) open("rear",3) },2300)
                                }
                                else -> { vision.stopCamera(owner,session);ended=true;publish("complete",true) }
                            }
                        }
                    }
                } catch (_:Exception) { event.image?.clear();fail() }
            })
        } catch (_:Exception) { fail() }
    }
}
