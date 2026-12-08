package org.pipcompanion.android

internal object NativeSpeech {
    init { System.loadLibrary("pip_recognizer") }
    @JvmStatic external fun create(directory:String):Long
    @JvmStatic external fun destroy(handle:Long)
    @JvmStatic external fun begin(handle:Long,token:Long)
    @JvmStatic external fun cancel(handle:Long,through:Long)
    @JvmStatic external fun feed(handle:Long,pcm:ByteArray,final:Boolean):String
    @JvmStatic external fun recognize(handle:Long,token:Long,pcm:ByteArray):String
    @JvmStatic external fun inspect(handle:Long):String
    @JvmStatic external fun testAbort()
    @JvmStatic external fun testHang(milliseconds:Int)
}
