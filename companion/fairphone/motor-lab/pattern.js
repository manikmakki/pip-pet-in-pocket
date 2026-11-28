// Shared by QML and the clock-controlled Node tests. No timers or hardware here.
var defaults = {mode:'pulses', on_ms:6, off_ms:59, intensity:0.2,
    attack_ms:0, attack_intensity:0, fade_ms:0, fade_intensity:0,
    period_ms:100, group_count:1, group_pause_ms:0, max_hold_ms:5000};
var limits = {on_ms:[1,500], off_ms:[0,1000], intensity:[0,1],
    attack_ms:[0,500], attack_intensity:[0,1], fade_ms:[0,500], fade_intensity:[0,1],
    period_ms:[20,1000], group_count:[1,20], group_pause_ms:[0,2000], max_hold_ms:[1000,10000]};
function validate(input) {
    if (!input || typeof input!=='object') throw new Error('Expected motor settings');
    var result={},key;
    for(key in input) if(!(key in defaults)) throw new Error('Unknown setting: '+key);
    for(key in defaults) {
        var value=key in input?input[key]:defaults[key];
        if(key==='mode') {
            if(['pulses','continuous','periodic'].indexOf(value)<0) throw new Error('Invalid mode');
        } else {
            if(typeof value!=='number'||!isFinite(value)||value<limits[key][0]||value>limits[key][1]) throw new Error('Invalid '+key);
            if(key.indexOf('intensity')<0&&Math.floor(value)!==value) throw new Error('Use whole milliseconds/counts');
        }
        result[key]=value;
    }
    return result;
}
function create(input,now) {
    var config=validate(input);
    return {config:config,held:true,started:now,deadline:now+config.max_hold_ms,
        next:now,end:0,running:false,count:0,group:0,lastStart:null,intervals:[],reason:''};
}
function stop(state,reason) {
    if(!state)return [];
    var actions=state.running?[{operation:'stop'}]:[];
    state.held=false;state.running=false;state.reason=reason||'Released';return actions;
}
function advance(state,now,allowed) {
    if(!state||!state.held)return [];
    if(!allowed)return stop(state,'Unavailable or background');
    if(now>=state.deadline)return stop(state,'Hold limit reached; release before starting again');
    var actions=[],p=state.config;
    if(state.running&&now>=state.end){actions.push({operation:'stop'});state.running=false;}
    if(now<state.next)return actions;
    if(state.running){actions.push({operation:'stop'});state.running=false;}
    // The installed HFD plugin cannot cancel a vibration already submitted to
    // the motor. Bound continuous chunks so release/background never leaves a
    // multi-second command in flight. Pulse on-times are already <=500 ms.
    var duration=Math.min(p.mode==='pulses'?p.on_ms:p.mode==='continuous'?40:500,state.deadline-now);
    if(state.lastStart!==null){state.intervals.push(now-state.lastStart);if(state.intervals.length>128)state.intervals.shift();}
    state.lastStart=now;state.count++;state.running=true;state.end=now+duration;
    var interval=Math.max(20,p.on_ms+p.off_ms);
    state.group++;
    if(state.group>=p.group_count){state.group=0;interval+=p.group_pause_ms;}
    // Never catch up late pulses in a burst.
    state.next=p.mode==='pulses'?now+interval:now+duration;
    actions.push({operation:'start',duration_ms:duration,intensity:p.intensity,
        attack_ms:Math.min(p.attack_ms,duration),attack_intensity:p.attack_intensity,
        fade_ms:Math.min(p.fade_ms,duration),fade_intensity:p.fade_intensity,
        period_ms:p.mode==='periodic'?p.period_ms:-1});
    return actions;
}
function stats(state,now) {
    if(!state)return {holding:false,pulses:0,elapsed_ms:0,mean_interval_ms:0,reason:'Ready'};
    var sum=0;for(var i=0;i<state.intervals.length;i++)sum+=state.intervals[i];
    return {holding:state.held,pulses:state.count,elapsed_ms:Math.min(now-state.started,state.config.max_hold_ms),
        mean_interval_ms:state.intervals.length?sum/state.intervals.length:0,reason:state.reason};
}
if(typeof module!=='undefined') module.exports={defaults:defaults,validate:validate,create:create,advance:advance,stop:stop,stats:stats};
