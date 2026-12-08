package org.pipcompanion.android

fun main() {
    val light=SensorTiming()
    val initial=checkNotNull(light.receive(10_000_000_000,100_000_000_000,50.0,1000.0,true))
    check(initial.cached && initial.age==90.0 && initial.epoch==910.0)
    check(light.receive(10_000_000_000,101_000_000_000,51.0,1001.0,true)==null)
    check(light.receive(11_000_000_000,102_000_000_000,52.0,1002.0,true)==null)
    val fresh=checkNotNull(light.receive(102_000_000_000,102_100_000_000,52.1,1002.1,true))
    check(!fresh.cached && fresh.age==.1)
    check(light.receive(101_000_000_000,103_000_000_000,53.0,1003.0,true)==null)
    val motion=SensorTiming()
    check(motion.receive(10_000_000_000,100_000_000_000,50.0,1000.0,false)==null)
    check(motion.receive(101_100_000_000,100_000_000_000,50.0,1000.0,false)==null)
    check(motion.receive(0,100_000_000_000,50.0,1000.0,false)==null)
    check(motion.receive(100_000_000_000,100_100_000_000,50.0,1000.0,false)!=null)
    val health=light.observationAt(1002.099)
    // Capture predates the cached health check; receipt follows it. The real
    // update must supersede the cached value in the strict core source order.
    val raw=light.observationAt(1002.1)
    check(raw>health && fresh.epoch<health)
    check(light.observationAt(1002.1)>raw)
    // Clock changes must reach EnvironmentRuntime's discontinuity gate.
    check(light.observationAt(900.0)==900.0)
    check(light.observationAt(2000.0)==2000.0)
    println("PASS on-change activation cache, stale/duplicate/future rejection, capture/receipt order and clock discontinuities")
}
