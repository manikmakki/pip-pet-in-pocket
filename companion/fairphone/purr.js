// Shared, hardware-free breathing purr. Times are monotonic milliseconds.
var defaults={version:2,rate_hz:24.5,peak_ms:9,breath_ms:3700,depth:1,pauses:true,pause_ms:120,variation:.05};
var legacyDefaults={version:1,rate_hz:25,peak_ms:9,breath_ms:4000,depth:.67,pauses:true,pause_ms:120,variation:.05};
var ranges={rate_hz:[10,30],peak_ms:[3,15],breath_ms:[2000,6000],depth:[0,1],pause_ms:[80,200],variation:[0,.1]};
function validate(input){
    if(!input||typeof input!=='object'||Array.isArray(input))throw Error('Expected purr profile');
    var p={},k,fallback=input.version===1?legacyDefaults:defaults;
    for(k in input)if(!(k in defaults))throw Error('Unknown purr setting: '+k);
    for(k in defaults){var v=k in input?input[k]:fallback[k];
        if(k==='version'){if(v!==1&&v!==2)throw Error('Unsupported purr profile');}
        else if(k==='pauses'){if(typeof v!=='boolean')throw Error('Invalid pauses');}
        else if(typeof v!=='number'||!isFinite(v)||v<ranges[k][0]||v>ranges[k][1])throw Error('Invalid '+k);
        p[k]=v;
    }return p;
}
function upgrade(input){var p=validate(input);p.version=2;return p;}
function smooth(x){x=Math.max(0,Math.min(1,x));return x*x*(3-2*x);}
function random(s){s.rng=(Math.imul(s.rng,1664525)+1013904223)>>>0;return s.rng/4294967296;}
function cycle(s){
    s.advanced={pauses:s.target.pauses,pause_ms:s.target.pause_ms,variation:s.target.variation};
    var v=s.advanced.variation;s.previousPeak=s.peakScale||1;
    s.peakScale=1+(random(s)*2-1)*v;s.durationScale=1+(random(s)*2-1)*v;
    s.pause=s.advanced.pauses&&s.cycleIndex===s.nextPause;
    if(s.pause)s.nextPause+=2+Math.floor(random(s)*2);
}
function create(input,now,options){
    options=options||{};var p=validate(input),kind=options.kind||'lab';
    if(kind!=='lab'&&kind!=='pip')throw Error('Invalid purr owner');
    var s={target:p,from:p,effective:p,blendAt:now,last:now,started:now,deadline:now+(kind==='lab'?20000:10000),
        kind:kind,rng:(options.seed===undefined?1:options.seed)>>>0,cycleIndex:0,nextPause:1,breathPhase:0,pulsePhase:1,
        held:true,contact:true,rearm:false,ended:false,reason:'',lease:kind==='pip'?now+260:Infinity,
        lastContact:now,attackAt:now,attackFrom:0,releaseAt:null,releaseFrom:0,pulseEnd:0,maskUntil:0,
        pulses:0,skipped:0,quiet:0,lastPulse:null,intervals:[]};cycle(s);return s;
}
function effective(s,now){
    var t=smooth((now-s.blendAt)/250),p={},k;
    for(k in defaults)p[k]=(k==='rate_hz'||k==='peak_ms'||k==='breath_ms'||k==='depth')?s.from[k]+(s.target[k]-s.from[k])*t:s.target[k];
    return p;
}
function integrate(s,now){
    if(now<s.last)throw Error('Purr clock moved backwards');
    // Small integration steps preserve phase through live changes; bounded bout
    // duration means this never reconstructs an unbounded offline history.
    var finish=Math.min(now,s.deadline),at=s.last;
    while(at<finish){var end=Math.min(finish,at+10),a=effective(s,at),b=effective(s,end),dt=end-at;
        var before=rate(s,a,s.breathPhase,at);
        s.breathPhase+=dt*2/((a.breath_ms+b.breath_ms)*s.durationScale);
        while(s.breathPhase>=1-1e-10){s.breathPhase=Math.max(0,s.breathPhase-1);s.cycleIndex++;cycle(s);}
        s.pulsePhase+=dt*(before+rate(s,b,s.breathPhase,end))/2000;
        at=end;
    }s.last=now;s.effective=effective(s,now);
}
function attack(s,now){return s.attackFrom+(1-s.attackFrom)*smooth((now-s.attackAt)/150);}
function engagement(s,now){
    var release=s.releaseAt;
    if(release===null&&now>=s.lease){release=s.lease;s.releaseAt=release;s.releaseFrom=attack(s,release);}
    return release===null?attack(s,now):s.releaseFrom*(1-smooth((now-release)/180));
}
function release(s,now){
    if(!s)return;integrate(s,now);var value=engagement(s,now);s.contact=false;s.held=false;
    if(s.reason==='limit')s.rearm=true;
    if(s.releaseAt===null){s.releaseAt=now;s.releaseFrom=value;}
}
function sustain(s,now){
    if(!s)return false;
    if((s.reason==='limit'||now>=s.deadline)&&s.contact&&!s.rearm){stop(s,'limit');return false;}
    if(s.ended||now-s.lastContact>=1000||now>=s.deadline){
        if(s.ended&&s.reason!=='limit')return false;
        var fresh=create(s.target,now,{kind:s.kind,seed:s.rng}),tail=s.maskUntil;
        for(var k in fresh)s[k]=fresh[k];s.maskUntil=Math.max(tail,s.maskUntil);
    }else{integrate(s,now);var value=engagement(s,now);
        if(s.releaseAt!==null){s.attackAt=now;s.attackFrom=value;s.releaseAt=null;}}
    s.contact=true;s.held=true;s.rearm=false;s.lastContact=now;s.lease=s.kind==='pip'?now+260:Infinity;return true;
}
function update(s,patch,now){
    var p={},k;for(k in s.target)p[k]=s.target[k];for(k in patch)p[k]=patch[k];p=validate(p);
    integrate(s,now);s.from=s.effective;s.target=p;s.blendAt=now;
}
function shape(s,phase,p){
    var pauseFraction=s.pause&&p.depth>0?Math.min(.2,s.advanced.pause_ms/(p.breath_ms*s.durationScale)):0;
    var active=1-pauseFraction,x=Math.min(1,phase/active),wave;
    if(x<.4)wave=.5-.5*Math.cos(Math.PI*x/.4);
    else wave=.5+.5*Math.cos(Math.PI*(x-.4)/.6);
    var value=1-p.depth+p.depth*wave;
    if(pauseFraction&&phase>=active){var q=(phase-active)/pauseFraction;
        value=(1-p.depth)*(q<1/3?1-smooth(q*3):q<2/3?0:smooth((q-2/3)*3));}
    return Math.max(0,value);
}
function pauseGain(s,phase,p){
    if(!s.pause||p.depth===0)return 1;
    var fraction=Math.min(.2,s.advanced.pause_ms/(p.breath_ms*s.durationScale)),q=(phase-(1-fraction))/fraction;
    return q<0?1:q<1/3?1-smooth(q*3):q<2/3?0:smooth((q-2/3)*3);
}
function rate(s,p,phase,now){
    if(p.version===1)return p.rate_hz;
    var factor=s.previousPeak+(s.peakScale-s.previousPeak)*smooth(phase/.1),peak=Math.max(5,Math.min(30,p.rate_hz*factor));
    // Depth changes cadence, never pulse width. Keep a perceptible trough;
    // only explicit pause windows or engagement release can reach silence.
    return (5+(peak-5)*shape(s,phase,p))*pauseGain(s,phase,p)*engagement(s,now);
}
function width(s,now){
    if(s.effective.version===2)return engagement(s,now)>0&&pauseGain(s,s.breathPhase,s.effective)>0?s.effective.peak_ms:0;
    var p=s.effective,factor=s.previousPeak+(s.peakScale-s.previousPeak)*smooth(s.breathPhase/.1);
    return Math.max(0,Math.min(15,p.peak_ms*factor*shape(s,s.breathPhase,p)*engagement(s,now)));
}
function stop(s,reason){if(!s)return [];s.ended=true;s.held=false;s.reason=reason||'stopped';return [{operation:'stop'}];}
function advance(s,now,allowed){
    if(!s||s.ended)return [];
    if(!allowed)return stop(s,'unavailable');
    if(now>=s.deadline)return stop(s,'limit');
    integrate(s,now);var actions=[];
    if(s.pulseEnd&&now>=s.pulseEnd){actions.push({operation:'stop'});s.pulseEnd=0;}
    if(s.pulsePhase<1)return actions;
    if(s.effective.version===2&&engagement(s,now)===0){s.quiet++;return actions;}
    var slots=Math.floor(s.pulsePhase);s.pulsePhase-=slots;s.skipped+=slots-1;
    var duration=Math.min(Math.round(width(s,now)),Math.floor(s.deadline-now));
    if(duration<1){s.quiet++;return actions;}
    if(s.pulseEnd)actions.push({operation:'stop'});
    s.pulseEnd=now+duration;s.maskUntil=Math.max(s.maskUntil,s.pulseEnd+120);
    if(s.lastPulse!==null){s.intervals.push(now-s.lastPulse);if(s.intervals.length>200)s.intervals.shift();}
    s.lastPulse=now;s.pulses++;
    actions.push({operation:'start',duration_ms:duration});return actions;
}
function stats(s,now){
    if(!s)return {engaged:false,holding:false,masked:false,remaining_bound_ms:0,phase:'idle',pulses:0,skipped_slots:0,quiet_slots:0,command_hz:0};
    var value=s.ended?0:engagement(s,now),sum=0;
    for(var i=0;i<s.intervals.length;i++)sum+=s.intervals[i];
    var w=s.ended?0:width(s,now),hz=s.ended?0:rate(s,s.effective,s.breathPhase,now);
    return {engaged:value>0&&!s.ended,holding:s.held&&!s.ended,masked:now<s.maskUntil,
        remaining_bound_ms:Math.max(0,s.pulseEnd-now),mask_remaining_ms:Math.max(0,s.maskUntil-now),
        phase:s.ended?s.reason:value===0?'quiet':s.releaseAt!==null?'fading':s.pause&&s.effective.depth>0&&s.breathPhase>1-s.advanced.pause_ms/(s.effective.breath_ms*s.durationScale)?'pause':s.breathPhase<.4?'rising':'falling',
        breath_phase:s.breathPhase,cycle:s.cycleIndex,pause_cycle:s.pause,requested_ms:w,gap_ms:hz>0?1000/hz-w:null,
        rate_hz:hz,peak_rate_hz:s.effective.rate_hz,modulation:s.effective.version===1?'pulse-width':'cadence',pulses:s.pulses,skipped_slots:s.skipped,quiet_slots:s.quiet,
        command_hz:sum?1000*s.intervals.length/sum:0,elapsed_ms:now-s.started,profile:s.target};
}
function curve(profile){var p=validate(profile),s=create(p,0,{seed:1}),points=[];s.peakScale=1;s.previousPeak=1;s.pause=false;
    for(var i=0;i<=80;i++)points.push(p.version===1?shape(s,i/80,p):(5+(p.rate_hz-5)*shape(s,i/80,p))/30);return points;}
if(typeof module!=='undefined')module.exports={defaults:defaults,validate:validate,upgrade:upgrade,create:create,update:update,sustain:sustain,release:release,stop:stop,advance:advance,stats:stats,curve:curve};
