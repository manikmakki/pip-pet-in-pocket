package org.pipcompanion.android

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.drawable.BitmapDrawable
import android.animation.ValueAnimator
import android.os.Handler
import android.os.Looper
import android.util.AttributeSet
import android.widget.ImageView

// Brief acknowledgement of the exact selected RAM photo. A displayed Bitmap
// can still belong to Android's render thread, so drop View references on clear
// rather than recycling a bitmap that may remain in a display list.
internal class CapturedPhotoView @JvmOverloads constructor(context:Context,attrs:AttributeSet?=null):ImageView(context,attrs) {
    private val main=Handler(Looper.getMainLooper())
    private var hide:Runnable?=null
    private var awaitingDraw=false
    var drawn=0L;private set
    var fading=false;private set
    init {
        scaleType=ScaleType.FIT_CENTER;setBackgroundColor(Color.rgb(3,5,8))
        visibility=GONE;isClickable=false;importantForAccessibility=IMPORTANT_FOR_ACCESSIBILITY_NO
    }
    fun present(bitmap:Bitmap) {
        // setImageBitmap has a private reusable drawable cache on Android.
        // An explicit drawable can be fully detached even before the first draw.
        clear();setImageDrawable(BitmapDrawable(resources,bitmap));alpha=1f;visibility=VISIBLE;awaitingDraw=true
        fading=ValueAnimator.areAnimatorsEnabled()
        if (fading) animate().alpha(0f).setDuration(200).start()
        hide=Runnable { clear() }.also { main.postDelayed(it,210) }
    }
    fun clear() {
        hide?.let { main.removeCallbacks(it) };hide=null
        animate().cancel();awaitingDraw=false;visibility=GONE;alpha=0f;setImageDrawable(null)
    }
    override fun onDraw(canvas:Canvas) {
        super.onDraw(canvas)
        if (awaitingDraw&&drawable!=null&&alpha>0&&width>0&&height>0) { awaitingDraw=false;drawn++ }
    }
    override fun onDetachedFromWindow() { clear();super.onDetachedFromWindow() }
}
