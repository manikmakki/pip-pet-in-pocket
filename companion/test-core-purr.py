#!/usr/bin/env python3
"""Compare the portable purr with the original JS, including output commands."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_core_support import compare_json

ROOT = Path(__file__).resolve().parent
REFERENCE = '''const P=require(process.argv[1]),s=JSON.parse(require('fs').readFileSync(0,'utf8'));
const p=P.create(s.profile||{},0,{kind:s.lab?'lab':'pip',seed:s.seed||1}),result=[];
for(const step of s.steps){const now=step.now,op=step.op||'advance';let actions=[],accepted=null;
if(op==='advance')actions=P.advance(p,now,step.allowed!==false);
else if(op==='sustain')accepted=P.sustain(p,now);
else if(op==='release')P.release(p,now);
else if(op==='stop')actions=P.stop(p,step.reason||'stopped');
else if(op==='update')P.update(p,step.patch,now);
if(step.sample!==false)result.push({actions,accepted,status:P.stats(p,now)});}
process.stdout.write(JSON.stringify(result));'''

class PurrTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='pip-purr-')
        cls.binary = str(Path(cls.tmp.name)/'replay')
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror',str(ROOT/'core/purr-replay.cpp'),str(ROOT/'core/purr.cpp'),'-o',cls.binary],check=True)
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def replay(self, steps, **kwargs):
        data=json.dumps(dict(steps=steps,**kwargs))
        actual=subprocess.run([self.binary],input=data,text=True,capture_output=True,check=True)
        expected=subprocess.run(['node','-e',REFERENCE,str(ROOT/'fairphone/purr.js')],input=data,text=True,capture_output=True,check=True)
        a,e=json.loads(actual.stdout),json.loads(expected.stdout)
        compare_json(self,a,e,absolute=1e-8)
        return a
    def ticks(self,end,step=5): return [dict(now=t) for t in range(0,end+1,step)]
    def test_full_breaths_and_legacy(self):
        for profile in ({},{'version':1},{'depth':0,'rate_hz':30,'peak_ms':15},{'depth':1,'variation':.1}):
            self.replay(self.ticks(20000),profile=profile,lab=True,seed=123)
    def test_contact_lease_release_and_cap(self):
        steps=[]
        for t in range(0,12001,5):
            if t%100==0: steps.append(dict(now=t,op='sustain'))
            steps.append(dict(now=t))
        steps += [dict(now=12010,op='release'),dict(now=12020,op='sustain'),dict(now=12025)]
        a=self.replay(steps)
        self.assertEqual(a[-4]['status']['phase'],'limit')
        self.assertTrue(a[-2]['accepted'])
        self.replay(self.ticks(200)+[dict(now=200,op='release')]+[dict(now=t) for t in range(205,701,5)]+[dict(now=700,op='sustain'),dict(now=705),dict(now=2000,op='sustain')])
    def test_stalls_live_changes_and_stops(self):
        steps=self.ticks(1000)+[dict(now=1000,op='update',patch=dict(rate_hz=30,peak_ms=15,breath_ms=2000,pauses=False,variation=.1))]
        steps += [dict(now=t) for t in range(1005,6000,5)]
        steps += [dict(now=15000),dict(now=15005,allowed=False),dict(now=20000)]
        self.replay(steps,lab=True)
        a=self.replay(self.ticks(200)+[dict(now=500),dict(now=1000000)])
        self.assertFalse(a[-1]['status']['engaged'])
        self.replay(self.ticks(200)+[dict(now=201,op='stop',reason='background'),dict(now=205),dict(now=400)])
    def test_reject_invalid_profiles_and_backwards_clock(self):
        for profile in ({'rate_hz':9},{'peak_ms':16},{'pauses':1},{'version':3},{'foo':1},{'peak_ms':True}):
            result=subprocess.run([self.binary],input=json.dumps(dict(profile=profile,steps=[])),text=True,capture_output=True)
            self.assertNotEqual(result.returncode,0)
        result=subprocess.run([self.binary],input=json.dumps(dict(steps=[dict(now=20),dict(now=10)])),text=True,capture_output=True)
        self.assertNotEqual(result.returncode,0)

if __name__=='__main__': unittest.main()
