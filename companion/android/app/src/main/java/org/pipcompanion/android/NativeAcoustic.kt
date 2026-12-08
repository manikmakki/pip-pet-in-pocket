package org.pipcompanion.android

internal object NativeAcoustic {
    init { System.loadLibrary("pip_face") }
    @JvmStatic external fun create():Long
    @JvmStatic external fun destroy(handle:Long)
    @JvmStatic external fun pause(handle:Long)
    @JvmStatic external fun feed(handle:Long,pcm:ShortArray,count:Int,now:Double,masked:Boolean):String
    @JvmStatic external fun inspect(handle:Long):String
    @JvmStatic external fun createReflex(isolated:Boolean):Long
}
