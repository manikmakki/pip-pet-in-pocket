#!/usr/bin/env python3
"""Independent-play policy parity with prescribed draws; no hardware or files."""
import copy
import json
from pathlib import Path
import random
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from independent import IndependentActivities
from development import Development, neutral
from test_core_support import compare_json

ROOT = Path(__file__).resolve().parent
BODY = dict(ok=True, active=True, visible=True, interaction_revision=0,
            settings=dict(independent_enabled=True))


class Tape:
    def __init__(self, values): self.values = iter(values)
    def random(self): return next(self.values)
    def uniform(self, low, high): return low + (high-low)*self.random()
    def choice(self, values): return values[min(len(values)-1, int(self.random()*len(values)))]
    def randint(self, low, high): return low + min(high-low, int(self.random()*(high-low+1)))
    def choices(self, values, weights, k):
        assert k == 1
        draw = self.random()*sum(weights)
        cumulative = 0.
        for value, weight in zip(values, weights):
            cumulative += weight
            if draw < cumulative: return [value]
        return [values[-1]]


def reference(spec):
    with patch('independent.random.Random', side_effect=[Tape(spec['draws']),Tape(spec['audio_draws'])]):
        play = IndependentActivities(1, 0, families=spec.get('families'))
    isolated = spec.get('isolated', False)
    play.simulated = isolated
    if spec.get('development', True):
        play.development = Development(neutral(), dict(curiosity=.68,playfulness=.45,gentleness=.82), isolated=isolated)
    if spec.get('immediate'): play.next_start = 0
    results = []
    for step in spec['steps']:
        now = step['now']
        packet = play.tick(now, step['body'], quiet=step.get('quiet',False), session=step.get('session',False))
        call = None
        mode = step.get('ack','yes')
        if packet['active'] and mode != 'none':
            pending = bool(packet['outcome_id'])
            call = play.presented(dict(accepted=mode!='reject' and not(mode=='reject_pending' and pending),
                id=packet['id'],seq=packet['seq']-(mode=='old_sequence'),gaze=packet['gaze']), now+(.4 if mode=='expired' else 0))
        experiences = []
        while play.experiences:
            e = play.experiences.popleft(); experiences.append(e)
            if play.development: play.development.bout(e)
        if step.get('sample',True):
            results.append(copy.deepcopy(dict(packet=packet,call=call,status=play.status(trace=True),world=play.world,experiences=experiences)))
    return results


class IndependentCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='pip-independent-core-')
        cls.binary = str(Path(cls.tmp.name)/'replay')
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror',str(ROOT/'core/independent-replay.cpp'),
                        str(ROOT/'core/independent.cpp'),str(ROOT/'core/character.cpp'),'-o',cls.binary],check=True)
        cls.body_binary = str(Path(cls.tmp.name)/'body-test')
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror',str(ROOT/'native/activity-body-test.cpp'),
                        str(ROOT/'native/activity-body.cpp'),str(ROOT/'native/face.cpp'),str(ROOT/'core/independent.cpp'),
                        str(ROOT/'core/character.cpp'),'-o',cls.body_binary],check=True)
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def run_spec(self, steps, **kwargs):
        rng, audio = random.Random(724), random.Random(91)
        spec = dict(draws=[rng.random() for _ in range(10000)],audio_draws=[audio.random() for _ in range(10000)],steps=steps,**kwargs)
        proc = subprocess.run([self.binary],input=json.dumps(spec),text=True,capture_output=True,check=True)
        actual = json.loads(proc.stdout)
        compare_json(self,actual,reference(spec),absolute=1e-8)
        return actual
    def steps(self, seconds, mutate=None, stride=1):
        result=[]
        for i in range(round(seconds*10)+1):
            now=round(i/10,6)
            step=dict(now=now,body=copy.deepcopy(BODY),sample=i%stride==0)
            if mutate: mutate(step)
            result.append(step)
        return result
    def test_every_family_outcomes_and_learning(self):
        for family in ('firefly','pebbles','ball'):
            with self.subTest(family=family):
                actual=self.run_spec(self.steps(35),families=[family],immediate=True,isolated=True)
                self.assertGreater(actual[-1]['status']['counts']['completed']+actual[-1]['status']['counts']['abandoned'],0)
                counts=actual[-1]['status']['counts']
                self.assertGreater(counts['catches']+counts['misses'] if family=='firefly' else counts[dict(pebbles='cleared',ball='nudges')[family]],0)
    def test_touch_visibility_and_expiry(self):
        def short(s):
            if 1.5<=s['now']<=5:s['body']['touching']=True
        actual=self.run_spec(self.steps(30,short),families=['ball'],immediate=True,isolated=True)
        paused=next(v for v in actual if v['packet'].get('visible') and not v['packet']['active'])
        self.assertIsNone(paused['packet']['event']);self.assertEqual(paused['packet']['velocity'],[0,0])
        def long(s):
            if s['now']>=1:s['body']['visual_active']=True
        self.run_spec(self.steps(30,long),families=['pebbles'],immediate=True,isolated=True)
    def test_rejected_stale_and_unpresented_actions(self):
        for mode in ('reject_pending','old_sequence','expired','none'):
            with self.subTest(mode=mode):
                steps=self.steps(35)
                for s in steps:s['ack']=mode
                result=self.run_spec(steps,families=['ball'],immediate=True,isolated=True)
                self.assertEqual(result[-1]['status']['counts']['nudges'],0)
    def test_quiet_disable_background_and_deliberate_ui(self):
        for blocker in ('quiet','disable','background','session','settings','camera','search','voice','missing'):
            def block(s):
                if s['now']<1:return
                if blocker=='quiet':s['quiet']=True
                elif blocker=='disable':s['body']['settings']['independent_enabled']=False
                elif blocker=='background':s['body']['active']=False
                elif blocker=='session':s['session']=True
                elif blocker=='settings':s['body']['settings']['open']=True
                elif blocker=='camera':s['body']['camera']=dict(open=True)
                elif blocker=='search':s['body']['presentation']=dict(mode='search')
                elif blocker=='voice':s['body']['voice_state']='listening'
                else:s['body']={}
            with self.subTest(blocker=blocker):
                self.run_spec(self.steps(25,block),families=['firefly'],immediate=True,isolated=True)
    def test_normal_pacing_variety_bounds_and_bounded_history(self):
        result=self.run_spec(self.steps(3600,stride=100))
        status=result[-1]['status']
        self.assertLessEqual(len(status['history']),8);self.assertLessEqual(len(status['trace']),128)
        self.assertEqual({h['activity'] for h in status['history']},{'firefly','pebbles','ball'})
        self.assertTrue(all(s['fit']>=0 for s in status['development']['state']['activities'].values()))
    def test_clock_stall_is_not_catchup(self):
        steps=self.steps(1)
        steps += [dict(now=10,body=copy.deepcopy(BODY)),dict(now=10.1,body=copy.deepcopy(BODY)),dict(now=12,body=copy.deepcopy(BODY))]
        self.run_spec(steps,families=['ball'],immediate=True,isolated=True)
    def test_native_face_object_acknowledgement_and_lifecycle(self):
        subprocess.run([self.body_binary],check=True,capture_output=True,text=True)


if __name__=='__main__':unittest.main()
