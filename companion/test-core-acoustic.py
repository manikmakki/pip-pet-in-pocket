#!/usr/bin/env python3
"""Original Python/C++ local acoustic policy, entirely synthetic in-memory PCM."""
import json
import math
from pathlib import Path
import random
import struct
import subprocess
import tempfile
import unittest
from acoustic import AcousticAwareness
from test_core_support import compare_json

ROOT=Path(__file__).resolve().parent
def tone(level=.3,hz=400,count=800):
    return list(b''.join(struct.pack('<h',round(math.sin(i*2*math.pi*hz/16000)*level*32767)) for i in range(count)))
def feed(now,level=0,hz=400,**extra):return dict(op='feed',now=now,pcm=tone(level,hz),**extra)
def reference(steps):
    p=AcousticAwareness();results=[]
    for step in steps:
        event=error=None
        try:
            if step['op']=='pause':p.pause()
            else:event=p.feed(bytes(step['pcm']) if isinstance(step['pcm'],list) else step['pcm'],step['now'],masked=step.get('masked',False))
        except ValueError as e:error=str(e)
        state=dict(level=p.level,floor=p.floor,events=p.events,clock=p._clock,started=p._started,last_event=p._last_event,hot=p._hot,
            history=[dict(signature=list(k),at=v[0],repetitions=v[1]) for k,v in sorted(p._history.items())])
        results.append(dict(event=event,state=state,error=error))
    return results
class AcousticCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='pip-acoustic-core-');cls.binary=str(Path(cls.tmp.name)/'replay')
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror',str(ROOT/'core/acoustic-replay.cpp'),str(ROOT/'core/acoustic.cpp'),'-o',cls.binary],check=True)
        cls.adapter=str(Path(cls.tmp.name)/'adapter')
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror',*[str(ROOT/name) for name in ['native/acoustic-body-test.cpp','native/acoustic-body.cpp','native/activity-body.cpp','native/face.cpp','core/independent.cpp','core/character.cpp']],'-o',cls.adapter],check=True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def compare(self,steps):
        r=subprocess.run([self.binary],input=json.dumps(dict(steps=steps)),capture_output=True,text=True,check=True)
        compare_json(self,json.loads(r.stdout),reference(steps),absolute=1e-11)
    def test_warmup_onset_hold_hysteresis_and_cooldowns(self):
        steps=[feed(round(i*.05,6)) for i in range(20)]
        steps += [feed(1+i*.05,.3 if i<100 else 0) for i in range(180)]
        steps += [feed(11),feed(11.05,.04),feed(11.1,.03),feed(11.2,.01),feed(11.3,.3)]
        self.compare(steps)
    def test_room_noise_floor_adaptation_and_masked_revalidation(self):
        steps=[feed(i*.05,.04) for i in range(100)]+[feed(5+i*.05,.8,masked=True) for i in range(30)]
        steps += [feed(7+i*.05,.1) for i in range(25)]+[dict(op='pause',now=9)]+[feed(10+i*.05) for i in range(20)]+[feed(11,.4)]
        self.compare(steps)
    def test_habituation_signature_history_bounds_and_novelty_recovery(self):
        steps=[feed(i*.05) for i in range(20)]
        for i in range(10):steps += [feed(1+i*3),feed(1.05+i*3,.3)]
        steps += [feed(70),feed(70.05,.3)]
        for i in range(100):
            t=100+i*3;steps += [feed(t),feed(t+.05,.05+(i%5)*.2,hz=200+(i%10)*500)]
        self.compare(steps)
    def test_pcm_extremes_variable_blocks_and_seeded_noise(self):
        rng=random.Random(72);steps=[]
        for i in range(500):
            count=rng.choice([1,2,200,800,1600]);amplitude=rng.choice([0,400,2000,32000]);data=b''.join(struct.pack('<h',rng.randint(-amplitude,amplitude)) for _ in range(count))
            steps.append(dict(op='feed',now=i*.05,pcm=list(data)))
        steps += [dict(op='feed',now=26,pcm=[0,128]*800),dict(op='feed',now=26.1,pcm=[255,127]*800)]
        self.compare(steps)
    def test_invalid_blocks_and_clocks_preserve_original_mutation_order(self):
        self.compare([feed(1),feed(.5),dict(op='feed',now=True,pcm=[0,0]),dict(op='feed',now=2,pcm=[]),dict(op='feed',now=3,pcm=[0]),dict(op='feed',now=4,pcm=[0]*3202),feed(5)])
    def test_actual_native_face_priority_and_activity_bridge(self):subprocess.run([self.adapter],check=True)
if __name__=='__main__':unittest.main()
