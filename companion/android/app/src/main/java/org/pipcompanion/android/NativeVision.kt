package org.pipcompanion.android

internal object NativeVision {
    init { System.loadLibrary("pip_face") }
    @JvmStatic external fun createDetector(face:ByteArray,palm:ByteArray):Long
    @JvmStatic external fun destroyDetector(handle:Long)
    @JvmStatic external fun detect(handle:Long,bytes:ByteArray,width:Int,height:Int,rotation:Int,mirror:Boolean,jpeg:Boolean=false):String
    @JvmStatic external fun encodeCameraImage(bytes:ByteArray,width:Int,height:Int,rotation:Int):ByteArray
    @JvmStatic external fun createBody(session:String,isolated:Boolean):Long
    @JvmStatic external fun destroyBody(handle:Long)
    @JvmStatic external fun inspectBody(handle:Long):String
}
