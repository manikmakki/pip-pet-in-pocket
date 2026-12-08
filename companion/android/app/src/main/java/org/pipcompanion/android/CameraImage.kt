package org.pipcompanion.android

import org.json.JSONObject

// A captured image is an owned RAM buffer. Consumers must clear it on replace,
// cancellation or completion. No path can select a file or a cached other frame.
internal data class CameraImage(val session:String,val generation:Long,val id:String,val facing:String,
    val capturedAt:Double,val elapsedAt:Double,val jpeg:ByteArray,val width:Int,val height:Int) {
    fun clear()=jpeg.fill(0)
    fun metadata(fresh:Boolean)=JSONObject().put("session_id",session).put("camera_generation",generation)
        .put("frame_id",id).put("facing",facing).put("captured_at",capturedAt).put("fresh",fresh)
    fun matches(value:JSONObject,sessionId:String):Boolean {
        if (session.length !in 1..64||id.length !in 1..64||generation !in 0..1000000||facing !in listOf("rear","front")) return false
        val expected=metadata(value.opt("fresh")==true)
        return sessionId==session&&value.opt("fresh") is Boolean&&
            value.keys().asSequence().toSet()==expected.keys().asSequence().toSet()&&
            listOf("session_id","frame_id","facing").all { value.opt(it)==expected.opt(it) }&&
            value.opt("camera_generation") is Number&&value.getDouble("camera_generation")==generation.toDouble()&&
            capturedAt.isFinite()&&capturedAt>=0&&value.opt("captured_at") is Number&&value.getDouble("captured_at")==capturedAt
    }
}

internal data class CameraEvent(val state:String,val image:CameraImage?=null,val reason:String="",val captureId:String?=null)
