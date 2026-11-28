import QtQuick 2.12
import QtQuick.Window 2.12
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.12
import QtFeedback 5.0
import "pattern.js" as Pattern
import "purr.js" as Purr

ApplicationWindow {
    id: window
    visible: true; width:480; height:960; title:"Pip Motor Lab"
    color:"#121a20"
    palette.window:"#121a20"; palette.base:"#1c2930"; palette.text:"#f1f2e8"
    palette.button:"#263841"; palette.buttonText:"#f1f2e8"; palette.highlight:"#eac17d"
    palette.windowText:"#f1f2e8"
    property var settings: Pattern.validate({})
    property var sequence: null
    property string tab: "breathing"
    property var profile: Purr.validate({})
    property var purrStatus: ({phase:"idle",breath_phase:0,requested_ms:0,gap_ms:40,command_hz:0,skipped_slots:0})
    function configurePurr(patch){var next={};for(var k in profile)next[k]=profile[k];for(var key in patch)next[key]=patch[key];next=Purr.validate(next);
        if(sequence&&sequence.kind)Purr.update(sequence,patch,labClock.now());profile=next;graph.requestPaint()}
    function editPurr(key,value){var patch={};patch[key]=value;configurePurr(patch)}
    function saveProfile(){return labClock.savePurr({version:1,tab:tab,profile:profile})}
    function promote(original){
        if(holding)throw Error("Release before applying a profile")
        stopAll();var value={version:1,mode:original?"legacy":"breathing",profile:profile};
        if(!labClock.applyPurr(value)){note="Could not apply profile; previous selection retained";return false}
        saveProfile();window.close();return true
    }
    property bool foreground: false
    property bool holding: false
    property bool needsRelease: false
    property bool localEnabled: true
    property int actuatorIndex: 0
    property bool available: effect.availableActuators.length>actuatorIndex && effect.availableActuators[actuatorIndex].valid
    property bool systemEnabled: available && effect.availableActuators[actuatorIndex].enabled
    property bool envelope: available && effect.availableActuators[actuatorIndex].isCapabilitySupported(Actuator.Envelope)
    property bool periodic: available && effect.availableActuators[actuatorIndex].isCapabilitySupported(Actuator.Period)
    property bool allowed: foreground && available && systemEnabled && localEnabled && labClock.systemAllowed && (tab==="breathing"||settings.mode!=="periodic"||periodic)
    property int starts: 0
    property int pulseCount: 0
    property real intervalMean: 0
    property real elapsedMs: 0
    property real motorTailUntil: 0
    property string fault: ""
    property string note: "Ready — press and hold below"
    property bool advanced: false
    function configure(patch) {
        if(holding)throw new Error("Release before adjusting settings")
        var next={};for(var key in settings)next[key]=settings[key];for(var change in patch)next[change]=patch[change]
        settings=Pattern.validate(next);fault="";note="Ready — press and hold below"
    }
    function edit(key,value) {var patch={};patch[key]=value;configure(patch);presets.currentIndex=4}
    function apply(actions) {
        for(var i=0;i<actions.length;i++){
            var action=actions[i]
            if(action.operation==="stop"){effect.stop();effect.updateState();continue}
            if(action.intensity===0){effect.stop();continue} // Off always means off, even on an amplitude-ignoring backend.
            effect.duration=Math.round(action.duration_ms);effect.intensity=action.intensity===undefined?.2:action.intensity
            effect.attackTime=action.attack_ms||0;effect.attackIntensity=action.attack_intensity||0
            effect.fadeTime=action.fade_ms||0;effect.fadeIntensity=action.fade_intensity||0
            effect.period=action.period_ms===undefined?-1:action.period_ms;effect.start();starts++
            motorTailUntil=labClock.now()+action.duration_ms
        }
    }
    function begin() {
        if(holding)return
        if(needsRelease){note="Release before starting another bout";return}
        if(!allowed){note="Feedback unavailable, disabled, or not foreground";return}
        fault="";sequence=tab==="breathing"?Purr.create(profile,labClock.now(),{kind:"lab",seed:1}):Pattern.create(settings,labClock.now());holding=true;note="Release to stop"
        advance();labClock.playing(true)
    }
    function advance() {
        if(!sequence)return
        var breathing=!!sequence.kind,now=labClock.now()
        apply(breathing?Purr.advance(sequence,now,allowed):Pattern.advance(sequence,now,allowed))
        var data=breathing?Purr.stats(sequence,now):Pattern.stats(sequence,now)
        if(breathing&&data.phase==="limit")needsRelease=true
        holding=data.holding;pulseCount=data.pulses;intervalMean=breathing?(data.command_hz?1000/data.command_hz:0):data.mean_interval_ms;elapsedMs=data.elapsed_ms
        if(breathing){purrStatus=data;graph.requestPaint()}
        if(!holding&&(!breathing||!data.engaged)&&now>=motorTailUntil){note=breathing?data.phase:data.reason;labClock.playing(false)}
    }
    function endHold(){
        needsRelease=false
        if(sequence&&sequence.kind){Purr.release(sequence,labClock.now());holding=false;labClock.playing(true)}else stopAll()
    }
    function stopAll() {
        holding=false
        apply(sequence&&sequence.kind?Purr.stop(sequence,"stopped"):Pattern.stop(sequence,"Released"));effect.stop();effect.updateState();labClock.playing(false)
        if(sequence){note="Stopped — release before starting again";if(sequence.kind){purrStatus=Purr.stats(sequence,labClock.now());graph.requestPaint()}}
    }
    function snapshot() {
        effect.updateState()
        return {ok:true,tab:tab,profile:profile,purr:purrStatus,can_apply:labClock.canApply(),needs_release:needsRelease,holding:holding,running:labClock.now()<motorTailUntil,backend_running:effect.running,
            remaining_bound_ms:Math.max(0,motorTailUntil-labClock.now()),foreground:foreground,available:available,
            width:window.width,height:window.height,advanced:advanced,
            system_enabled:systemEnabled,system_allowed:labClock.systemAllowed,local_enabled:localEnabled,
            envelope:envelope,periodic:periodic,settings:settings,api_starts:starts,pulses:pulseCount,
            elapsed_ms:elapsedMs,mean_interval_ms:intervalMean,fault:fault,note:note,
            actuator:available?effect.availableActuators[actuatorIndex].name:"None"}
    }
    function command(message) {
        try {
            if(message.command==="tab"){if(holding)throw Error("Release before switching modes");stopAll();tab=message.tab==="manual"?"manual":"breathing";saveProfile()}
            else if(message.command==="profile")configurePurr(message.profile)
            else if(message.command==="save_profile")saveProfile()
            else if(message.command==="apply_profile")promote(false)
            else if(message.command==="restore_original")promote(true)
            else if(message.command==="set"){configure(message.settings);presets.currentIndex=4}
            else if(message.command==="press")begin()
            else if(message.command==="release")endHold()
            else if(message.command==="stop")stopAll()
            else if(message.command==="local_enabled"){localEnabled=message.enabled===true;if(available)effect.availableActuators[actuatorIndex].enabled=localEnabled;if(!localEnabled)stopAll()}
            else if(message.command==="view"){advanced=message.advanced===true;scroll.contentItem.contentY=Math.max(0,message.scroll_y||0)}
            else if(message.command==="save") {if(!labClock.save(settings))throw new Error("Could not save settings")}
            else if(message.command==="quit"){stopAll();close()}
            else if(message.command!=="status")throw new Error("Unknown lab command")
            return JSON.stringify(snapshot())
        } catch(error) {return JSON.stringify({ok:false,error:String(error)})}
    }
    onAllowedChanged: if(!allowed)stopAll()
    onClosing: stopAll()
    Component.onCompleted: {
        if(available){effect.actuator=effect.availableActuators[actuatorIndex];effect.actuator.enabled=true}
        try {var savedPurr=labClock.loadPurr();if(Object.keys(savedPurr).length){if(savedPurr.version!==1)throw Error("version");profile=Purr.upgrade(savedPurr.profile);tab=savedPurr.tab==="manual"?"manual":"breathing"}}catch(error){note="Saved purr invalid; starter profile restored"}
        try {var saved=labClock.load();if(Object.keys(saved).length){settings=Pattern.validate(saved);presets.currentIndex=4}}catch(error){note="Saved values invalid; defaults restored"}
    }
    HapticsEffect {
        id: effect
        onErrorChanged: if(window.holding||(sequence&&sequence.kind&&Purr.stats(sequence,labClock.now()).engaged)){window.fault="Backend error "+error;window.stopAll()}
    }
    Item {
        id: page
        width:480; height:window.height/(window.width/480); scale:window.width/480
        transformOrigin:Item.TopLeft
        Column {
            x:22; y:22; width:436; spacing:7
            Row {
                width:parent.width; spacing:12
                Text { text:"Motor Lab"; color:"#f4f2e7"; font.pixelSize:26; width:300 }
                Button { text:"Back to Pip"; width:124; height:40; onClicked:{window.stopAll();window.close()} }
            }
            Text { text:"Pip is paused. This app uses only the vibration motor."; color:"#aab9bd"; font.pixelSize:13; width:parent.width; wrapMode:Text.WordWrap }
        }
        ScrollView {
            id: scroll
            x:22; y:108; width:436; height:page.height-270
            clip:true; contentWidth:availableWidth
            ScrollBar.horizontal.policy:ScrollBar.AlwaysOff
            Column {
                width:scroll.availableWidth; spacing:12
                TabBar {
                    width:parent.width; enabled:!window.holding;currentIndex:window.tab==="breathing"?0:1
                    TabButton {text:"Breathing Purr";onClicked:{window.stopAll();window.tab="breathing";window.saveProfile()}}
                    TabButton {text:"Manual";onClicked:{window.stopAll();window.tab="manual";window.saveProfile()}}
                }
                Column {
                    width:parent.width;spacing:10;visible:window.tab==="breathing"
                    Text {width:parent.width;wrapMode:Text.WordWrap;text:"Hold with one finger; adjust with another. Breathing changes pulse spacing. Fixed pulse length; requested timing, not measured motor amplitude.";color:"#b7c9cb";font.pixelSize:13}
                    Canvas {
                        id:graph;width:parent.width;height:100
                        onPaint:{var ctx=getContext("2d");ctx.reset();ctx.fillStyle="#1d3036";ctx.fillRect(0,0,width,height);var points=Purr.curve(window.profile);
                            ctx.strokeStyle="#edc382";ctx.lineWidth=2;ctx.beginPath();for(var i=0;i<points.length;i++){var x=i*width/(points.length-1),y=height-10-points[i]*(height-20);if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y)}ctx.stroke();
                            ctx.strokeStyle="#eef5ed";ctx.beginPath();ctx.moveTo(window.purrStatus.breath_phase*width,0);ctx.lineTo(window.purrStatus.breath_phase*width,height);ctx.stroke()}
                    }
                    Text {width:parent.width;wrapMode:Text.WordWrap;color:"#eac17d";font.pixelSize:13;text:window.purrStatus.phase+" · "+(window.purrStatus.rate_hz||0).toFixed(1)+" Hz requested · "+(window.purrStatus.requested_ms||0).toFixed(1)+" ms on / "+(window.purrStatus.gap_ms===null?"paused":(window.purrStatus.gap_ms||0).toFixed(1)+" ms gap")+"\nObserved command rate: "+(window.purrStatus.command_hz||0).toFixed(1)+" Hz · skipped slots: "+(window.purrStatus.skipped_slots||0)}
                    Knob {objectName:"purr-rate";width:parent.width;label:"Purr rate · breath peak";unit:" Hz";number:window.profile.rate_hz;minimum:10;maximum:30;increment:.5;decimals:1;onEdited:window.editPurr("rate_hz",next)}
                    Button {text:"Try slower rhythm · 15 Hz";width:parent.width;onClicked:window.editPurr("rate_hz",15)}
                    Knob {objectName:"purr-breath";width:parent.width;label:"Breath length";unit:" s";number:window.profile.breath_ms/1000;minimum:2;maximum:6;increment:.1;decimals:1;onEdited:window.editPurr("breath_ms",Math.round(next*1000))}
                    Knob {objectName:"purr-depth";width:parent.width;label:"Breath depth";unit:"%";number:window.profile.depth*100;minimum:0;maximum:100;onEdited:window.editPurr("depth",next/100)}
                    CheckBox {id:purrAdvanced;text:"Advanced · pauses and variation"}
                    Column {width:parent.width;visible:purrAdvanced.checked;spacing:8
                        Knob {objectName:"purr-fullness";width:parent.width;label:"Fixed pulse length · backend may limit its effect";unit:" ms";number:window.profile.peak_ms;minimum:3;maximum:15;onEdited:window.editPurr("peak_ms",next)}
                        CheckBox {text:"Occasional trough pauses";checked:window.profile.pauses;onToggled:window.editPurr("pauses",checked)}
                        Knob {width:parent.width;label:"Pause duration";unit:" ms";number:window.profile.pause_ms;minimum:80;maximum:200;onEdited:window.editPurr("pause_ms",next)}
                        Knob {width:parent.width;label:"Breath variation";unit:"%";number:window.profile.variation*100;minimum:0;maximum:10;onEdited:window.editPurr("variation",next/100)}
                    }
                    Button {width:parent.width;text:"Save profile";onClicked:window.note=window.saveProfile()?"Profile saved":"Could not save profile"}
                    Button {objectName:"apply-profile";width:parent.width;text:"Apply && return to Pip";enabled:!window.holding&&labClock.canApply();onClicked:window.promote(false)}
                    Button {width:parent.width;text:"Restore original purr";enabled:!window.holding&&labClock.canApply();onClicked:window.promote(true)}
                }
                Column {
                width:parent.width;spacing:12;visible:window.tab==="manual"
                Row {
                    spacing:10; width:parent.width; enabled:!window.holding
                    ComboBox {
                        id:presets; width:260; height:44
                        model:["A · spaced / gentle","B · flutter","C · fine buzz","Continuous hold","Custom values"]
                        currentIndex:1
                        onActivated:{
                            if(currentIndex===0)window.configure({mode:"pulses",on_ms:8,off_ms:142,group_count:1,group_pause_ms:0})
                            else if(currentIndex===1)window.configure({mode:"pulses",on_ms:6,off_ms:59,group_count:1,group_pause_ms:0})
                            else if(currentIndex===2)window.configure({mode:"pulses",on_ms:5,off_ms:40,group_count:1,group_pause_ms:0})
                            else if(currentIndex===3)window.configure({mode:"continuous"})
                        }
                    }
                    Button { text:"Save values"; width:166; height:44; onClicked:window.note=labClock.save(window.settings)?"Values saved for next time":"Could not save values" }
                }
                Text {
                    width:parent.width; wrapMode:Text.WordWrap; color:"#e9c58c"; font.pixelSize:13
                    text:"Pulse timing is controllable. This backend ignores intensity/envelopes. Continuous mode uses 40 ms segments; release may finish the current pulse (up to 500 ms)."
                }
                ComboBox {
                    width:parent.width; enabled:!window.holding; height:42
                    model:["Pulse train","Continuous hold","Native periodic effect"]
                    currentIndex:window.settings.mode==="pulses"?0:window.settings.mode==="continuous"?1:2
                    delegate:ItemDelegate { width:parent.width; text:modelData; enabled:index!==2||window.periodic }
                    onActivated:window.edit("mode",currentIndex===0?"pulses":currentIndex===1?"continuous":"periodic")
                }
                Knob { objectName:"pulse-on"; width:parent.width; label:"Pulse on-time"; unit:" ms"; number:window.settings.on_ms; minimum:1; maximum:500; enabled:!window.holding&&window.settings.mode==="pulses"; onEdited:window.edit("on_ms",next) }
                Knob { width:parent.width; label:"Gap between pulses"; unit:" ms"; number:window.settings.off_ms; minimum:0; maximum:1000; enabled:!window.holding&&window.settings.mode==="pulses"; onEdited:window.edit("off_ms",next) }
                Text { width:parent.width; wrapMode:Text.WordWrap; color:"#afc1c5"; font.pixelSize:13; text:"Requested onset rate: "+(1000/Math.max(20,window.settings.on_ms+window.settings.off_ms)).toFixed(1)+" pulses/s. Minimum onset interval 20 ms; this is not the motor's carrier frequency." }
                Knob { width:parent.width; label:"Requested intensity"; number:window.settings.intensity; minimum:0; maximum:1; increment:.01; decimals:2; enabled:!window.holding; onEdited:window.edit("intensity",Math.round(next*100)/100) }
                Knob { width:parent.width; label:"Hold limit"; unit:" ms"; number:window.settings.max_hold_ms; minimum:1000; maximum:10000; increment:100; enabled:!window.holding; onEdited:window.edit("max_hold_ms",next) }
                CheckBox { objectName:"advanced-toggle"; text:"Advanced · groups, envelope, actuator"; checked:window.advanced; onToggled:window.advanced=checked }
                Column {
                    width:parent.width; spacing:8; visible:window.advanced
                    Knob { width:parent.width; label:"Pulses per group"; number:window.settings.group_count; minimum:1; maximum:20; enabled:!window.holding&&window.settings.mode==="pulses"; onEdited:window.edit("group_count",next) }
                    Knob { width:parent.width; label:"Extra gap after a group"; unit:" ms"; number:window.settings.group_pause_ms; minimum:0; maximum:2000; increment:10; enabled:!window.holding&&window.settings.mode==="pulses"; onEdited:window.edit("group_pause_ms",next) }
                    Knob { width:parent.width; label:"Envelope attack time"; unit:" ms"; number:window.settings.attack_ms; minimum:0; maximum:500; enabled:!window.holding; onEdited:window.edit("attack_ms",next) }
                    Knob { width:parent.width; label:"Envelope attack level"; number:window.settings.attack_intensity; minimum:0; maximum:1; increment:.01; decimals:2; enabled:!window.holding; onEdited:window.edit("attack_intensity",Math.round(next*100)/100) }
                    Knob { width:parent.width; label:"Envelope fade time"; unit:" ms"; number:window.settings.fade_ms; minimum:0; maximum:500; enabled:!window.holding; onEdited:window.edit("fade_ms",next) }
                    Knob { width:parent.width; label:"Envelope fade level"; number:window.settings.fade_intensity; minimum:0; maximum:1; increment:.01; decimals:2; enabled:!window.holding; onEdited:window.edit("fade_intensity",Math.round(next*100)/100) }
                    Knob { width:parent.width; label:window.periodic?"Native period":"Native period · unsupported"; unit:" ms"; number:window.settings.period_ms; minimum:20; maximum:1000; enabled:!window.holding&&window.periodic&&window.settings.mode==="periodic"; onEdited:window.edit("period_ms",next) }
                    ComboBox {
                        width:parent.width; enabled:!window.holding&&effect.availableActuators.length>1
                        model:{var names=[];for(var i=0;i<effect.availableActuators.length;i++)names.push(effect.availableActuators[i].name);return names}
                        currentIndex:window.actuatorIndex
                        onActivated:{window.stopAll();window.actuatorIndex=currentIndex;effect.actuator=effect.availableActuators[currentIndex];effect.actuator.enabled=window.localEnabled}
                    }
                    CheckBox { text:"Actuator enabled for this app"; checked:window.localEnabled; enabled:!window.holding; onToggled:{window.localEnabled=checked;if(window.available)effect.availableActuators[window.actuatorIndex].enabled=checked} }
                    Text { width:parent.width; wrapMode:Text.WordWrap; font.pixelSize:13; color:"#aab9bd"; text:"Available: "+window.available+" · system allows: "+labClock.systemAllowed+"\nEnvelope reported: "+window.envelope+" · native period: "+window.periodic+"\nZero intensity is always silent. Positive values may feel identical." }
                }
                }
                Item { width:1; height:12 }
            }
        }
        Rectangle {
            x:12; y:page.height-155; width:456; height:155; color:"#121a20"
            Text {
                x:10; y:0; width:436; height:39; wrapMode:Text.WordWrap; color:window.fault!==""?"#ffb19d":"#c2ced0"; font.pixelSize:13
                text:window.fault!==""?window.fault:window.holding?(window.elapsedMs/1000).toFixed(1)+" s · "+window.pulseCount+" commands · "+(window.intervalMean?window.intervalMean.toFixed(1)+" ms mean onset":"single effect"):window.note
            }
            Rectangle {
                objectName:"hold-pad"; x:10; y:46; width:340; height:82; radius:22
                color:window.holding?"#e4bb78":window.allowed?"#cce5df":"#657277"
                Text { anchors.centerIn:parent; text:window.holding?"RELEASE TO STOP":window.tab==="breathing"?"HOLD TO PURR":window.settings.mode==="pulses"?"HOLD TO PURR":"HOLD TO VIBRATE"; color:"#102027"; font.pixelSize:20; font.bold:true }
                MultiPointTouchArea {
                    enabled:window.tab==="breathing"
                    anchors.fill:parent;minimumTouchPoints:1;maximumTouchPoints:1;mouseEnabled:true
                    touchPoints:[TouchPoint{id:holdPoint}]
                    onPressed:window.begin()
                    onReleased:window.endHold()
                    onCanceled:window.stopAll()
                    onUpdated:if(holdPoint.pressed&&(holdPoint.x<0||holdPoint.y<0||holdPoint.x>width||holdPoint.y>height))window.stopAll()
                }
                MouseArea {
                    anchors.fill:parent;enabled:window.tab==="manual";visible:enabled;preventStealing:true
                    onPressed:window.begin()
                    onReleased:window.endHold()
                    onCanceled:window.stopAll()
                    onExited:if(pressed)window.stopAll()
                }
            }
            Button { objectName:"stop-pad"; x:360; y:46; width:86; height:82; text:"STOP"; onPressed:window.stopAll() }
        }
    }
}
