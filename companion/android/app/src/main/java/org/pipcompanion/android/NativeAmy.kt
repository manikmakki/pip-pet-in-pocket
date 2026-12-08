package org.pipcompanion.android

internal object NativeAmy {
    init { System.loadLibrary("pip_amy") }
    @JvmStatic external fun create(dataDirectory:String,model:String):Long
    @JvmStatic external fun destroy(handle:Long)
    @JvmStatic external fun begin(handle:Long,token:Long)
    @JvmStatic external fun cancel(handle:Long,through:Long)
    @JvmStatic external fun isRunning(handle:Long):Boolean
    @JvmStatic external fun clauses(handle:Long,text:String):String
    @JvmStatic external fun infer(handle:Long,ids:LongArray):ShortArray
}
