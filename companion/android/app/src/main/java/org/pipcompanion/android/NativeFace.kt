package org.pipcompanion.android

internal object NativeFace {
    init { System.loadLibrary("pip_face") }
    @JvmStatic external fun create(seconds: Double, fixtureFamily: String): Long
    @JvmStatic external fun destroy(handle: Long)
    @JvmStatic external fun attach(handle: Long, character: Long, seconds: Double, wall: Double)
    @JvmStatic external fun render(handle: Long, seconds: Double, wall: Double, quiet: Boolean, interactive: Boolean, pixels: IntArray, objects: IntArray): Long
    @JvmStatic external fun presented(handle: Long, receipt: Long, seconds: Double)
    @JvmStatic external fun configure(handle: Long, independent: Boolean, settingsOpen: Boolean, seconds: Double)
    @JvmStatic external fun voiceState(handle:Long,state:String,seconds:Double)
    @JvmStatic external fun bindAttention(handle:Long,attention:Long,environment:Long,wall:Double)
    @JvmStatic external fun directorAction(handle:Long,action:String,seconds:Double):Boolean
    @JvmStatic external fun background(handle: Long, seconds: Double)
    @JvmStatic external fun touch(handle: Long, down: Boolean, x: Float, y: Float, seconds: Double, wall: Double): Int
    @JvmStatic external fun cancel(handle: Long, seconds: Double)
    @JvmStatic external fun status(handle: Long, seconds: Double): String
    @JvmStatic external fun audioFacts(handle: Long, seconds: Double, wall: Double): String
    @JvmStatic external fun environment(handle: Long, environment: Long, seconds: Double, wall: Double, quiet: Boolean, active: Boolean, blocked: Boolean, frame: String): String
    @JvmStatic external fun visual(handle:Long,visual:Long,seconds:Double,controls:String,frame:String):String
    @JvmStatic external fun acoustic(handle:Long,reflex:Long,seconds:Double,controls:String,event:String):Boolean
}
