#!/usr/bin/env python3
"""Cross-runtime anonymous gaze/hand/arrival policy; no camera or production data."""
import json
import math
from pathlib import Path
import random
import subprocess
import tempfile
import unittest
from visual_attention import VisualAttention,ArrivalVoice
from test_core_support import compare_json

ROOT=Path(__file__).resolve().parent
def target(kind='face',x=.25,y=.25,w=.2,h=.25,confidence=.95):
    return dict(kind=kind,box=[x,y,w,h],confidence=confidence)
def frame(now,targets=(),**extra):
    return dict(op='update',now=now,observation=dict(at=now,available=True,targets=list(targets),**extra))
def reference(steps):
    attention=VisualAttention();arrival=ArrivalVoice();out=[]
    for step in steps:
        op=step['op'];now=step['now'];command=None;c=step.get('controls',{})
        if op=='update':command=attention.update(step['observation'],now,**c)
        elif op=='tick':command=attention.tick(now,**c)
        elif op=='clear':attention.clear()
        elif op=='interrupt':attention.interrupt()
        elif op=='arrival_reset':arrival.reset()
        elif op=='arrival':command=arrival.observe(step['at'],step['faces'],step['hands'],step['command'],now,step.get('allowed',True))
        out.append(dict(command=command,snapshot=attention.snapshot(now),arrival=dict(armed=arrival.armed,pending=arrival.pending,offers=arrival.sequence)))
    return out

class VisualCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='pip-visual-core-');cls.binary=str(Path(cls.tmp.name)/'replay')
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror',str(ROOT/'core/visual-replay.cpp'),str(ROOT/'core/visual-attention.cpp'),'-o',cls.binary],check=True)
        cls.adapter=str(Path(cls.tmp.name)/'adapter')
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror',*[str(ROOT/name) for name in ['native/visual-body-test.cpp','native/visual-body.cpp','native/activity-body.cpp','native/face.cpp','core/visual-attention.cpp','core/independent.cpp','core/character.cpp']],'-o',cls.adapter],check=True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def compare(self,steps):
        p=subprocess.run([self.binary],input=json.dumps(dict(steps=steps)),capture_output=True,text=True,check=True)
        actual=json.loads(p.stdout);compare_json(self,actual,reference(steps),absolute=1e-9);return actual
    def test_social_dwell_aversion_return_and_long_presence(self):
        steps=[]
        for i in range(900):
            t=round(100+i*.1,6)
            steps.append(frame(t,[target(x=.25+.1*math.sin(i/40))]) if i%5==0 else dict(op='tick',now=t))
        self.compare(steps)
    def test_hands_growth_retreat_occlusion_release_and_face_reacquisition(self):
        steps=[]
        for i in range(100):
            t=100+i*.2;targets=[target()]
            if 10<=i<35:targets.append(target('hand',x=.5,w=.1+.005*(i-10),h=.15+.005*(i-10)))
            if 35<=i<50:targets.append(target('hand',x=.5,w=.225-.006*(i-35),h=.275-.006*(i-35)))
            steps.append(frame(t,targets))
            if i in (16,17,18):steps[-1]['controls']={'touching':True}
            if i in (63,64):steps[-1]['controls']={'session':True}
        self.compare(steps)
    def test_control_priority_lifecycle_staleness_and_unavailable(self):
        steps=[frame(100,[target(),target('hand',x=.65)]),dict(op='tick',now=100.2,controls={'touching':True}),
            frame(100.4,[target()]),dict(op='tick',now=101.5),frame(102,[target()]),
            dict(op='tick',now=102.2,controls={'foreground':False}),frame(103,[target()]),
            dict(op='tick',now=103.2,controls={'enabled':False}),frame(104,[target()]),
            dict(op='update',now=104.2,observation=dict(at=104.2,available=False)),frame(105,[target()]),
            dict(op='clear',now=105.2),frame(106,[target()]),dict(op='interrupt',now=106.2),frame(106.4,[target()])]
        self.compare(steps)
    def test_invalid_frames_bounded_targets_and_error_recovery(self):
        steps=[frame(100,[target()])]
        invalid=[[],{},dict(at=True,available=True),dict(at=100,available=True,targets=[]),dict(at=1000,available=True,targets=[]),
            dict(at=1,available=True,targets=[]),dict(at=101.6,available=1),dict(at=101.7,available=True,targets={}),
            dict(at=101.8,available=True,targets=[target()]*25)]
        for i,value in enumerate(invalid):steps.append(dict(op='update',now=101+i*.1,observation=value))
        malformed=[None,{},target('other'),target(confidence=True),target(confidence=.54),target(w=-1),target(x=.99,w=.2),dict(kind='face',box=[1],confidence=.9)]
        steps.append(frame(103,malformed+[target()]));steps.append(frame(104,[target(x=i*.03) for i in range(24)]))
        self.compare(steps)
    def test_geometry_association_ties_crossings_noise_and_track_caps(self):
        rng=random.Random(442);steps=[]
        for i in range(400):
            t=round(100+i*.2,6);targets=[]
            for j in range(12):
                x=.04+(j%4)*.22+.025*math.sin(i/9+j);y=.05+(j//4)*.25
                targets.append(target('hand' if j%3==0 else 'face',x=x,y=y,w=.1,h=.15,confidence=.9+(j%2)*.02))
            rng.shuffle(targets)
            if i%37<3:targets=[]
            steps.append(frame(t,targets))
        self.compare(steps)
    def test_arrival_absence_confirmation_cooldown_and_ownership(self):
        steps=[];t=100.
        def observe(faces=0,hands=0,**patch):
            nonlocal t
            t+=.5;c=dict(op='arrival',now=t+.1,at=t,faces=faces,hands=hands,command=dict(active=True,kind='face',state='attend'));c.update(patch);steps.append(c)
        for _ in range(20):observe(1)
        for _ in range(21):observe()
        for _ in range(3):observe(1)
        for _ in range(21):observe()
        for _ in range(3):observe(1)
        steps.append(dict(op='arrival_reset',now=t+.1))
        for _ in range(260):observe(1)
        for _ in range(21):observe()
        for _ in range(3):observe(1)
        for _ in range(21):observe()
        observe(1,1)
        for _ in range(6):observe(1)
        for _ in range(21):observe()
        t+=10;observe(1)
        for _ in range(21):observe()
        observe(allowed=False);observe(1)
        observe(faces=True);observe(faces=1.0);observe(faces=-1);observe(hands=9)
        self.compare(steps)
    def test_clock_backwards_is_rejected(self):
        p=subprocess.run([self.binary],input=json.dumps(dict(steps=[frame(100),frame(99)])),capture_output=True,text=True)
        self.assertNotEqual(p.returncode,0);self.assertIn('must not move backwards',p.stderr)
    def test_native_body_priority_lifecycle_and_play_bridge(self):
        subprocess.run([self.adapter],check=True)

if __name__=='__main__':unittest.main()
