package org.pipcompanion.android

import android.Manifest
import android.app.Application
import android.content.pm.PackageManager
import android.graphics.ImageFormat
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CaptureRequest
import android.media.Image
import android.media.ImageReader
import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import android.os.Looper
import android.view.Surface
import android.graphics.BitmapFactory
import android.graphics.Bitmap
import android.graphics.SurfaceTexture
import org.json.JSONObject
import java.security.MessageDigest
import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.io.File

// Application owns the sole camera adapter for passive and explicit capture.
// Capture/inference stay off main. Two ImageReader buffers,
// one newest input and one newest result bound all queues; no image is saved.
internal class VisionInput(private val app:Application) {
    private data class Explicit(val session:String,val generation:Long,val facing:String,val preview:Surface?,val callback:(CameraEvent)->Unit)
    private data class Config(val owner:String="",val active:Boolean=false,val generation:Long=0,val revision:Long=0,
        val started:Double=0.0,val interaction:Double=0.0,val rotation:Int=0,val foreground:Boolean=false,val renewed:Long=0,val explicit:Explicit?=null)
    private data class Snapshot(val config:Config,val id:String,@Volatile var requested:Double)
    private data class Frame(val config:Config,val at:Double,val bytes:ByteArray,val width:Int,val height:Int,val rotation:Int)
    private val cameraThread=HandlerThread("Pip camera").apply { start() }
    private val inferenceThread=HandlerThread("Pip local vision").apply { start() }
    private val cameraWorker=Handler(cameraThread.looper)
    private val inference=Handler(inferenceThread.looper)
    private val encoding=Handler(HandlerThread("Pip camera image").apply { start() }.looper)
    private val guard=Handler(HandlerThread("Pip camera lease").apply { start() }.looper)
    private val main=Handler(Looper.getMainLooper())
    private val watched=AtomicBoolean(false)
    private val watchSerial=AtomicLong(0)
    private val cameraBeat=AtomicLong(0)
    private val lastRevocation=AtomicReference("{}")
    private val leasedDevice=AtomicReference<Pair<Long,CameraDevice>?>(null)
    private val snapshot=AtomicReference<Snapshot?>(null)
    private val encodingBusy=AtomicBoolean(false)
    private val previewBusy=AtomicBoolean(false)
    private val previewDecoded=AtomicLong(0)
    private val previewDiscarded=AtomicLong(0)
    private val previewDelay=AtomicLong(0)
    private val previewElapsed=AtomicLong(0)
    private val previewDiscard=AtomicReference("")
    private val failNextEncode=AtomicBoolean(false)
    private val testEncodeUntil=AtomicLong(0)
    private val testEncodeFailures=AtomicLong(0)
    private var snapshots=0L
    private val testStallUntil=AtomicLong(0)
    private val config=AtomicReference(Config())
    private val input=AtomicReference<Frame?>(null)
    private val output=AtomicReference<String?>(null)
    private val scheduled=AtomicBoolean(false)
    private val cameraReport=AtomicReference("{}")
    private val inferenceReport=AtomicReference("{}")
    private val manager=app.getSystemService(CameraManager::class.java)
    private var device:CameraDevice?=null
    private var opening=false
    private var waitingForClose=false
    private var reopen:Config?=null
    private var capture:CameraCaptureSession?=null
    private var focusRequest:CaptureRequest?=null
    private var reader:ImageReader?=null
    private var cameraGeneration=-1L
    private var detector=0L
    @Volatile private var detectorFailed=false
    private val detectorFailures=AtomicLong(0)
    private val lastDetectorFailure=AtomicReference("{}")
    private class DetectorFault(val kind:String) {
        val claimed=AtomicBoolean(false)
        val release=CountDownLatch(1)
    }
    private val detectorFault=AtomicReference<DetectorFault?>(null)
    private val detectorFaultReport=AtomicReference("{}")
    private val unavailableGeneration=AtomicLong(-1)
    private var nextSample=0.0
    private var frames=0L
    private var dropped=0L
    private var inferences=0L
    private val captureStarts=linkedMapOf<Long,Double>()
    val handle:Long=NativeVision.createBody(UUID.randomUUID().toString(),false) // main only
    private var context=JSONObject()
    private fun now()=SystemClock.uptimeMillis()/1000.0
    fun permission()=app.checkSelfPermission(Manifest.permission.CAMERA)==PackageManager.PERMISSION_GRANTED
    fun owns(owner:String)=config.get().owner==owner
    fun attach(owner:String) {
        val next=Config(owner=owner,generation=config.get().generation+1,started=now())
        config.set(next);input.set(null);output.set(null);cameraWorker.post { apply(next) }
    }
    fun configure(owner:String,foreground:Boolean,enabled:Boolean,busy:Boolean,revision:Long,interactionAt:Double,rotation:Int) {
        if (!owns(owner)) return
        val previous=config.get();val time=SystemClock.elapsedRealtime()
        val expired=previous.active&&(time-previous.renewed !in 0..500||unavailableGeneration.get()==previous.generation)
        val explicit=previous.explicit?.takeIf { foreground&&permission()&&!expired }
        val active=foreground&&permission()&&(explicit!=null||enabled&&!busy&&!detectorFailed)
        val changed=previous.owner!=owner||previous.active!=active||previous.rotation!=rotation||previous.explicit!==explicit||expired
        val next=Config(owner,active,previous.generation+(if (changed) 1 else 0),revision,
            if (changed) now() else previous.started,interactionAt,rotation,foreground,time,explicit)
        config.set(next)
        if (previous.explicit!=null&&explicit==null) main.post {
            previous.explicit.callback(CameraEvent("error",reason=if (expired) "Camera foreground lease expired" else "Camera session ended"))
        }
        context=JSONObject().put("owner",owner).put("generation",next.generation).put("revision",revision)
            .put("started_at",next.started).put("interaction_at",interactionAt).put("foreground",foreground)
            .put("enabled",enabled&&permission()&&active&&explicit==null).put("busy",busy||explicit!=null)
        if (changed||previous.revision!=revision) { input.set(null);output.set(null) }
        if (changed) cameraWorker.post { apply(next) }
        if (active) watch()
    }
    fun startCamera(owner:String,session:String,generation:Long,facing:String,preview:Surface?=null,callback:(CameraEvent)->Unit):Boolean {
        check(Looper.myLooper()==Looper.getMainLooper())
        require(session.length in 1..64&&generation in 0..1000000&&facing in listOf("rear","front"))
        val old=config.get();val time=SystemClock.elapsedRealtime()
        if (old.owner!=owner||!old.foreground||time-old.renewed !in 0..500||!permission()) return false
        val spec=Explicit(session,generation,facing,preview,callback)
        val next=old.copy(active=true,generation=old.generation+1,started=now(),explicit=spec,renewed=time)
        config.set(next);snapshot.set(null);input.set(null);output.set(null)
        cameraWorker.post { apply(next) };watch();return true
    }
    fun stopCamera(owner:String,session:String) {
        check(Looper.myLooper()==Looper.getMainLooper());val old=config.get()
        if (old.owner!=owner||old.explicit?.session!=session) return
        val next=old.copy(active=false,generation=old.generation+1,explicit=null)
        config.set(next);snapshot.set(null);input.set(null);output.set(null);cameraWorker.post { apply(next) }
    }
    fun captureCamera(owner:String,session:String,id:String):Boolean {
        check(Looper.myLooper()==Looper.getMainLooper());require(id.length in 1..64)
        val c=config.get();if (c.owner!=owner||c.explicit?.session!=session||!current(c)||encodingBusy.get()) return false
        val pending=Snapshot(c,id,Double.POSITIVE_INFINITY);if (!snapshot.compareAndSet(null,pending)) return false
        cameraWorker.post {
            if (!current(c)||snapshot.get()!==pending) return@post
            val focus=focusRequest
            pending.requested=now()+(if (focus==null) .15 else .8)
            if (focus!=null) try { capture?.capture(focus,null,cameraWorker) } catch (_:Exception) {
                if (snapshot.compareAndSet(pending,null)) cameraEvent(c,CameraEvent("error",reason="Camera focus unavailable",captureId=id))
            }
        }
        cameraWorker.postDelayed({ if (snapshot.compareAndSet(pending,null)) cameraEvent(c,CameraEvent("error",reason="The image took too long",captureId=id)) },5000)
        return true
    }
    fun cancelCameraCapture(owner:String,session:String,id:String) {
        check(Looper.myLooper()==Looper.getMainLooper())
        snapshot.get()?.takeIf { it.config.owner==owner&&it.config.explicit?.session==session&&it.id==id }
            ?.let { snapshot.compareAndSet(it,null) }
    }
    fun previewInfo(owner:String,facing:String,callback:(JSONObject?)->Unit) {
        check(Looper.myLooper()==Looper.getMainLooper());require(facing in listOf("rear","front"))
        cameraWorker.post {
            val value=try {
                val front=facing=="front"
                val id=manager.cameraIdList.firstOrNull { manager.getCameraCharacteristics(it)[CameraCharacteristics.LENS_FACING]==if (front) CameraCharacteristics.LENS_FACING_FRONT else CameraCharacteristics.LENS_FACING_BACK }
                val info=manager.getCameraCharacteristics(requireNotNull(id))
                val size=info[CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP]?.getOutputSizes(SurfaceTexture::class.java)
                    ?.filter { it.width<=1920&&it.height<=1080 }
                    ?.minByOrNull { kotlin.math.abs(it.width*it.height-640*480) }?:error("No preview size")
                JSONObject().put("width",size.width).put("height",size.height)
                    .put("rotation",((info[CameraCharacteristics.SENSOR_ORIENTATION]?:0)+(if (front) config.get().rotation else -config.get().rotation)+360)%360).put("front",front)
            } catch (_:Exception) { null }
            main.post { if (config.get().owner==owner) callback(value) }
        }
    }
    // Borrow the selected RAM JPEG, copy before its owner can discard it, and
    // decode only on the existing image worker. One result may await main; no
    // queue of full-resolution UI bitmaps and no additional camera owner.
    fun decodeCameraPreview(owner:String,image:CameraImage,callback:(Bitmap?)->Unit):Boolean {
        check(Looper.myLooper()==Looper.getMainLooper())
        val c=config.get();val explicit=c.explicit
        if (!current(c)||c.owner!=owner||explicit==null||explicit.session!=image.session||explicit.generation!=image.generation||
            image.jpeg.size !in 1..512*1024||image.width !in 16..1024||image.height !in 16..1024||!previewBusy.compareAndSet(false,true)) return false
        val bytes=image.jpeg.copyOf();val started=SystemClock.elapsedRealtime();val deadline=started+1000
        val defer=if (BuildConfig.DEBUG) previewDelay.getAndSet(0) else 0
        encoding.post {
            var bitmap:Bitmap?=null
            try {
                if (current(c)&&SystemClock.elapsedRealtime()<deadline) {
                    val decoded=BitmapFactory.decodeByteArray(bytes,0,bytes.size,BitmapFactory.Options().apply { inPreferredConfig=Bitmap.Config.ARGB_8888 })
                    if (decoded!=null&&decoded.width==image.width&&decoded.height==image.height) { bitmap=decoded;previewDecoded.incrementAndGet() } else decoded?.recycle()
                }
            } catch (_:RuntimeException) { bitmap?.recycle();bitmap=null }
            catch (_:OutOfMemoryError) { bitmap?.recycle();bitmap=null }
            finally { bytes.fill(0) }
            val result=bitmap
            main.postDelayed({
                previewBusy.set(false)
                previewElapsed.set(SystemClock.elapsedRealtime()-started)
                if (current(c)&&SystemClock.elapsedRealtime()<deadline) callback(result)
                else {
                    previewDiscarded.incrementAndGet()
                    previewDiscard.set(if (config.get().generation!=c.generation) "generation" else if (!current(c)) "lease" else "deadline")
                    result?.recycle();callback(null)
                }
            },defer)
        }
        return true
    }
    fun testDeferPreview() { check(BuildConfig.DEBUG);previewDelay.set(600) }
    fun testFailNextCapture() { check(BuildConfig.DEBUG);failNextEncode.set(true) }
    fun controls(vocalEnabled:Boolean):String=JSONObject(context.toString()).put("vocal_enabled",vocalEnabled).toString()
    fun drain():String=output.getAndSet(null) ?: "null"
    fun inspect():JSONObject=JSONObject(cameraReport.get()).put("inference",JSONObject(inferenceReport.get()))
        .put("requested",config.get().active).put("generation",config.get().generation).put("permission",permission())
        .put("explicit",config.get().explicit!=null).put("snapshots",snapshots).put("encoding",encodingBusy.get())
        .put("lease_camera_open",leasedDevice.get()!=null)
        .put("test_stall_until_ms",testStallUntil.get())
        .put("last_lease_revocation",JSONObject(lastRevocation.get()))
        .put("preview_busy",previewBusy.get()).put("preview_decoded",previewDecoded.get()).put("preview_discarded",previewDiscarded.get())
        .put("last_preview_elapsed_ms",previewElapsed.get()).put("last_preview_discard",previewDiscard.get())
        .put("test_encode_until_ms",testEncodeUntil.get()).put("test_encode_failures",testEncodeFailures.get())
        .put("detector_failed",detectorFailed).put("detector_failures",detectorFailures.get())
        .put("last_detector_failure",JSONObject(lastDetectorFailure.get())).put("unavailable_generation",unavailableGeneration.get())
        .put("test_detector_fault",JSONObject(detectorFaultReport.get()))
        .put("body",JSONObject(NativeVision.inspectBody(handle))).put("frames_retained",false).put("external_inference",false)
    private fun current(c:Config):Boolean { val n=config.get();return n.active&&n.generation==c.generation&&n.owner==c.owner&&unavailableGeneration.get()!=c.generation&&SystemClock.elapsedRealtime()-n.renewed in 0..500 }
    private fun cameraEvent(c:Config,event:CameraEvent) {
        main.post {
            if (config.get().generation==c.generation&&config.get().explicit===c.explicit&&c.explicit!=null&&
                (event.state=="error"||current(c))) c.explicit.callback(event)
            else event.image?.clear()
        }
    }
    private fun watch() {
        if (!watched.compareAndSet(false,true)) return
        val serial=watchSerial.incrementAndGet()
        cameraBeat.set(SystemClock.elapsedRealtime())
        cameraWorker.post(object:Runnable {
            override fun run() { if (watched.get()&&watchSerial.get()==serial) { cameraBeat.set(SystemClock.elapsedRealtime());cameraWorker.postDelayed(this,100) } }
        })
        guard.post(object:Runnable {
            override fun run() {
                val c=config.get()
                val sample=CameraLeaseSample.read(c.renewed,{ cameraBeat.get() },{ SystemClock.elapsedRealtime() })
                val time=sample.at;val expired=sample.expired
                leasedDevice.get()?.takeIf { it.first<=c.generation&&(!c.active||it.first!=c.generation||expired) }?.let {
                    if (leasedDevice.compareAndSet(it,null)) runCatching { it.second.close() }
                }
                if (c.active) {
                    if (expired) {
                        if (unavailableGeneration.getAndUpdate { maxOf(it,c.generation) }<c.generation) {
                            lastRevocation.set(JSONObject().put("generation",c.generation).put("at_ms",time)
                                .put("foreground_age_ms",sample.foregroundAge).put("camera_worker_age_ms",sample.workerAge).toString())
                            leasedDevice.get()?.takeIf { it.first==c.generation }?.let {
                                if (leasedDevice.compareAndSet(it,null)) runCatching { it.second.close() }
                            }
                            snapshot.get()?.takeIf { it.config.generation==c.generation }?.let { snapshot.compareAndSet(it,null) }
                            input.get()?.takeIf { it.config.generation==c.generation }?.let { input.compareAndSet(it,null) }
                            output.get()?.takeIf { JSONObject(it).optLong("generation",-1)==c.generation }?.let { output.compareAndSet(it,null) }
                            cameraEvent(c,CameraEvent("error",reason="Camera foreground lease expired"))
                            cameraWorker.post { if (cameraGeneration==c.generation) { closeCamera();status(false,"Camera lease expired") } }
                        }
                    }
                    guard.postDelayed(this,25)
                } else { watched.set(false);if (config.get().active) watch() }
            }
        })
    }
    private fun closeCamera() {
        leasedDevice.set(null)
        focusRequest=null
        capture?.close();capture=null
        device?.let { if (!waitingForClose) { waitingForClose=true;it.close() } };device=null
        reader?.close();reader=null;captureStarts.clear()
    }
    private fun status(open:Boolean,reason:String,extra:JSONObject=JSONObject()) {
        extra.put("camera_open",open).put("reason",reason).put("sampled_frames",frames).put("discarded_frames",dropped)
        cameraReport.set(extra.toString())
    }
    private fun apply(c:Config) {
        if (config.get().generation!=c.generation) return
        // CameraDevice.close is asynchronous. Coalesce to the newest request
        // and wait for onClosed before opening either camera again.
        if (opening||waitingForClose||device!=null) { reopen=c;if (device!=null) closeCamera();return }
        reopen=null
        closeCamera();cameraGeneration=c.generation;nextSample=0.0
        if (!c.active) { status(false,"Off");return }
        if (detectorFailed&&c.explicit==null) { status(false,"Local detector unavailable");return }
        try {
            val front=c.explicit?.facing!="rear"
            val id=manager.cameraIdList.firstOrNull { manager.getCameraCharacteristics(it)[CameraCharacteristics.LENS_FACING]==if (front) CameraCharacteristics.LENS_FACING_FRONT else CameraCharacteristics.LENS_FACING_BACK }
            if (id==null) { status(false,"Camera not available");cameraEvent(c,CameraEvent("error",reason="Camera not available"));return }
            val info=manager.getCameraCharacteristics(id)
            val size=info[CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP]?.getOutputSizes(ImageFormat.YUV_420_888)
                ?.filter { it.width in 160..(if (c.explicit==null) 640 else 1024) && it.height in 120..(if (c.explicit==null) 640 else 1024) && it.width%2==0 && it.height%2==0 }
                ?.minWithOrNull(compareBy({ kotlin.math.abs(it.width*it.height-(if (c.explicit==null) 320*240 else 1024*768)) },{ kotlin.math.abs(it.width.toDouble()/it.height-4.0/3) }))
            if (size==null) { status(false,"Bounded camera stream not available");cameraEvent(c,CameraEvent("error",reason="Bounded camera stream not available"));return }
            val rotation=((info[CameraCharacteristics.SENSOR_ORIENTATION] ?: 0)+(if (front) c.rotation else -c.rotation)+360)%360
            val realtime=info[CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE]==CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE_REALTIME
            val metadata=JSONObject().put("camera_id",id).put("facing",if (front) "front" else "rear").put("width",size.width).put("height",size.height)
                .put("rotation",rotation).put("mirrored",front&&c.explicit==null).put("realtime_timestamps",realtime)
            val images=ImageReader.newInstance(size.width,size.height,ImageFormat.YUV_420_888,2);reader=images
            images.setOnImageAvailableListener({ source ->
                try { source.acquireLatestImage()?.use { image ->
                    val n=config.get();if (!current(c)) return@use
                    val received=now()
                    val pending=snapshot.get()
                    if (c.explicit!=null&&pending==null) return@use
                    if (c.explicit==null&&received<nextSample) return@use
                    nextSample=received+.5
                    val at=if (realtime) received-(SystemClock.elapsedRealtimeNanos()-image.timestamp)/1e9 else captureStarts[image.timestamp]
                    if (at==null||at<n.started||(c.explicit==null&&at<n.interaction)||received-at !in 0.0..1.0||pending!=null&&at<pending.requested) { dropped++;return@use }
                    val bytes=pack(image);frames++
                    if (c.explicit!=null&&pending!=null) {
                        if (snapshot.compareAndSet(pending,null)) encode(pending,at,bytes,image.width,image.height,rotation) else bytes.fill(0)
                    } else { input.getAndSet(Frame(n,at,bytes,image.width,image.height,rotation))?.bytes?.fill(0);schedule() }
                    status(true,if (c.explicit==null) "Local front camera" else "Explicit camera",JSONObject(metadata.toString()))
                } } catch (_:Exception) { dropped++;status(current(c),"Camera frame unavailable",JSONObject(metadata.toString())) }
            },cameraWorker)
            if (app.checkSelfPermission(Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED) { closeCamera();status(false,"Camera permission needed");return }
            opening=true
            manager.openCamera(id,object:CameraDevice.StateCallback() {
                override fun onOpened(camera:CameraDevice) {
                    opening=false;device=camera
                    if (!current(c)) { closeCamera();return };leasedDevice.set(c.generation to camera)
                    if (!current(c)) { closeCamera();return }
                    val surfaces=listOfNotNull(images.surface,c.explicit?.preview)
                    try { camera.createCaptureSession(surfaces,object:CameraCaptureSession.StateCallback() {
                        override fun onConfigured(session:CameraCaptureSession) {
                            if (!current(c)) { session.close();return };capture=session
                            try {
                                val request=camera.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW).apply {
                                    addTarget(images.surface)
                                    val modes=info[CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES]?:intArrayOf()
                                    set(CaptureRequest.CONTROL_AF_MODE,when {
                                        modes.contains(CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE)->CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_PICTURE
                                        modes.contains(CaptureRequest.CONTROL_AF_MODE_AUTO)->CaptureRequest.CONTROL_AF_MODE_AUTO
                                        else->CaptureRequest.CONTROL_AF_MODE_OFF
                                    })
                                    c.explicit?.preview?.let { addTarget(it) }
                                    set(CaptureRequest.FLASH_MODE,CaptureRequest.FLASH_MODE_OFF)
                                    info[CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES]?.filter { it.upper<=30 }
                                        ?.let { ranges -> if (c.explicit==null) ranges.minWithOrNull(compareBy({ it.upper },{ it.lower })) else ranges.maxWithOrNull(compareBy({ it.upper },{ it.lower })) }
                                        ?.let { set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE,it) }
                                }.build()
                                focusRequest=if (c.explicit!=null&&request[CaptureRequest.CONTROL_AF_MODE]==CaptureRequest.CONTROL_AF_MODE_AUTO)
                                    camera.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW).apply {
                                        addTarget(images.surface);c.explicit.preview?.let { addTarget(it) }
                                        set(CaptureRequest.CONTROL_AF_MODE,CaptureRequest.CONTROL_AF_MODE_AUTO)
                                        set(CaptureRequest.CONTROL_AF_TRIGGER,CaptureRequest.CONTROL_AF_TRIGGER_START)
                                        set(CaptureRequest.FLASH_MODE,CaptureRequest.FLASH_MODE_OFF)
                                    }.build() else null
                                session.setRepeatingRequest(request,object:CameraCaptureSession.CaptureCallback() {
                                    override fun onCaptureStarted(s:CameraCaptureSession,r:CaptureRequest,timestamp:Long,frameNumber:Long) {
                                        if (!current(c)||realtime) return
                                        captureStarts[timestamp]=now();while (captureStarts.size>8) captureStarts.remove(captureStarts.keys.first())
                                    }
                                },cameraWorker)
                                status(true,if (c.explicit==null) "Local front camera" else "Explicit camera",JSONObject(metadata.toString()))
                                if (c.explicit!=null) cameraEvent(c,CameraEvent("ready"))
                            } catch (_:Exception) { failed("Camera stream unavailable") }
                        }
                        override fun onConfigureFailed(session:CameraCaptureSession) { session.close();if (current(c)) failed("Camera stream unavailable") }
                    },cameraWorker) } catch (_:Exception) { failed("Camera stream unavailable") }
                }
                override fun onDisconnected(camera:CameraDevice) { opening=false;device=camera;closeCamera();if (cameraGeneration==c.generation) failed("Camera disconnected") }
                override fun onError(camera:CameraDevice,error:Int) { opening=false;device=camera;closeCamera();if (cameraGeneration==c.generation) failed("Camera unavailable") }
                override fun onClosed(camera:CameraDevice) {
                    waitingForClose=false;if (device===camera) device=null
                    leasedDevice.get()?.takeIf { it.second===camera }?.let { leasedDevice.compareAndSet(it,null) }
                    reopen?.let { apply(it) }
                }
                private fun failed(reason:String) { if (cameraGeneration==c.generation) { closeCamera();input.set(null);output.set(null);status(false,reason,JSONObject(metadata.toString()));cameraEvent(c,CameraEvent("error",reason=reason)) } }
            },cameraWorker)
            status(false,"Opening local front camera",metadata)
            if (c.explicit!=null) cameraWorker.postDelayed({
                if (current(c)&&capture==null) {
                    closeCamera();unavailableGeneration.updateAndGet { maxOf(it,c.generation) };status(false,"Camera opening timed out")
                    cameraEvent(c,CameraEvent("error",reason="Camera opening timed out"))
                }
            },8000)
        } catch (_:Exception) { opening=false;closeCamera();status(false,"Camera not available");cameraEvent(c,CameraEvent("error",reason="Camera not available")) }
    }
    private fun pack(image:Image):ByteArray {
        val w=image.width;val h=image.height
        val limit=if (config.get().explicit==null) 640 else 1024
        require(w in 16..limit&&h in 16..limit&&w%2==0&&h%2==0&&image.cropRect.left==0&&image.cropRect.top==0&&image.cropRect.width()==w&&image.cropRect.height()==h)
        val bytes=ByteArray(w*h*3/2);var offset=0
        for ((index,plane) in image.planes.withIndex()) {
            val width=if (index==0) w else w/2;val height=if (index==0) h else h/2;val buffer=plane.buffer.duplicate();val start=buffer.position()
            for (y in 0 until height) for (x in 0 until width) bytes[offset++]=buffer.get(start+y*plane.rowStride+x*plane.pixelStride)
        };return bytes
    }
    private fun encode(pending:Snapshot,at:Double,bytes:ByteArray,width:Int,height:Int,rotation:Int) {
        if (!encodingBusy.compareAndSet(false,true)) { bytes.fill(0);return }
        encoding.post {
            var jpeg:ByteArray?=null
            try {
                if (!current(pending.config)) return@post
                if (BuildConfig.DEBUG&&failNextEncode.getAndSet(false)) {
                    testEncodeUntil.set(SystemClock.uptimeMillis()+1500)
                    try { SystemClock.sleep(1500);testEncodeFailures.incrementAndGet();error("Injected capture encoding failure") }
                    finally { testEncodeUntil.set(0) }
                }
                jpeg=NativeVision.encodeCameraImage(bytes,width,height,rotation)
                val bounds=BitmapFactory.Options().apply { inJustDecodeBounds=true }
                BitmapFactory.decodeByteArray(jpeg,0,jpeg.size,bounds)
                check(jpeg.size in 1..512*1024&&bounds.outWidth in 16..1024&&bounds.outHeight in 16..1024)
                val c=pending.config;val explicit=requireNotNull(c.explicit)
                val image=CameraImage(explicit.session,explicit.generation,pending.id,explicit.facing,
                    CharacterSession.wallSeconds()-(now()-at),at,jpeg,bounds.outWidth,bounds.outHeight)
                if (current(c)&&now()-at<=5) { main.post { snapshots++ };cameraEvent(c,CameraEvent("frame",image,captureId=pending.id));jpeg=null }
            } catch (_:Exception) { cameraEvent(pending.config,CameraEvent("error",reason="The image was unavailable",captureId=pending.id)) }
            finally { bytes.fill(0);jpeg?.fill(0);encodingBusy.set(false) }
        }
    }
    fun testStallCameraWorker(milliseconds:Long) {
        check(BuildConfig.DEBUG&&milliseconds in 1..2000)
        cameraWorker.post {
            testStallUntil.set(SystemClock.elapsedRealtime()+milliseconds)
            try { SystemClock.sleep(milliseconds) } finally { testStallUntil.set(0) }
        }
    }
    private fun loadDetector(source:Config?=null) {
        if (detector!=0L||detectorFailed) return
        try {
            val manifest=JSONObject(app.assets.open("vision/manifest.json").bufferedReader().use { it.readText() }).getJSONArray("models")
            val data=mutableMapOf<String,ByteArray>()
            for (i in 0 until manifest.length()) {
                val item=manifest.getJSONObject(i);val name=item.getString("name")
                require(name in listOf("face_detection_yunet_2023mar.onnx","palm_detection_mediapipe_2023feb.onnx"))
                val bytes=app.assets.open("vision/$name").use { it.readBytes() }
                require(bytes.size==item.getInt("bytes") && MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it.toInt() and 255) }==item.getString("sha256"))
                data[name]=bytes
            }
            detector=NativeVision.createDetector(data.getValue("face_detection_yunet_2023mar.onnx"),data.getValue("palm_detection_mediapipe_2023feb.onnx"))
            check(detector!=0L)
            if (source!=null) testDetectorFault("load",source)
        } catch (error:Exception) {
            detectorFailed=true;inferenceReport.set(JSONObject().put("available",false).put("reason","Local detector unavailable").toString())
            throw error // The caller retains the generation that actually failed.
        }
    }
    private fun stopUnavailable(source:Config) {
        if (source.explicit!=null) return
        unavailableGeneration.updateAndGet { maxOf(it,source.generation) }
        input.get()?.takeIf { it.config.owner==source.owner&&it.config.generation==source.generation }
            ?.let { if (input.compareAndSet(it,null)) it.bytes.fill(0) }
        output.get()?.takeIf { JSONObject(it).optLong("generation",-1)==source.generation }
            ?.let { output.compareAndSet(it,null) }
        cameraWorker.post {
            val current=config.get()
            if (current.owner==source.owner&&current.generation==source.generation&&current.explicit==null&&cameraGeneration==source.generation) {
                closeCamera();status(false,"Local detector unavailable")
            }
        }
    }
    private fun schedule() {
        if (!scheduled.compareAndSet(false,true)) return
        inference.post {
            val frame=input.getAndSet(null)
            try {
                if (frame!=null&&current(frame.config)&&config.get().revision==frame.config.revision&&now()-frame.at<=1) {
                    loadDetector(frame.config)
                    if (detector!=0L && current(frame.config)) {
                        val start=now();val result=JSONObject(NativeVision.detect(detector,frame.bytes,frame.width,frame.height,frame.rotation,true))
                        testDetectorFault("detect",frame.config)
                        val end=now();val c=config.get()
                        if (current(frame.config)&&c.revision==frame.config.revision&&frame.at>=c.interaction&&end-frame.at<=1) {
                            inferences++;result.put("at",frame.at).put("available",true).put("simulated",false).put("owner",c.owner)
                                .put("generation",c.generation).put("revision",c.revision).put("detected_at",end)
                            output.set(result.toString())
                            val targets=result.getJSONArray("targets");var faces=0;var hands=0
                            for (i in 0 until targets.length()) if (targets.getJSONObject(i).getString("kind")=="face") faces++ else hands++
                            inferenceReport.set(JSONObject().put("available",true).put("frames",inferences).put("faces",faces).put("hands",hands)
                                .put("generation",c.generation)
                                .put("last_frame_at",frame.at).put("inference_ms",(end-start)*1000).put("capture_to_detect_ms",(end-frame.at)*1000).toString())
                        }
                    }
                }
            } catch (_:Exception) { detectorFailed=true;if (detector!=0L) NativeVision.destroyDetector(detector);detector=0L
                inferenceReport.set(JSONObject().put("available",false).put("reason","Local detector failed").toString())
                if (frame!=null) {
                    detectorFailures.incrementAndGet();stopUnavailable(frame.config)
                    val current=config.get()
                    lastDetectorFailure.set(JSONObject().put("generation",frame.config.generation).put("current_generation",current.generation)
                        .put("current_explicit",current.explicit!=null).put("at_ms",SystemClock.elapsedRealtime()).toString())
                    if (BuildConfig.DEBUG&&JSONObject(detectorFaultReport.get()).optString("stage")=="held") {
                        detectorFaultReport.set(JSONObject(detectorFaultReport.get()).put("stage","failed")
                            .put("current_generation",current.generation).put("current_explicit",current.explicit!=null).toString())
                    }
                }
            } finally { frame?.bytes?.fill(0);scheduled.set(false);if (input.get()!=null) schedule() }
        }
    }
    // Debug plans are fixed, private cache inputs consumed before capture starts;
    // an exported Activity intent cannot arm a production-frame failure.
    fun testConsumeDetectorFaultPlan() {
        check(BuildConfig.DEBUG)
        val file=File(app.cacheDir,"vision-fault-plan.txt")
        if (!file.exists()) return
        val kind=try { if (file.length() in 1..16) file.readText().trim() else "" } catch (_:Exception) { "" } finally { file.delete() }
        if (kind in setOf("load","detect")) detectorFault.compareAndSet(null,DetectorFault(kind))
    }
    fun testReleaseDetectorFault() { check(BuildConfig.DEBUG);detectorFault.get()?.release?.countDown() }
    private fun testDetectorFault(kind:String,source:Config) {
        if (!BuildConfig.DEBUG) return
        val fault=detectorFault.get()?:return
        if (fault.kind!=kind||!fault.claimed.compareAndSet(false,true)) return
        detectorFaultReport.set(JSONObject().put("stage","held").put("kind",kind).put("generation",source.generation)
            .put("production_frame",source.active&&source.explicit==null).put("native_ready",detector!=0L)
            .put("injected",true).toString())
        val released=try { fault.release.await(15,TimeUnit.SECONDS) } finally { detectorFault.compareAndSet(fault,null) }
        detectorFaultReport.set(JSONObject(detectorFaultReport.get()).put("released_by_test",released).toString())
        error("Injected local detector failure")
    }
    // Debug-only isolated public fixtures exercise the exact production detector.
    // Results never enter VisualBody, arrival policy, or character learning.
    fun proveFixtures() {
        check(BuildConfig.DEBUG)
        val destination=File(app.filesDir,"vision-fixture-report.json");destination.delete()
        inference.post {
            val report=JSONObject().put("passed",false).put("simulated",true).put("production_input",false)
            try {
                check(!config.get().active);loadDetector();check(detector!=0L)
                val tests=org.json.JSONArray()
                for ((name,kind) in listOf("face.jpg" to "face","palm.jpg" to "hand","face.i420" to "face","palm.i420" to "hand")) {
                    val file=File(app.cacheDir,"vision-fixtures/$name");require(file.length() in 1..(640*640*3/2))
                    val bytes=file.readBytes();val timings=mutableListOf<Double>();var all=true;var faces=0;var hands=0;var confidence=0.0
                    var lastTargets=org.json.JSONArray()
                    repeat(4) {
                        val start=now();val targets=JSONObject(NativeVision.detect(detector,bytes,320,240,0,false,name.endsWith(".jpg"))).getJSONArray("targets")
                        lastTargets=targets
                        timings.add((now()-start)*1000);var found=false;faces=0;hands=0
                        for (i in 0 until targets.length()) {
                            val target=targets.getJSONObject(i);val k=target.getString("kind")
                            if (k=="face") faces++ else hands++
                            if (k==kind) { found=true;confidence=maxOf(confidence,target.getDouble("confidence")) }
                        };all=all&&found
                    }
                    tests.put(JSONObject().put("fixture",name).put("expected",kind).put("passed",all).put("faces",faces).put("hands",hands)
                        .put("max_confidence",confidence).put("first_ms",timings.first()).put("warm_mean_ms",timings.drop(1).average()).put("iterations",4)
                        .put("targets",lastTargets)) // public fixtures only; never physical camera results
                }
                report.put("tests",tests).put("passed",(0 until tests.length()).all { tests.getJSONObject(it).getBoolean("passed") })
            } catch (_:Exception) { report.put("error","Isolated model verification failed") }
            destination.writeText(report.toString())
        }
    }
}
