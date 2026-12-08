package org.pipcompanion.android

import android.app.Activity
import android.app.AlertDialog
import android.Manifest
import android.content.pm.PackageManager
import android.content.Intent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.IntentFilter
import android.view.WindowManager
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Rect
import android.os.Bundle
import android.os.Build
import android.os.SystemClock
import android.os.Handler
import android.os.Looper
import android.view.Choreographer
import android.view.MotionEvent
import android.view.View
import android.view.WindowInsets
import android.view.Gravity
import android.widget.FrameLayout
import android.widget.ImageButton
import android.widget.Toast
import android.widget.Button
import android.widget.CheckBox
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.TextView
import android.widget.EditText
import android.text.InputType
import org.json.JSONObject
import java.io.File
import java.util.UUID
import java.text.NumberFormat
import java.text.ParsePosition
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit

class MainActivity : Activity() {
    private lateinit var face: FaceView
    private val character get() = (application as PipApplication).character
    private val audio get() = (application as PipApplication).audio
    private val environment get() = (application as PipApplication).environment
    private val vision get() = (application as PipApplication).vision
    private val speech get() = (application as PipApplication).speech
    private val director get() = (application as PipApplication).director
    private val environmentReady:()->Unit = { face.configureActivity() }
    private val characterReady: () -> Unit = {
        face.attachCharacter()
        settingsDialog?.listView?.setItemChecked(5,character.passiveVisionEnabled)
        settingsDialog?.listView?.setItemChecked(6,character.passiveAcousticEnabled)
        character.preferencesError?.let {
            if (it != reportedPreferencesError) { reportedPreferencesError = it; Toast.makeText(this,it,Toast.LENGTH_LONG).show() }
        }
    }
    private var reportedStorageFailure = false
    private var reportedPreferencesError: String? = null
    private lateinit var haptics: HapticOutput
    private lateinit var sensors: AndroidSensors
    private lateinit var gear: ImageButton
    private var settingsOpen = false
    private var settingsDialog: AlertDialog? = null
    private var tuningDialog: AlertDialog? = null
    private var vocalDialog: AlertDialog? = null
    private var sensorDialog:AlertDialog?=null
    private var visionConsentDialog:AlertDialog?=null
    private var soundConsentDialog:AlertDialog?=null
    private var modelDialog:AlertDialog?=null
    private lateinit var soundIndicator:TextView
    private lateinit var conversation:ConversationSession
    private lateinit var camera:CameraConversation
    private lateinit var cameraPanel:CameraPanel
    private lateinit var webPanel:WebPanel
    private val webChangedListener:(WebPresentation?)->Unit={ value ->
        if (::webPanel.isInitialized) webPanel.render(value)
        refreshInteractionPresentation()
        if (value!=null&&::conversation.isInitialized) conversation.webPhase(value.phase)
    }
    private lateinit var cameraButton:Button
    private var cameraProofReceiver:BroadcastReceiver?=null
    private var cameraBackCallback:Any?=null
    private var miniFacePresentation:Boolean?=null
    private var webCameraLayout:Boolean?=null
    private fun configureCameraBack(active:Boolean) {
        if (Build.VERSION.SDK_INT>=33) {
            if (active&&cameraBackCallback==null) {
                val callback=android.window.OnBackInvokedCallback { closeInteraction() }
                cameraBackCallback=callback
                onBackInvokedDispatcher.registerOnBackInvokedCallback(android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT,callback)
            } else if (!active&&cameraBackCallback!=null) {
                onBackInvokedDispatcher.unregisterOnBackInvokedCallback(cameraBackCallback as android.window.OnBackInvokedCallback)
                cameraBackCallback=null
            }
        }
    }
    private fun closeInteraction() {
        if (::webPanel.isInitialized&&webPanel.visibility==View.VISIBLE) {
            conversation.cancel();webPanel.clear();refreshInteractionPresentation()
        } else { conversation.cancel();camera.close() }
    }
    private fun refreshInteractionPresentation() {
        if (!::camera.isInitialized) return
        val showing=camera.active||(::webPanel.isInitialized&&webPanel.visibility==View.VISIBLE)
        configureCameraBack(showing);layoutWebPanel()
        if (::face.isInitialized&&miniFacePresentation!=showing) {
            val d=resources.displayMetrics.density
            face.layoutParams=if (showing) FrameLayout.LayoutParams((160*d).toInt(),(110*d).toInt(),Gravity.TOP or Gravity.END)
                .apply { topMargin=(24*d).toInt();rightMargin=(12*d).toInt() }
            else FrameLayout.LayoutParams(-1,-1)
            miniFacePresentation=showing
        }
    }
    @Suppress("DEPRECATION")
    // API 33+ uses the OnBackInvokedCallback registered above. This override
    // supplies only the legacy dispatch path on our API 26..32 devices.
    @android.annotation.SuppressLint("GestureBackNavigation")
    override fun onBackPressed() {
        if (Build.VERSION.SDK_INT<33&&(camera.active||webPanel.visibility==View.VISIBLE)) closeInteraction() else super.onBackPressed()
    }
    private fun layoutWebPanel() {
        if (!::webPanel.isInitialized) return
        if (webCameraLayout==camera.active) return
        webCameraLayout=camera.active
        val d=resources.displayMetrics.density
        webPanel.layoutParams=FrameLayout.LayoutParams(-1,((if (camera.active) 190 else 340)*d).toInt(),if (camera.active) Gravity.TOP else Gravity.CENTER)
            .apply { leftMargin=(16*d).toInt();rightMargin=leftMargin;if (camera.active) topMargin=(144*d).toInt() }
    }
    private lateinit var talk:Button
    private lateinit var cancelTalk:Button
    private lateinit var voiceNotice:TextView
    private var talkPointer=-1
    private var talkTouchClick=false
    private var publicModelTurn=0
    private var publicModelTurnReadyAt=0L
    private var sensorStatusTick:Runnable?=null
    private var preview: Runnable? = null
    private val controls = Handler(Looper.getMainLooper())
    private val hideGear = Runnable { if (!settingsOpen && ::gear.isInitialized) gear.visibility = View.GONE }
    private fun revealControls() {
        gear.visibility = View.VISIBLE
        controls.removeCallbacks(hideGear); controls.postDelayed(hideGear, 8000)
    }
    private fun showSettings() {
        if (settingsOpen) return
        conversation.cancel()
        settingsOpen = true; face.configureActivity()
        settingsDialog = AlertDialog.Builder(this).setTitle("Pip")
            .setMultiChoiceItems(arrayOf("Independent play", "Keep screen awake", "Touch purr", "Nonverbal calls", "Light and motion",getString(R.string.passive_vision),getString(R.string.passive_acoustic)), booleanArrayOf(character.independentEnabled, character.keepScreenAwake, character.hapticsEnabled, character.vocalEnabled,character.environmentEnabled,character.passiveVisionEnabled,character.passiveAcousticEnabled)) { _, index, checked ->
                when (index) { 0 -> character.setIndependentEnabled(checked); 1 -> character.setKeepScreenAwake(checked); 2 -> character.setHapticsEnabled(checked); 3 -> character.setVocalEnabled(checked);4 -> character.setEnvironmentEnabled(checked)
                    5 -> { settingsDialog?.listView?.setItemChecked(5,character.passiveVisionEnabled);if (checked) enableVision() else character.setPassiveVisionEnabled(false) }
                    6 -> { settingsDialog?.listView?.setItemChecked(6,character.passiveAcousticEnabled);if (checked) enableSound() else character.setPassiveAcousticEnabled(false) }
                }
            }.setView(LinearLayout(this).apply {
                orientation=LinearLayout.VERTICAL
                addView(Button(this@MainActivity).apply { setText(R.string.sensor_status);setOnClickListener { showSensorStatus() } })
                addView(Button(this@MainActivity).apply { setText(R.string.model_connection);setOnClickListener { showModelSettings() } })
            })
            .setNeutralButton("Purr settings",null).setNegativeButton("Call volume",null).setPositiveButton("Done", null).create()
        settingsDialog!!.setOnDismissListener {
            settingsOpen = false; face.configureActivity(); revealControls()
        }
        settingsDialog!!.show()
        settingsDialog!!.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener { showPurrSettings() }
        settingsDialog!!.getButton(AlertDialog.BUTTON_NEGATIVE).setOnClickListener { showCallVolume() }
    }
    private fun enableVision() {
        if (visionConsentDialog!=null) return
        visionConsentDialog=AlertDialog.Builder(this).setTitle(R.string.passive_vision).setMessage(R.string.passive_vision_note)
            .setNegativeButton(android.R.string.cancel,null).setPositiveButton(R.string.passive_vision_enable) { _,_ ->
                if (vision.permission()) character.setPassiveVisionEnabled(true)
                else requestPermissions(arrayOf(Manifest.permission.CAMERA),41)
            }.create()
        visionConsentDialog!!.setOnDismissListener { visionConsentDialog=null }
        visionConsentDialog!!.show()
    }
    private fun showModelSettings() {
        if (modelDialog!=null) return
        if (!director.ready||director.saving) { Toast.makeText(this,R.string.model_loading,Toast.LENGTH_SHORT).show();return }
        val density=resources.displayMetrics.density
        val content=LinearLayout(this).apply { orientation=LinearLayout.VERTICAL;setPadding((20*density).toInt(),0,(20*density).toInt(),0) }
        content.addView(TextView(this).apply { setText(R.string.model_connection_note) })
        val base=EditText(this).apply { hint=getString(R.string.model_base);contentDescription=hint;inputType=InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI;setSingleLine();setText(director.settings.base) }
        val model=EditText(this).apply { hint=getString(R.string.model_id);contentDescription=hint;setSingleLine();setText(director.settings.model) }
        val format=NumberFormat.getNumberInstance().apply { isGroupingUsed=false;maximumFractionDigits=3 }
        val timeout=EditText(this).apply { hint=getString(R.string.model_timeout);contentDescription=hint;inputType=InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_DECIMAL;setText(format.format(director.settings.timeout)) }
        content.addView(base);content.addView(model);content.addView(timeout)
        modelDialog=AlertDialog.Builder(this).setTitle(R.string.model_connection).setView(content)
            .setNegativeButton(android.R.string.cancel,null).setPositiveButton("Apply",null).create()
        modelDialog!!.setOnDismissListener { modelDialog=null };modelDialog!!.show()
        modelDialog!!.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val opened=modelDialog ?: return@setOnClickListener
            try {
                val entered=timeout.text.toString().trim();val position=ParsePosition(0);val seconds=format.parse(entered,position)
                require(seconds!=null&&position.index==entered.length)
                val value=ModelSettings(base.text.toString().trim(),model.text.toString().trim(),seconds.toDouble()).validate()
                modelDialog!!.getButton(AlertDialog.BUTTON_POSITIVE).isEnabled=false
                director.saveSettings(value) { ok ->
                    if (modelDialog===opened) {
                        if (ok) opened.dismiss() else { opened.getButton(AlertDialog.BUTTON_POSITIVE).isEnabled=true;Toast.makeText(this,R.string.model_save_failed,Toast.LENGTH_LONG).show() }
                    }
                }
            } catch (_:Exception) { Toast.makeText(this,R.string.model_invalid,Toast.LENGTH_LONG).show() }
        }
    }
    private fun enableSound() {
        if (soundConsentDialog!=null) return
        soundConsentDialog=AlertDialog.Builder(this).setTitle(R.string.passive_acoustic).setMessage(R.string.passive_acoustic_note)
            .setNegativeButton(android.R.string.cancel,null).setPositiveButton(R.string.passive_vision_enable) { _,_ ->
                if (audio.acousticPermission()) character.setPassiveAcousticEnabled(true)
                else requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO),42)
            }.create()
        soundConsentDialog!!.setOnDismissListener { soundConsentDialog=null };soundConsentDialog!!.show()
    }
    override fun onRequestPermissionsResult(requestCode:Int,permissions:Array<out String>,grantResults:IntArray) {
        super.onRequestPermissionsResult(requestCode,permissions,grantResults)
        if (requestCode==41) {
            character.setPassiveVisionEnabled(grantResults.isNotEmpty()&&grantResults[0]==PackageManager.PERMISSION_GRANTED)
            face.configureActivity()
        }
        if (requestCode==42) {
            character.setPassiveAcousticEnabled(grantResults.isNotEmpty()&&grantResults[0]==PackageManager.PERMISSION_GRANTED)
            face.configureActivity()
        }
        if (requestCode==43) {
            face.configureActivity()
            Toast.makeText(this,if (audio.acousticPermission()) R.string.voice_permission_ready else R.string.voice_permission_needed,Toast.LENGTH_LONG).show()
        }
        if (requestCode==44) {
            face.configureActivity()
            Toast.makeText(this,if (vision.permission()) R.string.camera_permission_ready else R.string.camera_permission_needed,Toast.LENGTH_LONG).show()
        }
    }
    private fun showSensorStatus() {
        if (sensorDialog!=null) return
        val density=resources.displayMetrics.density
        val content=LinearLayout(this).apply { orientation=LinearLayout.VERTICAL;setPadding((20*density).toInt(),(12*density).toInt(),(20*density).toInt(),(12*density).toInt()) }
        val light=TextView(this).apply { textSize=18f };val motion=TextView(this).apply { textSize=18f }
        content.addView(light);content.addView(motion);content.addView(TextView(this).apply { setText(R.string.sensor_learning_note) })
        sensorDialog=AlertDialog.Builder(this).setTitle(R.string.sensor_status).setView(content).setPositiveButton("Done",null).create()
        sensorStatusTick=object:Runnable {
            override fun run() {
                if (sensorDialog==null) return
                val state=environment.inspect(CharacterSession.wallSeconds())
                val baselines=state.optJSONObject("context")?.optJSONObject("baselines")
                val observations=state.optJSONObject("observations")
                val registration=sensors.inspect()
                fun status(available:Boolean,ready:Boolean):String=getString(when {
                    !character.environmentEnabled -> R.string.sensor_off
                    !available || environment.handle==0L -> R.string.sensor_unavailable
                    ready -> R.string.sensor_ready
                    else -> R.string.sensor_learning
                })
                val hardware=sensors.hardware
                light.text=getString(R.string.sensor_status_value,getString(R.string.sensor_light),status(!hardware.isNull("light") && registration.optBoolean("light_registered") && observations?.optJSONObject("android.light")?.optBoolean("known")==true,baselines?.optJSONObject("light")?.optBoolean("ready")==true))
                motion.text=getString(R.string.sensor_status_value,getString(R.string.sensor_motion),status(!hardware.isNull("motion") && registration.optBoolean("accelerometer_registered") && observations?.optJSONObject("android.accelerometer")?.optBoolean("known")==true,listOf("motion","tilt_x","tilt_y").all { baselines?.optJSONObject(it)?.optBoolean("ready")==true }))
                controls.postDelayed(this,1000)
            }
        }
        sensorDialog!!.setOnDismissListener { sensorStatusTick?.let { controls.removeCallbacks(it) };sensorStatusTick=null;sensorDialog=null }
        sensorDialog!!.show();controls.post(sensorStatusTick!!)
    }
    private fun showCallVolume() {
        if (vocalDialog != null) return
        val content=LinearLayout(this).apply { orientation=LinearLayout.VERTICAL;setPadding(60,12,60,12) }
        val label=TextView(this);content.addView(label)
        val slider=SeekBar(this).apply { max=50;progress=(character.vocalVolume*100).toInt();contentDescription=getString(R.string.call_volume) }
        fun update() { label.text=getString(R.string.call_volume_value,slider.progress) }
        update()
        slider.setOnSeekBarChangeListener(object:SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(bar:SeekBar?,progress:Int,fromUser:Boolean) { update() }
            override fun onStartTrackingTouch(bar:SeekBar?) {}
            override fun onStopTrackingTouch(bar:SeekBar?) {}
        });content.addView(slider)
        content.addView(TextView(this).apply { setText(R.string.call_volume_note) })
        vocalDialog=AlertDialog.Builder(this).setTitle(R.string.call_volume).setView(content)
            .setPositiveButton("Apply") { _,_ -> character.setVocalVolume(slider.progress/100.0) }.setNegativeButton("Close",null).create()
        vocalDialog!!.setOnDismissListener { vocalDialog=null };vocalDialog!!.show()
    }
    private fun stopPreview() {
        preview?.let { controls.removeCallbacks(it) }; preview = null
        haptics.cancel(); face.configureActivity()
    }
    private fun showPurrSettings() {
        if (tuningDialog != null) return
        val density = resources.displayMetrics.density
        val content = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding((20*density).toInt(),0,(20*density).toInt(),0) }
        val profile = JSONObject(NativePurr.validate(character.purrProfile))
        val knobs = mutableMapOf<String,SeekBar>()
        val originalProgress = mutableMapOf<String,Int>()
        val bounds = mapOf("rate_hz" to Pair(10.0,30.0), "peak_ms" to Pair(3.0,15.0), "breath_ms" to Pair(2000.0,6000.0), "depth" to Pair(0.0,1.0), "pause_ms" to Pair(80.0,200.0), "variation" to Pair(0.0,.1), "strength" to Pair(.05,.5))
        val labels = mapOf("rate_hz" to R.string.purr_cadence, "peak_ms" to R.string.purr_width, "breath_ms" to R.string.purr_breath, "depth" to R.string.purr_depth, "pause_ms" to R.string.purr_pause, "variation" to R.string.purr_variation, "strength" to R.string.purr_strength)
        bounds.forEach { (key,range) ->
            val label = TextView(this); content.addView(label)
            val slider = SeekBar(this).apply { max = 1000; contentDescription = getString(labels.getValue(key)) }
            val initial = if (key=="strength") character.hapticStrength else profile.getDouble(key)
            val initialStep = ((initial-range.first)/(range.second-range.first)*1000).toInt()
            fun value() = if (slider.progress==initialStep) initial else range.first+(range.second-range.first)*slider.progress/1000
            slider.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                override fun onProgressChanged(bar: SeekBar?, progress: Int, fromUser: Boolean) { label.text = getString(R.string.purr_value,getString(labels.getValue(key)),value()); if (fromUser) stopPreview() }
                override fun onStartTrackingTouch(bar: SeekBar?) { stopPreview() }
                override fun onStopTrackingTouch(bar: SeekBar?) {}
            })
            slider.progress = initialStep
            label.text = getString(R.string.purr_value,getString(labels.getValue(key)),value())
            knobs[key] = slider; content.addView(slider)
            originalProgress[key] = slider.progress
        }
        val pauses = CheckBox(this).apply { setText(R.string.purr_pauses); isChecked = profile.getBoolean("pauses"); setOnCheckedChangeListener { _,_ -> stopPreview() } }; content.addView(pauses)
        val cadence = CheckBox(this).apply { setText(R.string.purr_use_cadence); isChecked = profile.getInt("version")==2; setOnCheckedChangeListener { _,_ -> stopPreview() } }; content.addView(cadence)
        val original = Button(this).apply { setText(R.string.purr_original); setOnClickListener { stopPreview(); character.setPurr("legacy",character.hapticStrength,profile.toString()); tuningDialog?.dismiss() } }; content.addView(original)
        val note = TextView(this).apply { setText(R.string.purr_preview_note) }; content.addView(note)
        fun selected(): Pair<String,Double> {
            val p = JSONObject(profile.toString()).put("pauses",pauses.isChecked).put("version",if (cadence.isChecked) 2 else 1)
            var strength = character.hapticStrength
            bounds.forEach { (key,r) ->
                val value = if (knobs.getValue(key).progress == originalProgress.getValue(key)) {
                    if (key=="strength") character.hapticStrength else profile.getDouble(key)
                } else r.first+(r.second-r.first)*knobs.getValue(key).progress/1000
                if (key=="strength") strength = value else p.put(key,value)
            }
            return Pair(NativePurr.validate(p.toString()),strength)
        }
        tuningDialog = AlertDialog.Builder(this).setTitle("Purr settings").setView(ScrollView(this).apply { addView(content) })
            .setPositiveButton("Apply") { _,_ -> val (p,strength) = selected(); stopPreview(); character.setPurr("breathing",strength,p) }
            .setNegativeButton("Close",null).setNeutralButton("Preview",null).create()
        tuningDialog!!.setOnDismissListener { stopPreview(); tuningDialog = null }
        tuningDialog!!.show()
        tuningDialog!!.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener {
            stopPreview()
            if (!character.hapticsEnabled) { Toast.makeText(this,"Enable Touch purr first.",Toast.LENGTH_SHORT).show(); return@setOnClickListener }
            val until = SystemClock.uptimeMillis()+1500
            val (p,strength) = selected(); haptics.configure(true,true,strength,"breathing",p,until)
            preview = object : Runnable {
                override fun run() {
                    if (SystemClock.uptimeMillis() >= until) { stopPreview(); return }
                    haptics.contact(Long.MIN_VALUE,true); controls.postDelayed(this,100)
                }
            }; controls.post(preview!!)
        }
    }
    private val diagnostics = ThreadPoolExecutor(1, 1, 0, TimeUnit.SECONDS,
        ArrayBlockingQueue<Runnable>(1), ThreadPoolExecutor.DiscardOldestPolicy())
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val owner=audio;haptics = HapticOutput(this) { until -> owner.suppressAcoustic(until) }
        sensors=AndroidSensors(this) { haptics.isMasked() }
        camera=CameraConversation(vision,director,{ image ->
            if (::cameraPanel.isInitialized) cameraPanel.presentCaptured(image)
        }) {
            if (::cameraPanel.isInitialized) {
                refreshInteractionPresentation()
                if (camera.active) window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
                conversation.setCameraSession(camera.active,camera.ready)
                cameraPanel.render(conversation.cameraMuted);face.cameraChanged()
                if (!camera.active) face.postOnAnimation { face.postOnAnimation {
                    if (!camera.active&&!isDestroyed) window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
                } }
                if (!camera.active&&camera.notice.isNotEmpty()) Toast.makeText(this,camera.notice,Toast.LENGTH_SHORT).show()
            }
        }
        conversation=ConversationSession(audio,speech,{ state,text ->
            camera.voiceState(state)
            if (::webPanel.isInitialized) webPanel.voiceState(state)
            if (::voiceNotice.isInitialized) {
                voiceNotice.text=when (state) {
                    "listening" -> getString(R.string.voice_listening)
                    "transcribing" -> getString(R.string.voice_transcribing)
                    "thinking" -> getString(R.string.voice_thinking)
                    "searching" -> getString(R.string.web_searching)
                    "reading" -> getString(R.string.web_reading)
                    else -> text
                }
                voiceNotice.visibility=if (voiceNotice.text.isEmpty()) View.GONE else View.VISIBLE
                cancelTalk.visibility=if (state=="idle") View.GONE else View.VISIBLE
                talk.text=getString(if (state=="listening") R.string.voice_release else R.string.voice_hold)
            }
            if (::face.isInitialized) face.conversationChanged(state)
        },{ text,done -> camera.reply(text,done) },{ camera.cancelTurn() })
        window.statusBarColor = Color.BLACK
        window.navigationBarColor = Color.BLACK
        face = FaceView()
        val root = FrameLayout(this).apply { setBackgroundColor(Color.BLACK) }
        cameraPanel=CameraPanel(this)
        cameraPanel.bind(camera,{ conversation.ask("What do you see now?") },{
            val retry=camera.switchCamera();conversation.cancel();if (retry!=null) conversation.ask(retry)
        },{ conversation.cancel();camera.close() },{
            if (!audio.acousticPermission()) requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO),43)
            else conversation.toggleCameraMicrophone()
        })
        root.addView(cameraPanel,FrameLayout.LayoutParams(-1,-1))
        root.addView(face, FrameLayout.LayoutParams(-1, -1))
        webPanel=WebPanel(this)
        webPanel.dismissAction={ refreshInteractionPresentation() }
        root.addView(webPanel,FrameLayout.LayoutParams(-1,(340*resources.displayMetrics.density).toInt(),Gravity.CENTER)
            .apply { leftMargin=(16*resources.displayMetrics.density).toInt();rightMargin=leftMargin })
        director.webChanged=webChangedListener
        gear = ImageButton(this).apply {
            setImageResource(android.R.drawable.ic_menu_preferences)
            contentDescription = "Settings"; visibility = View.GONE
            setOnClickListener { showSettings() }
        }
        val density = resources.displayMetrics.density
        soundIndicator=TextView(this).apply {
            setText(R.string.passive_acoustic);setTextColor(Color.rgb(230,175,85));textSize=12f;visibility=View.GONE
            contentDescription=getString(R.string.acoustic_indicator)
        }
        root.addView(soundIndicator,FrameLayout.LayoutParams(-2,-2,Gravity.BOTTOM or Gravity.START).apply {
            leftMargin=(16*density).toInt();bottomMargin=(24*density).toInt()
        })
        root.addView(gear, FrameLayout.LayoutParams((48*density).toInt(), (48*density).toInt(), Gravity.BOTTOM or Gravity.END).apply {
            rightMargin = (16*density).toInt(); bottomMargin = (16*density).toInt()
        })
        val voiceControls=LinearLayout(this).apply { orientation=LinearLayout.VERTICAL;gravity=Gravity.CENTER_HORIZONTAL }
        voiceNotice=TextView(this).apply {
            setTextColor(Color.LTGRAY);textSize=14f;gravity=Gravity.CENTER;visibility=View.GONE
            accessibilityLiveRegion=View.ACCESSIBILITY_LIVE_REGION_POLITE;maxWidth=(270*density).toInt()
        }
        val buttons=LinearLayout(this).apply { gravity=Gravity.CENTER }
        talk=Button(this).apply {
            setText(R.string.voice_hold);contentDescription=getString(R.string.voice_accessibility)
            setOnTouchListener { view,event ->
                when (event.actionMasked) {
                    MotionEvent.ACTION_DOWN -> {
                        talkPointer=event.getPointerId(0)
                        if (!audio.acousticPermission()) { talkPointer=-1;requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO),43) }
                        else conversation.begin()
                    }
                    MotionEvent.ACTION_UP -> {
                        if (talkPointer==event.getPointerId(event.actionIndex)) {
                            talkTouchClick=true
                            try { view.performClick() } finally { talkTouchClick=false }
                        }
                        talkPointer=-1
                    }
                    MotionEvent.ACTION_CANCEL -> { if (talkPointer>=0) conversation.cancel();talkPointer=-1 }
                    MotionEvent.ACTION_POINTER_UP -> if (talkPointer==event.getPointerId(event.actionIndex)) { conversation.cancel();talkPointer=-1 }
                }
                true
            }
            // Accessibility activation supports a start/stop toggle; physical
            // holds remain release-to-submit and never become face gestures.
            setOnClickListener {
                if (talkTouchClick) conversation.release()
                else if (!audio.acousticPermission()) requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO),43)
                else if (conversation.state=="listening") conversation.release() else conversation.begin()
            }
        }
        cancelTalk=Button(this).apply { setText(android.R.string.cancel);visibility=View.GONE;setOnClickListener { conversation.pauseCameraMicrophone() } }
        buttons.addView(talk);buttons.addView(cancelTalk)
        cameraButton=Button(this).apply {
            setText(R.string.camera_button)
            setOnClickListener {
                if (!vision.permission()) requestPermissions(arrayOf(Manifest.permission.CAMERA),44)
                else { conversation.cancel();if (!camera.start()) Toast.makeText(this@MainActivity,R.string.camera_unavailable,Toast.LENGTH_SHORT).show() }
            }
        };buttons.addView(cameraButton)
        voiceControls.addView(voiceNotice);voiceControls.addView(buttons)
        root.addView(voiceControls,FrameLayout.LayoutParams(-2,-2,Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL).apply { bottomMargin=(76*density).toInt() })
        setContentView(root)
        if (BuildConfig.DEBUG) {
            val receiver=object:BroadcastReceiver() {
                override fun onReceive(context:Context?,intent:Intent?) {
                    if (intent?.action==packageName+".WEB_PUBLIC_SEARCH") {
                        if (!camera.active&&!director.settings.configured&&hasWindowFocus()) conversation.ask("Search the web for Saturn rings composition")
                        return
                    }
                    if (intent?.action==packageName+".WEB_PUBLIC_TOOL_SEARCH") {
                        if (!camera.active&&!director.settings.configured&&hasWindowFocus()&&director.inspect().getJSONObject("web").optBoolean("fixture_route"))
                            conversation.ask("Which public test marker is on the Saturn page? Please search online and answer in one short sentence.")
                        return
                    }
                    if (intent?.action==packageName+".RELEASE_PASSIVE_VISION_FAILURE") {
                        if (!director.settings.configured&&hasWindowFocus()) vision.testReleaseDetectorFault()
                        return
                    }
                    // Shell-only fixed public follow-up; never sends a room
                    // image to a live server or accepts arbitrary text.
                    if (camera.active&&!director.settings.configured&&hasWindowFocus()) when (intent?.action) {
                        packageName+".CAMERA_PUBLIC_FOLLOWUP" -> conversation.ask("Why do you think that?")
                        packageName+".CAMERA_PUBLIC_STREAM" -> if (camera.ready&&conversation.cameraMuted) ConversationFixture.start(this@MainActivity,conversation,true)
                        packageName+".CAMERA_PUBLIC_SILENCE" -> if (camera.ready&&conversation.cameraMuted) conversation.testPublicStream(ByteArray(384000))
                        packageName+".CAMERA_DEFER_STILL" -> if (camera.ready) vision.testDeferPreview()
                        packageName+".CAMERA_FAIL_CAPTURE" -> if (camera.ready) vision.testFailNextCapture()
                    }
                }
            }
            cameraProofReceiver=receiver
            val filter=IntentFilter(packageName+".CAMERA_PUBLIC_FOLLOWUP")
            filter.addAction(packageName+".CAMERA_PUBLIC_STREAM");filter.addAction(packageName+".CAMERA_PUBLIC_SILENCE")
            filter.addAction(packageName+".CAMERA_DEFER_STILL");filter.addAction(packageName+".CAMERA_FAIL_CAPTURE")
            filter.addAction(packageName+".RELEASE_PASSIVE_VISION_FAILURE")
            filter.addAction(packageName+".WEB_PUBLIC_SEARCH")
            filter.addAction(packageName+".WEB_PUBLIC_TOOL_SEARCH")
            if (Build.VERSION.SDK_INT>=33) registerReceiver(receiver,filter,"android.permission.DUMP",null,Context.RECEIVER_EXPORTED)
            else registerReceiver(receiver,filter,"android.permission.DUMP",null)
        }
        character.addListener(characterReady)
        if (BuildConfig.DEBUG) vision.testConsumeDetectorFaultPlan()
        if (BuildConfig.DEBUG) director.testConsumeWebFixturePlan()
        environment.addListener(environmentReady)
        if (BuildConfig.DEBUG&&intent.getBooleanExtra("pip_test_vision_fixtures",false)) vision.proveFixtures()
        if (BuildConfig.DEBUG&&intent.getBooleanExtra("pip_test_speech_fixtures",false)) (application as PipApplication).speech.proveRecognitionFixtures()
        if (BuildConfig.DEBUG&&intent.getBooleanExtra("pip_test_voice_fixtures",false)) (application as PipApplication).speech.proveVoiceFixtures()
        if (BuildConfig.DEBUG&&intent.getBooleanExtra("pip_test_speech_broker",false)) SpeechBrokerProof(this,speech).start()
        if (BuildConfig.DEBUG&&intent.getBooleanExtra("pip_test_speech_warm",false)) speech.testWarm()
        if (BuildConfig.DEBUG&&intent.getBooleanExtra("pip_test_attention",false)) AttentionProof(application).start()
        if (BuildConfig.DEBUG&&intent.getBooleanExtra("pip_test_model_turn",false)) publicModelTurn=1
        if (BuildConfig.DEBUG&&intent.getBooleanExtra("pip_test_model_http",false)) ModelHttpProof(application,director).start()
        if (BuildConfig.DEBUG&&intent.getBooleanExtra("pip_test_model_image",false)) ModelImageProof(application,director).start()
        if (BuildConfig.DEBUG&&intent.getBooleanExtra("pip_test_live_model_image",false)) LiveModelImageProof(application,director).start()
    }
    override fun onNewIntent(intent:Intent) {
        super.onNewIntent(intent)
        if (BuildConfig.DEBUG&&intent.getBooleanExtra("pip_test_model_turn",false)) publicModelTurn=1
        if (BuildConfig.DEBUG&&intent.getBooleanExtra("pip_test_model_followup",false)) publicModelTurn=2
        if (BuildConfig.DEBUG&&publicModelTurn!=0) publicModelTurnReadyAt=SystemClock.elapsedRealtime()+500
    }
    override fun onResume() { super.onResume(); face.start() }
    override fun onPause() {
        talkPointer=-1;conversation.cancel();camera.close()
        modelDialog?.dismiss()
        visionConsentDialog?.dismiss()
        soundConsentDialog?.dismiss();soundIndicator.visibility=View.GONE
        sensorDialog?.dismiss()
        vocalDialog?.dismiss()
        tuningDialog?.dismiss(); stopPreview()
        settingsDialog?.dismiss(); controls.removeCallbacks(hideGear); gear.visibility = View.GONE
        face.stop(); super.onPause()
    }
    override fun onDestroy() {
        if (director.webChanged===webChangedListener) director.webChanged=null
        webPanel.clear()
        configureCameraBack(false)
        cameraProofReceiver?.let { unregisterReceiver(it) };cameraProofReceiver=null
        camera.close();cameraPanel.dispose()
        character.removeListener(characterReady)
        environment.removeListener(environmentReady)
        sensors.close()
        haptics.close()
        diagnostics.shutdown(); super.onDestroy()
    }

    // This face/character, pixels and touch belong to the main thread. Hardware
    // workers own separate policy instances and never mutate this native body.
    private inner class FaceView : View(this@MainActivity), Choreographer.FrameCallback {
        private var handle = 0L
        private var pointer = -1
        private var contactId = 0L
        private var frames = 0L
        private var lastDiagnosticsAt = 0L
        private var lastAudioAt = 0L
        private var vocalSequence = 0L
        private var interactionRevision=0L
        private var interactionAt=0.0
        private var conversationFixtureStarted=false
        private var cameraCaptureProofStarted=false
        private var cameraMode=false
        private val environmentTick=object:Runnable {
            override fun run() {
                if (handle==0L) return
                configureVision()
                updateVisual()
                updateAcoustic()
                updateEnvironment(CharacterSession.wallSeconds())
                configureSpeech()
                camera.tick()
                director.tick()
                if (BuildConfig.DEBUG&&!cameraCaptureProofStarted&&intent.getBooleanExtra("pip_test_camera_capture",false)&&hasWindowFocus()&&character.preferencesReady) {
                    cameraCaptureProofStarted=true;CameraCaptureProof(application,vision,bodyGeneration).start()
                }
                if (BuildConfig.DEBUG&&publicModelTurn!=0&&SystemClock.elapsedRealtime()>=publicModelTurnReadyAt&&conversation.inspect().optBoolean("foreground")&&!conversation.busy) {
                    val followup=publicModelTurn==2;publicModelTurn=0;conversation.testPublicText(followup)
                }
                if (BuildConfig.DEBUG&&!conversationFixtureStarted&&intent.getBooleanExtra("pip_test_conversation",false)&&conversation.inspect().optBoolean("foreground")) {
                    conversationFixtureStarted=true;ConversationFixture.start(this@MainActivity,conversation)
                }
                controls.postDelayed(this,100)
            }
        }
        private var bodyGeneration = ""
        private val pixels = IntArray(480 * 320)
        private val objects = IntArray(480 * 320)
        private val bitmap = Bitmap.createBitmap(480, 320, Bitmap.Config.ARGB_8888)
        private val objectBitmap = Bitmap.createBitmap(480, 320, Bitmap.Config.ARGB_8888)
        private val paint = Paint(Paint.FILTER_BITMAP_FLAG)
        private val destination = RectF()
        private val upper = RectF()
        private val lower = RectF()
        private val upperSource = Rect(0, 0, 480, 120)
        private val lowerSource = Rect(0, 215, 480, 310)
        private var insetLeft = 0
        private var insetTop = 0
        private var insetRight = 0
        private var insetBottom = 0
        private fun seconds() = SystemClock.uptimeMillis() / 1000.0
        init { setBackgroundColor(Color.rgb(3, 5, 8)); contentDescription = "Pip" }
        override fun onApplyWindowInsets(insets: WindowInsets): WindowInsets {
            if (Build.VERSION.SDK_INT >= 30) {
                val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                insetLeft = bars.left; insetTop = bars.top
                insetRight = bars.right; insetBottom = bars.bottom
            } else {
                insetLeft = insets.systemWindowInsetLeft; insetTop = insets.systemWindowInsetTop
                insetRight = insets.systemWindowInsetRight; insetBottom = insets.systemWindowInsetBottom
            }
            layoutFace(); return insets
        }
        private fun layoutFace() {
            val availableWidth = width - insetLeft - insetRight
            val availableHeight = height - insetTop - insetBottom
            val scale = minOf(availableWidth / 480f, availableHeight / 320f).coerceAtLeast(0f)
            val x = insetLeft + (availableWidth - 480 * scale) / 2
            val y = insetTop + (availableHeight - 320 * scale) / 2
            destination.set(x, y, x + 480 * scale, y + 320 * scale)
            val upperY = insetTop + maxOf(12*scale, availableHeight*.27f - 60*scale)
            val lowerY = insetTop + minOf(availableHeight*.71f - 45*scale, availableHeight - 107*scale)
            upper.set(x, upperY, x + 480*scale, upperY + 120*scale)
            lower.set(x, lowerY, x + 480*scale, lowerY + 95*scale)
        }
        override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) { layoutFace() }
        fun start() {
            if (handle != 0L) return
            val requested = intent.getStringExtra("pip_test_activity") ?: ""
            val fixture = if (BuildConfig.DEBUG && requested in listOf("firefly", "pebbles", "ball")) requested else ""
            handle = NativeFace.create(seconds(), fixture)
            bodyGeneration = UUID.randomUUID().toString()
            interactionAt=seconds();vision.attach(bodyGeneration)
            audio.attach(bodyGeneration)
            speech.attach(bodyGeneration)
            attachCharacter()
            controls.post(environmentTick)
            Choreographer.getInstance().postFrameCallback(this)
        }
        fun attachCharacter() {
            if (handle != 0L && character.handle != 0L)
                NativeFace.attach(handle, character.handle, seconds(), CharacterSession.wallSeconds())
            configureActivity()
            if (character.failure != null && !reportedStorageFailure) {
                reportedStorageFailure = true
                Toast.makeText(this@MainActivity, "Pip's saved character needs recovery. The saved files have been kept.", Toast.LENGTH_LONG).show()
            }
        }
        fun configureActivity() {
            gear.isEnabled = character.preferencesReady
            keepScreenOn = handle != 0L && character.keepScreenAwake
            haptics.configure(handle != 0L && !settingsOpen && !conversation.busy && hasWindowFocus(),character.hapticsEnabled,character.hapticStrength,character.hapticMode,character.purrProfile)
            sensors.configure(handle!=0L && environment.handle!=0L && character.preferencesReady && character.environmentEnabled)
            configureVision()
            configureAcoustic()
            configureSpeech()
            if (handle != 0L) {
                NativeFace.configure(handle, character.independentEnabled, settingsOpen, seconds())
                if (settingsOpen || !hasWindowFocus() || !character.preferencesReady || !character.vocalEnabled || character.vocalVolume<=0)
                    audio.suspend(bodyGeneration,character.vocalEnabled,character.vocalVolume)
                else refreshAudio(CharacterSession.wallSeconds())
                updateEnvironment(CharacterSession.wallSeconds())
                updateVisual()
                updateAcoustic()
                writeDiagnostics(isShown && (hasWindowFocus() || settingsOpen))
            }
        }
        fun stop() {
            keepScreenOn = false
            haptics.configure(false,character.hapticsEnabled,character.hapticStrength,character.hapticMode,character.purrProfile)
            sensors.configure(false)
            if (handle == 0L) return
            conversation.configure(bodyGeneration,false);camera.configure(bodyGeneration,false)
            director.configure(bodyGeneration,false,handle)
            controls.removeCallbacks(environmentTick)
            configureVision(false);updateVisual()
            configureAcoustic(false);updateAcoustic(false)
            updateEnvironment(CharacterSession.wallSeconds(),false)
            environment.checkpoint(true)
            audio.detach(bodyGeneration)
            speech.detach(bodyGeneration)
            Choreographer.getInstance().removeFrameCallback(this)
            pointer = -1
            NativeFace.cancel(handle, seconds())
            NativeFace.background(handle, seconds())
            character.checkpoint(force = true)
            writeDiagnostics(false)
            NativeFace.destroy(handle); handle = 0L
        }
        override fun doFrame(frameTimeNanos: Long) {
            if (handle == 0L) return
            invalidate()
            Choreographer.getInstance().postFrameCallback(this)
        }
        override fun onWindowFocusChanged(hasWindowFocus: Boolean) {
            super.onWindowFocusChanged(hasWindowFocus)
            if (!hasWindowFocus) { haptics.cancel(); pointer = -1; if (handle != 0L) NativeFace.cancel(handle,seconds()) }
            configureActivity()
        }
        override fun onDraw(canvas: Canvas) {
            if (handle == 0L) return
            val wall = CharacterSession.wallSeconds()
            val receipt = NativeFace.render(handle, seconds(), wall, character.quiet(wall), isShown && (hasWindowFocus() || settingsOpen), pixels, objects)
            bitmap.setPixels(pixels, 0, 480, 0, 0, 480, 320)
            canvas.drawBitmap(bitmap, null, destination, paint)
            when ((receipt and 3).toInt()) {
                1, 2 -> {
                    objectBitmap.setPixels(objects, 0, 480, 0, 0, 480, 320)
                    canvas.drawBitmap(objectBitmap, if ((receipt and 3).toInt() == 1) upperSource else lowerSource,
                        if ((receipt and 3).toInt() == 1) upper else lower, paint)
                }
            }
            if (isShown && hasWindowFocus()) NativeFace.presented(handle, receipt ushr 2, seconds())
            if (SystemClock.uptimeMillis()-lastAudioAt>=100) refreshAudio(wall)
            character.checkpoint()
            frames++
            if (SystemClock.uptimeMillis()-lastDiagnosticsAt >= 1000) writeDiagnostics(true)
        }
        override fun onTouchEvent(event: MotionEvent): Boolean {
            if (handle == 0L || destination.width() <= 0) return false
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    if (conversation.busy) conversation.cancel()
                    revealControls()
                    pointer = event.getPointerId(0)
                    contactId++
                }
                MotionEvent.ACTION_CANCEL -> {
                    pointer = -1; NativeFace.cancel(handle, seconds()); haptics.cancel(); return true
                }
                MotionEvent.ACTION_POINTER_DOWN -> return true
                MotionEvent.ACTION_POINTER_UP -> {
                    if (event.getPointerId(event.actionIndex) != pointer) return true
                    pointer = -1; NativeFace.cancel(handle, seconds()); haptics.cancel(); return true
                }
            }
            val index = event.findPointerIndex(pointer)
            if (index < 0) {
                pointer = -1; NativeFace.cancel(handle, seconds()); haptics.cancel(); return true
            }
            val x = (event.getX(index) - destination.left) * 480 / destination.width()
            val y = (event.getY(index) - destination.top) * 320 / destination.height()
            val down = event.actionMasked != MotionEvent.ACTION_UP
            val feedback = NativeFace.touch(handle, down, x, y, seconds(), CharacterSession.wallSeconds())
            if (event.actionMasked==MotionEvent.ACTION_DOWN) { interactionRevision++;interactionAt=seconds();configureVision();updateVisual();configureAcoustic();updateAcoustic() }
            if (feedback and 3 != 0) haptics.contact(contactId,feedback and 1 != 0)
            refreshAudio(CharacterSession.wallSeconds())
            if (feedback and 4 != 0) {
                val at=seconds()
                audio.offer(bodyGeneration,JSONObject().put("source","petting").put("call","contentment")
                    .put("event_id","$bodyGeneration-p${++vocalSequence}").put("triggered_at",at).put("expires_at",at+.4))
            }
            if (!down) { pointer = -1; performClick(); writeDiagnostics(true) }
            return true
        }
        override fun performClick(): Boolean { super.performClick(); return true }
        private fun refreshAudio(wall: Double) {
            if (handle==0L) return
            lastAudioAt=SystemClock.uptimeMillis()
            val facts=JSONObject(NativeFace.audioFacts(handle,seconds(),wall))
            val offered=facts.optJSONObject("offer");facts.remove("offer")
            facts.put("visible",isShown).put("active",isShown && hasWindowFocus() && !settingsOpen && character.preferencesReady)
            facts.getJSONObject("settings").put("vocal_enabled",character.vocalEnabled).put("vocal_volume",character.vocalVolume)
                .put("passive_vision",character.passiveVisionEnabled)
            val visual=vision.inspect();val inference=visual.getJSONObject("inference")
            facts.put("passive_visual",JSONObject().put("available",visual.optBoolean("requested") && seconds()-inference.optDouble("last_frame_at",-100.0)<=1 && inference.optBoolean("available"))
                .put("faces",inference.optInt("faces")).put("hands",inference.optInt("hands")))
            audio.update(bodyGeneration,facts,character.quiet(wall) || facts.optBoolean("character_quiet"),character.vocalEnabled,character.vocalVolume)
            if (offered!=null) audio.offer(bodyGeneration,offered)
        }
        private fun updateEnvironment(wall:Double,foreground:Boolean=isShown && (hasWindowFocus() || settingsOpen)) {
            if (handle==0L || environment.handle==0L) return
            val offers=org.json.JSONArray(NativeFace.environment(handle,environment.handle,seconds(),wall,character.quiet(wall),foreground,
                settingsOpen || !character.environmentEnabled || audio.isExclusiveBusy(),sensors.drain().toString()))
            if (offers.length()>0) refreshAudio(wall)
            for (i in 0 until offers.length()) audio.offer(bodyGeneration,offers.getJSONObject(i))
            environment.checkpoint()
        }
        private fun configureVision(foreground:Boolean=handle!=0L&&isShown&&hasWindowFocus()) {
            val rotation=when (display?.rotation) { android.view.Surface.ROTATION_90 -> 90;android.view.Surface.ROTATION_180 -> 180;android.view.Surface.ROTATION_270 -> 270;else -> 0 }
            vision.configure(bodyGeneration,foreground,character.preferencesReady&&character.passiveVisionEnabled,
                settingsOpen||audio.isExclusiveBusy(),interactionRevision,interactionAt,rotation)
        }
        private fun configureSpeech() {
            val active=handle!=0L&&isShown&&hasWindowFocus()&&!settingsOpen&&character.preferencesReady
            // Invalidate conversation callbacks before broker cancellation can
            // synchronously report a revoked in-flight request.
            conversation.configure(bodyGeneration,active);camera.configure(bodyGeneration,active);director.configure(bodyGeneration,active,handle);speech.configure(bodyGeneration,active)
            cameraButton.isEnabled=active&&director.ready
        }
        fun conversationChanged(state:String) {
            if (handle==0L) return
            if (state!="idle") { pointer=-1;NativeFace.cancel(handle,seconds());haptics.cancel();interactionRevision++;interactionAt=seconds() }
            NativeFace.voiceState(handle,if (state=="idle"&&camera.active) "camera" else state,seconds());configureActivity()
        }
        fun cameraChanged() {
            if (handle==0L) return
            if (cameraMode!=camera.active) {
                cameraMode=camera.active;pointer=-1;NativeFace.cancel(handle,seconds());haptics.cancel()
                interactionRevision++;interactionAt=seconds()
            }
            NativeFace.voiceState(handle,if (conversation.busy) conversation.state else if (camera.active) "camera" else "idle",seconds())
            configureActivity()
        }
        private fun updateVisual() {
            if (handle==0L||!vision.owns(bodyGeneration)) return
            val result=JSONObject(NativeFace.visual(handle,vision.handle,seconds(),vision.controls(character.vocalEnabled),vision.drain()))
            result.optJSONObject("offer")?.let { refreshAudio(CharacterSession.wallSeconds());audio.offer(bodyGeneration,it) }
        }
        private fun configureAcoustic(foreground:Boolean=handle!=0L&&isShown&&hasWindowFocus()&&!settingsOpen) {
            audio.configureAcoustic(bodyGeneration,foreground&&!audio.isExclusiveBusy(),character.preferencesReady&&character.passiveAcousticEnabled&&audio.acousticPermission(),interactionRevision,interactionAt)
        }
        private fun updateAcoustic(foreground:Boolean=handle!=0L&&isShown&&hasWindowFocus()&&!settingsOpen) {
            if (handle==0L||!audio.owns(bodyGeneration)) return
            configureAcoustic(foreground)
            val context=audio.acousticControls(foreground);val event=audio.drainAcoustic()
            // Permission/status queries can cross Binder. Check event age at
            // application time, after metadata preparation has completed.
            NativeFace.acoustic(handle,audio.acousticReflex,seconds(),context,event)
            soundIndicator.visibility=if (foreground&&audio.acousticInspection().optBoolean("active")) View.VISIBLE else View.GONE
        }
        private fun writeDiagnostics(active: Boolean) {
            if (!BuildConfig.DEBUG) return
            lastDiagnosticsAt = SystemClock.uptimeMillis()
            val status = JSONObject(NativeFace.status(handle, seconds()))
            status.put("foreground", active).put("frames", frames)
            status.put("diagnostic_at_ms",lastDiagnosticsAt)
            status.put("body_generation", bodyGeneration)
            status.put("character", character.inspect(CharacterSession.wallSeconds()))
            status.put("haptics",haptics.inspect())
            status.put("audio",audio.inspect())
            status.put("sensors",sensors.inspect()).put("environment",environment.inspect(CharacterSession.wallSeconds()))
            status.put("vision",vision.inspect())
            status.put("speech",speech.inspect())
            status.put("conversation",conversation.inspect())
            status.put("camera_conversation",camera.inspect().put("presentation",cameraPanel.inspect()))
            status.put("web_presentation",webPanel.inspect())
            status.put("director",director.inspect())
            status.put("settings", JSONObject().put("independent_enabled", character.independentEnabled).put("open", settingsOpen).put("gear_visible", gear.visibility == View.VISIBLE))
            status.getJSONObject("settings").put("keep_screen_awake", character.keepScreenAwake)
            status.put("viewport", listOf(destination.left, destination.top, destination.right, destination.bottom).joinToString(","))
            status.put("upper_objects", listOf(upper.left, upper.top, upper.right, upper.bottom).joinToString(","))
            status.put("lower_objects", listOf(lower.left, lower.top, lower.right, lower.bottom).joinToString(","))
            val origin = IntArray(2); getLocationOnScreen(origin)
            status.put("view_origin", "${origin[0]},${origin[1]}")
            // Development diagnostics only. Character persistence will use the
            // serialized core/checkpoint adapter, not this replaceable file.
            val snapshot = status.toString()
            diagnostics.execute { runCatching {
                val temporary=File(filesDir,"body-status.json.new");temporary.writeText(snapshot)
                check(temporary.renameTo(File(filesDir,"body-status.json")))
            } }
        }
    }
}
