package org.pipcompanion.android

import android.content.Context
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.SurfaceTexture
import android.view.Gravity
import android.view.Surface
import android.view.TextureView
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import org.json.JSONObject
import android.util.AttributeSet

// Native preview only. No WebView, image files, screenshot or second camera.
internal class CameraPanel @JvmOverloads constructor(context:Context,attrs:AttributeSet?=null):FrameLayout(context,attrs) {
    private lateinit var camera:CameraConversation
    private var photoAction:()->Unit={};private var switchAction:()->Unit={};private var closeAction:()->Unit={}
    private var microphoneAction:()->Unit={}
    private val microphone=Button(context)
    private val status=TextView(context)
    private val previewHost=FrameLayout(context)
    private val still=CapturedPhotoView(context)
    private var texture:TextureView?=null
    private var surface:Surface?=null
    private var displayKey=""
    private var info:JSONObject?=null
    private var stillToken=0L
    private var stillPending=false
    private var stillShown=0L
    private var stillDropped=0L
    private var previewFrames=0L
    private val density=resources.displayMetrics.density
    init {
        setBackgroundColor(Color.rgb(3,5,8));visibility=GONE
        addView(previewHost,LayoutParams(-1,-1))
        addView(still,LayoutParams(-1,-1))
        val controls=LinearLayout(context).apply { orientation=LinearLayout.VERTICAL;setPadding(dp(12),dp(12),dp(12),dp(12));setBackgroundColor(Color.argb(220,3,5,8)) }
        val title=TextView(context).apply { text=context.getString(R.string.camera_title);setTextColor(Color.WHITE);textSize=18f }
        val explanation=TextView(context).apply { setText(R.string.camera_model_notice);setTextColor(Color.LTGRAY);textSize=12f }
        status.setTextColor(Color.WHITE);status.textSize=14f;status.accessibilityLiveRegion=ACCESSIBILITY_LIVE_REGION_POLITE
        val buttons=LinearLayout(context)
        for ((label,action) in listOf(R.string.camera_close to {closeAction()},R.string.camera_switch to {switchAction()},R.string.camera_look to {photoAction()})) {
            buttons.addView(Button(context).apply { setText(label);setOnClickListener { action() } },LinearLayout.LayoutParams(0,-2,1f))
        }
        controls.addView(title);controls.addView(explanation);controls.addView(status);controls.addView(buttons)
        microphone.setOnClickListener { microphoneAction() };controls.addView(microphone)
        addView(controls,LayoutParams(-1,-2,Gravity.BOTTOM).apply { bottomMargin=dp(180) })
    }
    fun bind(owner:CameraConversation,photo:()->Unit,switch:()->Unit,close:()->Unit,mic:()->Unit) {
        camera=owner;photoAction=photo;switchAction=switch;closeAction=close;microphoneAction=mic
    }
    private fun dp(value:Int)=(value*density).toInt()
    fun render(muted:Boolean) {
        if (!camera.active) { visibility=GONE;clearPreview();return }
        visibility=VISIBLE
        microphone.setText(when {
            camera.phase=="listening" -> R.string.camera_microphone_pause
            camera.phase=="paused"&&muted -> R.string.camera_microphone_resume
            else -> R.string.camera_microphone_interrupt
        })
        status.text=context.getString(when(camera.phase) {
            "opening"->R.string.camera_opening
            "looking"->R.string.camera_looking
            "thinking"->R.string.voice_thinking
            "searching"->R.string.web_searching
            "reading"->R.string.web_reading
            "speaking"->R.string.camera_speaking
            "listening"->R.string.voice_listening
            "transcribing"->R.string.voice_transcribing
            else->R.string.camera_paused
        })
        val key=camera.session+":"+camera.generation
        if (key!=displayKey) {
            clearPreview();displayKey=key
            val view=TextureView(context).apply { contentDescription=context.getString(R.string.camera_preview) };texture=view
            previewHost.addView(view,LayoutParams(-1,-1))
            view.surfaceTextureListener=object:TextureView.SurfaceTextureListener {
                override fun onSurfaceTextureAvailable(value:SurfaceTexture,width:Int,height:Int) {
                    camera.previewInfo { metadata ->
                        if (displayKey!=key||!camera.active||!view.isAvailable) return@previewInfo
                        if (metadata==null) { camera.close(context.getString(R.string.camera_unavailable));return@previewInfo }
                        info=metadata;value.setDefaultBufferSize(metadata.getInt("width"),metadata.getInt("height"));transform()
                        surface=Surface(value);camera.preview(surface)
                    }
                }
                override fun onSurfaceTextureSizeChanged(value:SurfaceTexture,width:Int,height:Int)=transform()
                override fun onSurfaceTextureUpdated(value:SurfaceTexture) { previewFrames++ }
                override fun onSurfaceTextureDestroyed(value:SurfaceTexture):Boolean {
                    if (displayKey==key&&camera.active) camera.close(context.getString(R.string.camera_unavailable))
                    return true
                }
            }
        }
    }
    fun presentCaptured(image:CameraImage) {
        val key=camera.session+":"+camera.generation
        if (!camera.active||displayKey!=key||visibility!=VISIBLE) return
        clearStill();val expected=stillToken;stillPending=true
        if (!camera.decodePreview(image) { bitmap ->
                if (expected!=stillToken||displayKey!=key||!camera.active||visibility!=VISIBLE) { bitmap?.recycle();return@decodePreview }
                stillPending=false
                if (bitmap!=null) { stillShown++;still.present(bitmap) } else stillDropped++
            }) { stillPending=false;stillDropped++ }
    }
    private fun transform() {
        val view=texture?:return;val metadata=info?:return
        if (view.width==0||view.height==0) return
        val w=metadata.getInt("width").toFloat();val h=metadata.getInt("height").toFloat();val rotation=metadata.getInt("rotation")
        val rotatedW=if (rotation%180==0) w else h;val rotatedH=if (rotation%180==0) h else w
        val scale=minOf(view.width/rotatedW,view.height/rotatedH);val cx=view.width/2f;val cy=view.height/2f
        val matrix=Matrix().apply {
            setScale(w/view.width,h/view.height,cx,cy);postRotate(rotation.toFloat(),cx,cy);postScale(scale,scale,cx,cy)
            if (metadata.getBoolean("front")) postScale(-1f,1f,cx,cy)
        };view.setTransform(matrix)
    }
    private fun clearPreview() {
        clearStill()
        displayKey="";texture?.surfaceTextureListener=null;previewHost.removeAllViews();texture=null
        surface?.release();surface=null;info=null
    }
    private fun clearStill() { stillToken++;stillPending=false;still.clear() }
    fun dispose() { clearPreview() }
    fun inspect()=JSONObject().put("visible",visibility==VISIBLE).put("preview_frames",previewFrames).put("surface",surface!=null)
        .put("still_shown",stillShown).put("still_drawn",still.drawn).put("still_pending",stillPending)
        .put("still_retained",still.drawable!=null).put("still_dropped",stillDropped).put("still_fade_ms",200)
        .put("microphone_action",microphone.text.toString())
        .put("still_fade_enabled",still.fading)
}
