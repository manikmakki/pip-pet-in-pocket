package org.pipcompanion.android

internal object NativeEnvironment {
    init { System.loadLibrary("pip_face") }
    @JvmStatic external fun validate(saved: String, policy: String, config: String): String
    @JvmStatic external fun create(saved: String, policy: String, config: String, session: String, isolated: Boolean): Long
    @JvmStatic external fun destroy(handle: Long)
    @JvmStatic external fun snapshot(handle: Long): String
    @JvmStatic external fun inspect(handle: Long, now: Double): String
    @JvmStatic external fun delivered(handle: Long, session: String, id: String, accepted: Boolean)
}

internal object NativeSensors {
    init { System.loadLibrary("pip_face") }
    @JvmStatic external fun create(): Long
    @JvmStatic external fun destroy(handle: Long)
    @JvmStatic external fun motion(handle: Long, x: Double, y: Double, z: Double, mono: Double, epoch: Double, own: Boolean): String
    @JvmStatic external fun light(handle: Long, lux: Double, mono: Double, epoch: Double): String
    @JvmStatic external fun health(handle: Long, mono: Double, epoch: Double, connected: Boolean): String
    @JvmStatic external fun status(handle: Long): String
}
