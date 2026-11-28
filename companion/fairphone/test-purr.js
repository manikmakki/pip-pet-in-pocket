const assert=require('node:assert/strict'),P=require('./purr.js');let count=0;
function test(name,run){run();count++;console.log('PASS '+name);}
function run(s,a,b,step=5,allowed=true){let events=[];for(let t=a;t<b;t+=step)for(const e of P.advance(s,t,allowed))if(e.operation==='start')events.push({...e,at:t});return events;}
const steady={depth:0,variation:0,pauses:false};
test('profile validation rejects unknown, nonfinite, boolean numeric and bad bounds',()=>{
 for(const x of [{rate_hz:9},{peak_ms:16},{depth:NaN},{breath_ms:Infinity},{pauses:1},{version:3},{foo:1},{peak_ms:true}])assert.throws(()=>P.validate(x));
 assert.deepEqual(P.validate({}),P.defaults);
});
for(const rate of [10,15,20,25,30])test('anchored '+rate+'Hz cadence survives 5ms quantization',()=>{
 const s=P.create({...steady,rate_hz:rate},0),events=run(s,0,5000).filter(e=>e.at>300);
 const actual=1000*(events.length-1)/(events.at(-1).at-events[0].at);assert.ok(Math.abs(actual-rate)<.1);
 assert.equal(s.skipped,0);assert.ok(events.every(e=>e.duration_ms>=1&&e.duration_ms<=15));
});
test('cadence curve has asymmetric rise, fixed trough floor, and requested peak',()=>{
 const curve=P.curve({rate_hz:25,depth:.67,variation:0});assert.ok(Math.abs(curve[0]*30-11.6)<1e-10);assert.ok(Math.abs(curve[32]*30-25)<1e-10);assert.ok(Math.abs(curve[80]-curve[0])<1e-10);
});
test('legacy profiles retain width modulation until explicitly upgraded',()=>{
 const legacy=P.validate({version:1,variation:0});assert.equal(legacy.version,1);assert.equal(P.upgrade(legacy).version,2);
 const curve=P.curve(legacy);assert.ok(Math.abs(curve[0]-.33)<1e-10);assert.ok(Math.abs(curve[32]-1)<1e-10);
 const s=P.create(legacy,0),e=run(s,0,4000);assert.ok(new Set(e.map(v=>v.duration_ms)).size>3);
});
test('cadence breath changes spacing while pulse duration stays fixed',()=>{
 const s=P.create({peak_ms:9,rate_hz:25,depth:1,variation:0,pauses:false},0),e=run(s,0,4000);
 assert.ok(e.every(v=>v.duration_ms===9));const gaps=e.slice(1).map((v,i)=>v.at-e[i].at);
 assert.ok(Math.max(...gaps)>150);assert.ok(Math.min(...gaps)<=45);
});
test('100 percent depth starts promptly without sub-threshold pulse widths',()=>{
 for(const depth of [.95,.99,1]){const s=P.create({depth,variation:0,pauses:false},0),e=run(s,0,600);
  assert.ok(e.length>=2);assert.ok(e[0].at<=10);assert.ok(e.every(v=>v.duration_ms===9));
  assert.ok(P.stats(s,600).rate_hz>=5);}
});
test('zero depth stays steady through an enabled pause cycle',()=>{
 const s=P.create({depth:0,variation:0,pauses:true},0),e=run(s,0,8000);assert.ok(e.every(v=>v.duration_ms===9));
 assert.ok(P.curve({depth:0}).every(v=>Math.abs(v-P.defaults.rate_hz/30)<1e-10));
});
test('second breath has a short silent trough pause within its nominal period',()=>{
 const s=P.create({breath_ms:4000,variation:0},0),e=run(s,0,8000);assert.ok(s.pause);assert.equal(s.cycleIndex,1);
 assert.ok(!e.some(v=>v.at>=7920&&v.at<=7955));P.advance(s,8000,true);assert.equal(s.cycleIndex,2);assert.ok(s.breathPhase<.001);
});
test('seeded whole-breath variation repeats and preserves hard width bounds',()=>{
 function replay(){const s=P.create({peak_ms:15,depth:0,variation:.1},0,{seed:123});return run(s,0,20000);}
 assert.deepEqual(replay(),replay());assert.ok(replay().every(e=>e.duration_ms<=15));
});
test('cadence variation stays bounded and leaves fixed pulse width untouched',()=>{
 const s=P.create({rate_hz:30,peak_ms:9,depth:1,variation:.1,pauses:false},0,{seed:984});
 for(let t=0;t<19000;t+=5){for(const e of P.advance(s,t,true))if(e.operation==='start')assert.equal(e.duration_ms,9);
  const r=P.stats(s,t).rate_hz;assert.ok(r>=0&&r<=30);if(t>=150)assert.ok(r>=5);}
});
test('advanced controls apply on next breath only',()=>{
 const s=P.create({variation:0},0);run(s,0,1000);P.update(s,{pauses:false,variation:.1},1000);assert.equal(s.advanced.variation,0);
 run(s,1000,4100);assert.equal(s.advanced.variation,.1);assert.equal(s.advanced.pauses,false);
});
test('live controls blend without resetting pulse or breath phase',()=>{
 const s=P.create({...steady,rate_hz:20},0);run(s,0,1000);P.update(s,{rate_hz:30,breath_ms:2000,peak_ms:15},1000);
 const phase=s.breathPhase;P.advance(s,1005,true);assert.ok(s.breathPhase>phase);assert.ok(s.effective.rate_hz>20&&s.effective.rate_hz<21);
 run(s,1010,1255);assert.equal(s.effective.rate_hz,30);assert.equal(s.effective.peak_ms,15);
});
test('long stalls skip slots and never burst or reconstruct offline output',()=>{
 const s=P.create(steady,0);run(s,0,500);const actions=P.advance(s,5000,true);assert.equal(actions.filter(e=>e.operation==='start').length,1);assert.ok(s.skipped>100);
 assert.equal(P.advance(s,10000000,true).filter(e=>e.operation==='start').length,0);assert.equal(s.reason,'limit');
});
test('irregular tick cadence preserves mean rate',()=>{
 const s=P.create(steady,0);let e=[];for(let t=0;t<5000;t+=t%3?7:4)for(const a of P.advance(s,t,true))if(a.operation==='start'&&t>300)e.push(t);
 assert.ok(Math.abs(1000*(e.length-1)/(e.at(-1)-e[0])-P.defaults.rate_hz)<.15);
});
test('ordinary release eases cadence for180ms then remains silent',()=>{
 const s=P.create(steady,0);run(s,0,1000);P.release(s,1000);const e=run(s,1000,1500);
 assert.ok(e.some(v=>v.at>1000));assert.ok(e.every(v=>v.at<1180&&v.duration_ms===9));assert.equal(P.stats(s,1500).engaged,false);
});
test('stroke lease expiry fades from its deadline, even after a stalled timer',()=>{
 const s=P.create(steady,0,{kind:'pip'});run(s,0,200);assert.ok(P.stats(s,300).engaged);assert.equal(P.advance(s,500,true).filter(e=>e.operation==='start').length,0);
});
test('renewed strokes preserve phase and original deadline across silent gaps',()=>{
 const s=P.create({...steady,breath_ms:4000},0,{kind:'pip'});run(s,0,200);P.release(s,200);run(s,200,700);const phase=s.breathPhase;
 P.sustain(s,700);assert.ok(s.breathPhase>=phase);assert.equal(s.started,0);assert.equal(s.deadline,10000);
});
test('one second of idle starts a new bout',()=>{
 const s=P.create(steady,0,{kind:'pip'});run(s,0,200);P.release(s,200);P.sustain(s,1300);assert.equal(s.started,1300);assert.equal(s.breathPhase,0);
});
test('ten-second production cap latches through lease expiry and renewed contact',()=>{
 const s=P.create(steady,0,{kind:'pip'});for(let t=0;t<=10500;t+=5){if(t%100===0)P.sustain(s,t);P.advance(s,t,true);}
 assert.equal(s.reason,'limit');assert.equal(P.sustain(s,12000),false);assert.equal(s.started,0);
 P.release(s,12010);assert.ok(P.sustain(s,12020));assert.equal(s.started,12020);assert.equal(s.deadline,22020);
});
test('lab cap20s and final command clipped to deadline',()=>{
 const s=P.create({...steady,peak_ms:15},0);P.advance(s,19997,true);const actions=P.advance(s,19999,true);assert.ok(actions.every(e=>e.operation!=='start'||e.duration_ms<=1));
 assert.equal(P.advance(s,20000,true).filter(e=>e.operation==='start').length,0);assert.equal(s.reason,'limit');
});
test('safety stop submits no later output but preserves bounded self-vibration mask',()=>{
 const s=P.create(steady,0);run(s,0,201);assert.ok(P.stats(s,201).masked);P.stop(s,'background');assert.deepEqual(P.advance(s,205,true),[]);
 assert.ok(P.stats(s,205).masked);assert.equal(P.stats(s,400).masked,false);
});
test('unavailable backend stops without emitting any pulse',()=>{
 const s=P.create({},0);assert.ok(P.advance(s,0,false).every(e=>e.operation==='stop'));assert.equal(s.reason,'unavailable');
});
console.log(count+' breathing purr tests passed');
