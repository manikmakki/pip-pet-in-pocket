package org.pipcompanion.android

internal object NativeVocal {
    init { System.loadLibrary("pip_face") }
    @JvmStatic external fun create(): Long
    @JvmStatic external fun command(handle: Long, command: String): String
    @JvmStatic external fun destroy(handle: Long)
}
