package org.pipcompanion.android

internal object NativeCharacter {
    init { System.loadLibrary("pip_face") }
    @JvmStatic external fun newState(now: Double, identity: String): String
    @JvmStatic external fun validate(state: String): String
    @JvmStatic external fun create(profile: String, state: String, now: Double, quiet: Boolean,
        seed: Long, session: String, clipPath: String): Long
    @JvmStatic external fun destroy(handle: Long)
    @JvmStatic external fun snapshot(handle: Long): String
    @JvmStatic external fun dirty(handle: Long): Boolean
    @JvmStatic external fun attention(handle:Long):String
    @JvmStatic external fun rememberAttention(handle:Long,value:String)
    @JvmStatic external fun inspect(handle: Long, now: Double, quiet: Boolean): String
}
