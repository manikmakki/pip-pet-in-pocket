import QtQuick 2.12
import QtFeedback 5.0
import "purr.js" as Purr

Item {
    id: root
    visible: false
    property string mode: "breathing"
    property string profileError: ""
    property var profile: Purr.validate({})
    property var breathing: null
    property int seed: 1
    function loadProfile(value){
        try{if(value.version!==1||(value.mode!=="legacy"&&value.mode!=="breathing"))throw Error("Invalid saved purr");profile=Purr.validate(value.profile);mode=value.mode;profileError="";return true}
        catch(error){mode="legacy";profileError=String(error);return false}
    }
    function inspectPurr(){return JSON.stringify({mode:mode,profile:profile,profileError:profileError,purr:breathingStatus()})}
    function breathingStatus(){return Purr.stats(breathing,feedbackClock.now())}
    function maskRemaining(){return Math.max(0,maskedUntil-feedbackClock.now(),breathing?breathing.maskUntil-feedbackClock.now():0)}
    function needsTick(){return mode==="breathing"?(breathingStatus().engaged||breathingStatus().remaining_bound_ms>0):lease>feedbackClock.now()||pulseUntil>feedbackClock.now()}
    function breathingActions(actions){
        for(var i=0;i<actions.length;i++){
            if(actions[i].operation==="stop"){rumble.stop();rumble.updateState();continue}
            rumble.stop();rumble.updateState();rumble.period=-1;rumble.attackTime=0;rumble.fadeTime=0;rumble.intensity=.2;rumble.duration=actions[i].duration_ms;rumble.start();bursts++;maskedUntil=Math.max(maskedUntil,feedbackClock.now()+actions[i].duration_ms+120)
        }
    }
    property bool feedbackEnabled: true
    property real strength: 0.20
    property bool foreground: true
    property bool systemAllowed: true
    property double lease: 0
    property double started: 0
    property double maskedUntil: 0
    property double clock: feedbackClock.now()
    property double pulseUntil: 0
    property int bursts: 0
    property double nextPulse: 0
    property int ticks: 0
    property int testPulseMs: 0
    property int testIntervalMs: 0
    property string fault: ""
    property bool available: rumble.availableActuators.length > 0 && rumble.availableActuators[0].valid
    property bool systemEnabled: available && rumble.availableActuators[0].enabled
    property bool envelope: available && rumble.availableActuators[0].isCapabilitySupported(Actuator.Envelope)
    property bool periodic: available && rumble.availableActuators[0].isCapabilitySupported(Actuator.Period)
    property bool active: clock < maskedUntil
    function purr() {
        if (!feedbackEnabled || !foreground || !systemAllowed || !systemEnabled || fault !== "") return
        if (testPulseMs > 0) stop()
        if(mode==="breathing"){
            var now=feedbackClock.now()
            if(!breathing)breathing=Purr.create(profile,now,{kind:"pip",seed:++seed})
            else Purr.sustain(breathing,now)
            breathingActions(Purr.advance(breathing,now,true));return
        }
        if (testPulseMs > 0) stop()
        if (started === 0) started = feedbackClock.now()
        if (feedbackClock.now() - started > 3000) return
        lease = feedbackClock.now() + 260
        if (feedbackClock.now() >= nextPulse) pulse()
    }
    function preview(pulseMs, intervalMs, durationMs) {
        stop()
        if (!feedbackEnabled || !foreground || !systemAllowed || !systemEnabled || fault !== "") return
        testPulseMs = pulseMs; testIntervalMs = intervalMs
        lease = feedbackClock.now() + durationMs
        pulse()
    }
    function pulse() {
        if (feedbackClock.now() < pulseUntil || feedbackClock.now() >= lease) return
        rumble.intensity = strength
        rumble.period = periodic && testPulseMs === 0 ? 100 : -1
        rumble.attackTime = periodic && envelope && testPulseMs === 0 ? 15 : 0
        rumble.fadeTime = periodic && envelope && testPulseMs === 0 ? 45 : 0
        // This phone's hfd backend ignores amplitude. Use a much lower duty
        // cycle instead: Soft is an 8 ms pulse about every 150 ms.
        rumble.duration = testPulseMs > 0 ? testPulseMs : periodic ? 200 : Math.round(3 + strength * 25)
        pulseUntil = feedbackClock.now() + rumble.duration + 20
        clock = feedbackClock.now()
        rumble.start()
        maskedUntil = feedbackClock.now() + rumble.duration + 120
        bursts++
        nextPulse = feedbackClock.now() + (testIntervalMs > 0 ? testIntervalMs : periodic ? 180 : Math.round(180 - strength * 150))
    }
    function release() { if(mode==="breathing"&&breathing){Purr.release(breathing,feedbackClock.now());return} lease = Math.min(lease, feedbackClock.now() + 90); started = 0 }
    function stop() {
        if(breathing)breathingActions(Purr.stop(breathing,"stopped"))
        breathing=null;lease=0;started=0;pulseUntil=0;nextPulse=0;testPulseMs=0;testIntervalMs=0;clock=feedbackClock.now();rumble.stop();rumble.updateState()
    }

    Component.onCompleted: {
        // hfd's actuator flag is local to this process and defaults to false.
        // OS silent/vibration policy is observed separately by the bridge.
        if (available) { rumble.actuator = rumble.availableActuators[0]; rumble.actuator.enabled = true }
    }
    onSystemAllowedChanged: if (!systemAllowed) stop()
    onSystemEnabledChanged: if (!systemEnabled) stop()
    onForegroundChanged: if (!foreground) stop()
    onFeedbackEnabledChanged: if (!feedbackEnabled) stop()
    HapticsEffect {
        id: rumble
        attackIntensity: 0; fadeIntensity: 0
        onErrorChanged: { root.fault = "Haptic backend error " + error; root.stop() }
    }
    // Driven by a native QTimer: this hidden QML component has no window-owned
    // animation clock on the Ubuntu Touch backend.
    function advance() {
        clock = feedbackClock.now(); ticks++
        if(mode==="breathing"&&testPulseMs===0){
            if(breathing)breathingActions(Purr.advance(breathing,clock,feedbackEnabled&&foreground&&systemAllowed&&systemEnabled&&fault===""))
            return
        }
        if (pulseUntil > 0 && clock >= pulseUntil) { rumble.stop(); pulseUntil = 0 }
        if (clock >= lease) lease = 0
        else if (clock >= nextPulse) pulse()
    }
}
