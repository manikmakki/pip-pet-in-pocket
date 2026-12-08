package org.pipcompanion.android

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicReference

internal object SensorHardware {
    fun describe(context: Context): JSONObject {
        val manager=context.getSystemService(SensorManager::class.java)
        fun item(type: Int): JSONObject? = manager.getDefaultSensor(type)?.let { sensor ->
            JSONObject().put("name",sensor.name).put("vendor",sensor.vendor).put("version",sensor.version)
                .put("type",sensor.stringType).put("maximum_range",if (sensor.maximumRange.isFinite()) sensor.maximumRange else JSONObject.NULL)
                .put("resolution",if (sensor.resolution.isFinite()) sensor.resolution else JSONObject.NULL)
                .put("minimum_delay_us",sensor.minDelay).put("reporting_mode",sensor.reportingMode)
        }
        return JSONObject().put("manufacturer",Build.MANUFACTURER).put("device",Build.DEVICE).put("api",Build.VERSION.SDK_INT)
            .put("light",item(Sensor.TYPE_LIGHT) ?: JSONObject.NULL).put("motion",item(Sensor.TYPE_ACCELEROMETER) ?: JSONObject.NULL)
    }
    fun signature(hardware: JSONObject): String = MessageDigest.getInstance("SHA-256")
        .digest(hardware.toString().toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it.toInt() and 255) }
}

// Sensor callbacks/conditioning live off the UI thread. Two replaceable slots
// bound results during UI stalls; generations revoke queued callbacks on pause.
internal class AndroidSensors(private val context: Context,private val ownVibration: () -> Boolean) {
    private data class Config(val active: Boolean=false,val generation: Long=0)
    private data class Pending(val generation: Long=0,val light: String?=null,val motion: String?=null)
    private val manager=context.getSystemService(SensorManager::class.java)
    private val light=manager.getDefaultSensor(Sensor.TYPE_LIGHT)
    private val acceleration=manager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
    private val thread=HandlerThread("Pip light and motion").apply { start() }
    private val worker=Handler(thread.looper)
    private val config=AtomicReference(Config())
    private val pending=AtomicReference(Pending())
    private val report=AtomicReference("{}")
    private var applied=Config()
    private var native=0L
    private var closed=false
    private var lightRegistered=false
    private var motionRegistered=false
    private var registeredBattery=false
    private var power: Boolean?=null // Main-thread receiver and drain only.
    private var disconnectAt: Double?=null
    private var startedAt=0L
    private var lastLightCapture=0.0
    private var lastMotionCapture=0.0
    private var lastLightMono=0.0
    private var lastMotionMono=0.0
    private var lightHealthy=false
    private var lightTiming=SensorTiming()
    private var motionTiming=SensorTiming()
    private var rejected=0L
    private var delivered=0L
    private var hapticWindows=0L
    private var error: String?=null
    private var latestRaw=JSONObject()
    val hardware: JSONObject=SensorHardware.describe(context)
    private fun up()=SystemClock.uptimeMillis()/1000.0
    private val battery=object:BroadcastReceiver() {
        override fun onReceive(c:Context?,intent:Intent?) {
            if (config.get().active && intent?.action==Intent.ACTION_BATTERY_CHANGED) {
                power=if (intent.hasExtra(BatteryManager.EXTRA_PLUGGED)) intent.getIntExtra(BatteryManager.EXTRA_PLUGGED,0)!=0 else null
            }
        }
    }
    fun configure(active: Boolean) {
        val previous=config.get();if (previous.active==active) return
        val next=Config(active,previous.generation+1);config.set(next);pending.set(Pending(next.generation))
        if (!active) {
            power=null
            disconnectAt=CharacterSession.wallSeconds()
            if (registeredBattery) { context.unregisterReceiver(battery);registeredBattery=false }
        } else {
            val filter=IntentFilter(Intent.ACTION_BATTERY_CHANGED)
            val sticky=if (Build.VERSION.SDK_INT>=33) context.registerReceiver(battery,filter,Context.RECEIVER_NOT_EXPORTED) else context.registerReceiver(battery,filter)
            registeredBattery=true;sticky?.let { battery.onReceive(context,it) }
        }
        worker.post { apply(next) }
    }
    private fun apply(next:Config) {
        manager.unregisterListener(listener);worker.removeCallbacks(health)
        if (native!=0L) NativeSensors.destroy(native)
        native=0;lightRegistered=false;motionRegistered=false;lightHealthy=false;applied=next
        if (closed || config.get()!=next || !next.active) { publish();return }
        try {
            native=NativeSensors.create();startedAt=SystemClock.uptimeMillis();latestRaw=JSONObject()
            lightTiming=SensorTiming();motionTiming=SensorTiming()
            lastLightCapture=0.0;lastMotionCapture=0.0;lastLightMono=0.0;lastMotionMono=0.0
            lightRegistered=light?.let { manager.registerListener(listener,it,50000,worker) } ?: false
            lightHealthy=lightRegistered
            motionRegistered=acceleration?.let { manager.registerListener(listener,it,50000,worker) } ?: false
            worker.postDelayed(health,2000)
        } catch (failure:Exception) { error=failure.message ?: "Sensors unavailable";manager.unregisterListener(listener) }
        publish()
    }
    private fun store(packet:String) {
        if (packet=="null" || config.get()!=applied || !applied.active) return
        val value=JSONObject(packet);val motion=value.getString("kind")=="motion"
        if (motion && value.optJSONObject("features")?.optBoolean("self_haptic")==true) hapticWindows++
        pending.updateAndGet { old ->
            val current=if (old.generation==applied.generation) old else Pending(applied.generation)
            if (motion) current.copy(motion=packet) else current.copy(light=packet)
        };delivered++
    }
    private val listener=object:SensorEventListener {
        override fun onAccuracyChanged(sensor:Sensor?,accuracy:Int) {}
        override fun onSensorChanged(event:SensorEvent) {
            if (closed || native==0L || !applied.active || config.get()!=applied) return
            val receivedMono=up();val receivedEpoch=CharacterSession.wallSeconds()
            val timing=if (event.sensor.type==Sensor.TYPE_LIGHT) lightTiming else motionTiming
            val capture=timing.receive(event.timestamp,SystemClock.elapsedRealtimeNanos(),receivedMono,receivedEpoch,
                event.sensor.type==Sensor.TYPE_LIGHT && event.sensor.reportingMode==Sensor.REPORTING_MODE_ON_CHANGE)
            if (capture==null) { rejected++;publish();return }
            fun delivered(packet:String):String = JSONObject(packet).put("captured_at",capture.epoch)
                .put("received_at",receivedEpoch).put("capture_age_seconds",capture.age)
                .put("cached",capture.cached).toString()
            try {
                if (event.sensor.type==Sensor.TYPE_ACCELEROMETER && event.values.size>=3) {
                    val x=event.values[0].toDouble();val y=event.values[1].toDouble();val z=event.values[2].toDouble()
                    if (!x.isFinite() || !y.isFinite() || !z.isFinite()) { rejected++;return }
                    latestRaw.put("acceleration",JSONArray(listOf(x,y,z)));lastMotionCapture=capture.epoch;lastMotionMono=capture.mono
                    val packet=NativeSensors.motion(native,x,y,z,capture.mono,timing.observationAt(receivedEpoch),ownVibration())
                    if (packet!="null") store(delivered(packet))
                } else if (event.sensor.type==Sensor.TYPE_LIGHT && event.values.isNotEmpty()) {
                    val lux=event.values[0].toDouble();if (!lux.isFinite()) { rejected++;return }
                    latestRaw.put("light_lux",lux);lastLightCapture=capture.epoch;lastLightMono=receivedMono
                    lightHealthy=lightRegistered
                    val packet=NativeSensors.light(native,lux,receivedMono,timing.observationAt(receivedEpoch))
                    if (packet!="null") store(delivered(packet))
                }
                if (SystemClock.uptimeMillis()-lastPublish>=500) publish()
            } catch (failure:Exception) { error=failure.message ?: "Sensor conditioning failed";publish() }
        }
    }
    private val health=object:Runnable {
        override fun run() {
            if (closed || native==0L || !applied.active || config.get()!=applied) return
            try {
                val at=up()
                // An unchanged on-change light value can be cached while its
                // listener is live. If both registered streams stop delivering,
                // do not turn an OS-wide sensor pause into fresh light evidence.
                lightHealthy=lightRegistered && !(motionRegistered && at-lastMotionMono>3 && at-lastLightMono>3)
                val receivedEpoch=CharacterSession.wallSeconds()
                val packets=JSONArray(NativeSensors.health(native,at,receivedEpoch,lightHealthy))
                for (i in 0 until packets.length()) {
                    val packet=packets.getJSONObject(i)
                    val isLight=packet.getString("kind")=="light"
                    val capturedAt=if (isLight) lastLightCapture else lastMotionCapture
                    packet.put("at",(if (isLight) lightTiming else motionTiming).observationAt(receivedEpoch))
                    store(packet.put("last_capture_at",capturedAt).put("captured_at",if (capturedAt==0.0) JSONObject.NULL else capturedAt)
                        .put("received_at",receivedEpoch).put("capture_age_seconds",if (capturedAt==0.0) JSONObject.NULL else maxOf(0.0,receivedEpoch-capturedAt)).toString())
                }
                publish()
            } catch (failure:Exception) { error=failure.message ?: "Sensor health unavailable";publish() }
            worker.postDelayed(this,2000)
        }
    }
    private var lastPublish=0L
    private fun publish() {
        lastPublish=SystemClock.uptimeMillis()
        val status=if (native!=0L) JSONObject(NativeSensors.status(native)) else JSONObject()
        status.put("enabled",applied.active && config.get()==applied).put("generation",applied.generation)
            .put("light_registered",lightRegistered).put("accelerometer_registered",motionRegistered)
            .put("hardware",hardware).put("latest",latestRaw).put("last_light_capture",lastLightCapture).put("last_motion_capture",lastMotionCapture)
            .put("invalid_timestamps",rejected).put("observations_submitted",delivered).put("haptic_windows",hapticWindows)
            .put("light_health",lightHealthy)
            .put("elapsed_seconds",if (startedAt==0L) 0 else (lastPublish-startedAt)/1000.0)
        error?.let { status.put("error",it) };report.set(status.toString())
    }
    fun drain(): JSONObject {
        val c=config.get();val values=pending.getAndSet(Pending(c.generation));val observations=JSONArray()
        disconnectAt?.let { at ->
            for ((source,kind) in listOf(Pair("android.light","light"),Pair("android.accelerometer","motion")))
                observations.put(JSONObject().put("source",source).put("kind",kind).put("at",at).put("confidence",.8).put("value",JSONObject.NULL).put("simulated",false).put("connected",false))
            disconnectAt=null
        }
        if (c.active && values.generation==c.generation) {
            values.light?.let { observations.put(JSONObject(it)) };values.motion?.let { observations.put(JSONObject(it)) }
        }
        return JSONObject().put("observations",observations).put("power",power ?: JSONObject.NULL)
    }
    fun inspect():JSONObject=JSONObject(report.get()).put("requested",config.get().active).put("external_power",power ?: JSONObject.NULL)
    fun close() {
        configure(false)
        worker.post { closed=true;manager.unregisterListener(listener);worker.removeCallbacks(health);if (native!=0L) NativeSensors.destroy(native);native=0;thread.quitSafely() }
    }
}
