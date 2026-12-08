package org.pipcompanion.android

// Pure actor handles belong to one caller thread. Network workers can invoke
// contract() with copied JSON, but must post completions back to that owner.
internal object NativeAttention {
    init { System.loadLibrary("pip_face") }
    @JvmStatic external fun create(now:Double,options:String):Long
    @JvmStatic external fun destroy(handle:Long)
    @JvmStatic external fun command(handle:Long,command:String):String
    @JvmStatic external fun contract(command:String):String
}
