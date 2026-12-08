package org.pipcompanion.android

// Capture renewed timestamps before the comparison clock. Reading a heartbeat
// after that clock can see the next millisecond and falsely report a negative
// age. Keep this ordering in one testable production sampling boundary.
internal data class CameraLeaseSample(val at:Long,val foregroundAge:Long,val workerAge:Long) {
    val expired get()=foregroundAge !in 0..500||workerAge !in 0..500
    companion object {
        inline fun read(foreground:Long,heartbeat:()->Long,clock:()->Long):CameraLeaseSample {
            val beat=heartbeat();val time=clock()
            return CameraLeaseSample(time,time-foreground,time-beat)
        }
    }
}
