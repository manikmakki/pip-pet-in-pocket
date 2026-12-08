package org.pipcompanion.android

internal object NativeFallback {
    init { System.loadLibrary("pip_espeak") }
    @JvmStatic external fun create(dataDirectory:String):Long
    @JvmStatic external fun destroy(handle:Long)
    @JvmStatic external fun cancel(handle:Long,through:Long)
    @JvmStatic external fun isRunning(handle:Long):Boolean
    @JvmStatic external fun synthesize(handle:Long,token:Long,text:String):ShortArray
}
