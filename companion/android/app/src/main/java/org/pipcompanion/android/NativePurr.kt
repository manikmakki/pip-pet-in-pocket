package org.pipcompanion.android

internal object NativePurr {
    init { System.loadLibrary("pip_face") }
    @JvmStatic external fun validate(profile: String): String
    @JvmStatic external fun create(profile: String, milliseconds: Double, seed: Int): Long
    @JvmStatic external fun destroy(handle: Long)
    @JvmStatic external fun renew(handle: Long, milliseconds: Double, contactAt: Double)
    @JvmStatic external fun release(handle: Long, milliseconds: Double)
    @JvmStatic external fun advance(handle: Long, milliseconds: Double, allowed: Boolean): Int
    @JvmStatic external fun status(handle: Long, milliseconds: Double): String
}
