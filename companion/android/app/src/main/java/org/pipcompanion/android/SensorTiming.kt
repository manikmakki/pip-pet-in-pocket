package org.pipcompanion.android

// Android may send a newly registered on-change listener the current activation's
// last event, with its original timestamp. Receipt time orders factual updates;
// capture time remains explicit and never becomes a new physical measurement.
internal class SensorTiming {
    data class Capture(val mono: Double,val epoch: Double,val age: Double,val cached: Boolean)
    private var lastCapture: Long?=null
    private var lastObservation: Double?=null
    fun receive(timestamp: Long,elapsedNanos: Long,mono: Double,epoch: Double,onChange: Boolean): Capture? {
        val age=(elapsedNanos-timestamp)/1e9
        if (timestamp<=0 || !age.isFinite() || age < -1 || !mono.isFinite() || !epoch.isFinite()) return null
        if (lastCapture?.let { timestamp<=it }==true) return null
        val cached=age>5
        if (cached && !(lastCapture==null && onChange)) return null
        lastCapture=timestamp
        val delay=maxOf(0.0,age)
        return Capture(mono-delay,epoch-delay,delay,cached)
    }
    fun observationAt(epoch: Double): Double {
        // Millisecond wall-clock resolution can put a health callback and a raw
        // callback at the same instant. Preserve callback order within that tick.
        // A real clock discontinuity is left visible to the runtime reset gate.
        val previous=lastObservation
        val at=if (previous!=null && epoch<=previous && previous-epoch<1) previous+0.000001 else epoch
        lastObservation=at
        return at
    }
}
