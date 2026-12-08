#!/usr/bin/env python3
"""Exact portable/reference observation events, snapshots and filter traces."""
import json
from pathlib import Path
import random
import subprocess
import tempfile
import unittest
from perception import Perception
from test_core_support import compare_json

ROOT=Path(__file__).resolve().parent

def obs(now,value,kind='light',source='android.light',**extra):
    return dict(op='ingest',now=now,observation=dict(source=source,kind=kind,at=now,value=value,confidence=.9,simulated=False,**extra))

def reference(spec):
    p=Perception(spec.get('config'));results=[]
    for c in spec['steps']:
        t=c['now'];op=c['op']
        events=p.ingest(c['observation'],t) if op=='ingest' else p.tick(t) if op=='tick' else []
        results.append(dict(events=events,snapshot=p.snapshot(t),trace=p.drain_trace()))
    return results

class PerceptionCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='pip-perception-core-');cls.binary=str(Path(cls.tmp.name)/'replay')
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror',str(ROOT/'core/perception-replay.cpp'),str(ROOT/'core/perception.cpp'),'-o',cls.binary],check=True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def run_spec(self,steps,**kwargs):
        spec=dict(steps=steps,**kwargs);p=subprocess.run([self.binary],input=json.dumps(spec),capture_output=True,text=True,check=True)
        a=json.loads(p.stdout);compare_json(self,a,reference(spec),absolute=1e-9);return a
    def test_persistence_hysteresis_disproval_and_cooldown(self):
        self.run_spec([obs(100,.3),obs(101,.6),obs(101.59,.6),obs(101.6,.3),obs(102,.7),dict(op='tick',now=102.6),
            obs(103,.3),dict(op='tick',now=103.7),dict(op='tick',now=107.6),obs(108,.45),dict(op='tick',now=110)])
    def test_habituation_presence_motion_and_feature_provenance(self):
        steps=[]
        for i in range(24):
            t=100+i*6;steps += [obs(t,.2 if i%2 else .8),dict(op='tick',now=t+.7)]
        for i in range(8):
            t=250+i*3;steps += [obs(t,bool(i%2),'presence','android.camera-presence'),dict(op='tick',now=t+.7)]
        for i in range(30):
            t=300+i*1.2;steps += [obs(t,dict(x=(-1)**i*.4,y=.3,strength=.7 if i%2 else .1),'motion','android.accelerometer',features=dict(self_haptic=i%2==0)),dict(op='tick',now=t+.2)]
        self.run_spec(steps)
    def test_disconnect_staleness_reconnect_and_invalid_readings(self):
        steps=[obs(100,.2),obs(101,.8),obs(102,None,connected=False),obs(103,.8),dict(op='snapshot',now=124),dict(op='tick',now=124),obs(125,.2)]
        for patch in (dict(at=120),dict(at=130),dict(confidence=.1),dict(simulated=1),dict(connected=1),dict(value=True),dict(value=2),dict(kind='unknown'),dict(source='bad\nsource')):
            c=obs(126,.6);c['observation'].update(patch);steps.append(c)
        steps += [dict(op='ingest',now=127,observation=[]),obs(128,True,'presence','android.light')]
        self.run_spec(steps)
    def test_multiple_sources_caps_unicode_and_deterministic_noise(self):
        steps=[obs(100+i*.01,.2,source='s'+str(i)) for i in range(34)]
        self.run_spec(steps)
        rng=random.Random(41);steps=[]
        for i in range(500):
            t=round(100+i*.2,6);steps.append(obs(t,.5+rng.uniform(-.25,.25),source='光'*64))
        self.run_spec(steps)
    def test_configuration_and_rejected_types(self):
        self.run_spec([obs(100,.2),obs(101,.35),dict(op='tick',now=101.2),dict(op='tick',now=104)],config={'android.light':dict(delta=.1,persist_seconds=.2,stale_seconds=2,cooldown_seconds=1)})
        for config in ([],{'x':dict(extra=1)},{'x':dict(delta=0)},{'x':dict(min_confidence=2)},{'x':dict(delta=True)}):
            r=subprocess.run([self.binary],input=json.dumps(dict(config=config,steps=[])),capture_output=True,text=True);self.assertNotEqual(r.returncode,0)

if __name__=='__main__':unittest.main()
