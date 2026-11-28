const assert=require('node:assert/strict');
const P=require('./pattern.js');let cases=0;
function test(name,run){run();cases++;process.stdout.write('PASS '+name+'\n');}
test('flutter duration/interval and live release',()=>{
 const s=P.create({},0);assert.equal(P.advance(s,0,true)[0].duration_ms,6);
 assert.equal(P.advance(s,5,true).length,0);assert.equal(P.advance(s,6,true)[0].operation,'stop');
 assert.equal(P.advance(s,64,true).length,0);assert.equal(P.advance(s,65,true)[0].operation,'start');
 assert.equal(P.stop(s)[0].operation,'stop');assert.equal(P.advance(s,130,true).length,0);
});
test('held motor stops at selected limit without a release event',()=>{
 const s=P.create({mode:'continuous',max_hold_ms:2000},0);
 assert.equal(P.advance(s,0,true)[0].duration_ms,40);
 for(let t=40;t<2000;t+=40) assert.equal(P.advance(s,t,true).find(a=>a.operation==='start').duration_ms,40);
 assert.equal(P.advance(s,2000,true)[0].operation,'stop');assert.equal(s.held,false);
});
test('continuous release never leaves a long motor call in flight',()=>{
 const s=P.create({mode:'continuous',max_hold_ms:10000},0);
 assert.equal(P.advance(s,0,true)[0].duration_ms,40);P.stop(s);
 assert.equal(P.advance(s,500,true).length,0);
});
test('background and unavailable actuator stop ongoing playback',()=>{
 const s=P.create({mode:'continuous'},0);P.advance(s,0,true);
 assert.equal(P.advance(s,100,false)[0].operation,'stop');assert.equal(s.held,false);
});
test('group pause occurs after the requested number of pulses',()=>{
 const s=P.create({on_ms:5,off_ms:45,group_count:2,group_pause_ms:100},0);
 P.advance(s,0,true);P.advance(s,50,true);assert.equal(s.next,200);
 assert.equal(P.advance(s,199,true).filter(a=>a.operation==='start').length,0);
 assert.equal(P.advance(s,200,true).filter(a=>a.operation==='start').length,1);
});
test('native API envelope/intensity/period variables retained and bounded',()=>{
 const s=P.create({mode:'periodic',intensity:.08,period_ms:25,attack_ms:300,fade_ms:200,attack_intensity:.01,fade_intensity:.02},0);
 const a=P.advance(s,0,true)[0];assert.equal(a.period_ms,25);assert.equal(a.intensity,.08);
 assert.equal(a.attack_ms,300);assert.equal(a.fade_ms,200);assert.equal(a.attack_intensity,.01);
});
test('scheduler limits overload and skips missed pulses',()=>{
 const s=P.create({on_ms:1,off_ms:0},0);P.advance(s,0,true);assert.equal(s.next,20);
 assert.equal(P.advance(s,1000,true).filter(a=>a.operation==='start').length,1);assert.equal(s.next,1020);
});
test('bad settings rejected before reaching the actuator',()=>{
 for(const bad of [{mode:'raw'},{on_ms:0},{off_ms:-1},{intensity:NaN},{intensity:true},{period_ms:Infinity},{max_hold_ms:100000},{group_count:1.5},{arbitrary:1}]) assert.throws(()=>P.validate(bad));
});
test('separate presses do not share pending effects or a deadline',()=>{
 const a=P.create({},0);P.advance(a,0,true);P.stop(a);
 const b=P.create({on_ms:8,off_ms:142},100);assert.equal(P.advance(b,100,true)[0].duration_ms,8);assert.equal(b.count,1);
});
test('zero requested intensity remains zero, not a truthy default',()=>{
 assert.equal(P.advance(P.create({intensity:0},0),0,true)[0].intensity,0);
});
process.stdout.write(cases+' motor pattern tests passed\n');
