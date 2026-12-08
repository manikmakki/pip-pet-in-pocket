#!/usr/bin/env python3
"""Clock-identical comparison of the portable environmental episode policy."""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from environment import Environment
from test_core_support import compare_json

ROOT=Path(__file__).resolve().parent

class Timeline:
    def __init__(self):self.steps=[dict(op='controls',now=100,foreground=True,blocked=False,quiet=False)];self.now=100
    def advance(self,seconds,**values):
        for i in range(round(seconds/.2)):
            self.now=round(self.now+.2,6);self.steps.append(dict(op='sample',now=self.now,sample=i%5==0,**values))
        self.steps[-1]['sample']=True
        return self
    def add(self,op,**kwargs):self.steps.append(dict(op=op,now=self.now,**kwargs));return self

def reference(spec):
    policy=spec.get('policy');env=Environment(spec.get('restored'),policy);result=[]
    names={spec.get('light_source','fp4.light'):'fp4.light',spec.get('motion_source','fp4.accelerometer'):'fp4.accelerometer'}
    def observe(o,now):
        o=copy.deepcopy(o);o['source']=names.get(o.get('source'),o.get('source'));env.observe(o,now)
    for c in spec['steps']:
        now=c['now'];op=c['op'];value=None;error=False
        try:
            if op=='controls':env.controls(now,c['foreground'],c['blocked'],c['quiet'])
            elif op=='power':env.set_power(c['online'],now)
            elif op=='observe':observe(c['observation'],now)
            elif op=='tick':env.tick(now)
            elif op=='claim':value=env.claim(c['id'],now,c.get('delivery','local'))
            elif op=='reactions':value=env.take_reactions()
            elif op=='restart':env=Environment(c.get('restored',env.persistent()),policy)
            elif op=='sample':
                env.observe(dict(source='fp4.light',kind='light',at=now,confidence=.9,simulated=True,value=c.get('light',.6),delivery='on_change'),now)
                env.observe(dict(source='fp4.accelerometer',kind='motion',at=now,confidence=.9,simulated=True,
                    value=dict(x=c.get('x',0),y=c.get('y',1),strength=min(1,c.get('peak',0))),
                    features=dict(peak=c.get('peak',0),jerk=c.get('jerk',0),self_haptic=c.get('own',False))),now)
                env.tick(now)
            else:raise AssertionError(op)
        except (ValueError,TypeError,KeyError):error=True
        if c.get('sample',True):
            trace=copy.deepcopy(list(env.trace))
            for entry in trace:
                if 'source' in entry:entry['source']=next((k for k,v in names.items() if v==entry['source']),entry['source'])
            result.append(copy.deepcopy(dict(result=value,error=error,context=env.context(),persistent=env.persistent(),trace=trace,reactions=list(env.reactions))))
    return result

class EnvironmentCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='pip-environment-core-');cls.binary=str(Path(cls.tmp.name)/'replay')
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror',str(ROOT/'core/environment-replay.cpp'),str(ROOT/'core/environment.cpp'),'-o',cls.binary],check=True)
        cls.body_binary=str(Path(cls.tmp.name)/'body-test')
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror','-I'+str(ROOT/'core'),
            *[str(ROOT/p) for p in ('native/environment-body-test.cpp','native/environment-body.cpp','native/face.cpp','native/activity-body.cpp',
                'core/environment.cpp','core/perception.cpp','core/independent.cpp','core/character.cpp')],'-o',cls.body_binary],check=True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def run_spec(self,timeline,**kwargs):
        spec=dict(steps=timeline.steps,**kwargs)
        p=subprocess.run([self.binary],input=json.dumps(spec),capture_output=True,text=True,check=True)
        actual=json.loads(p.stdout);compare_json(self,actual,reference(spec),absolute=1e-8);return actual
    def test_stable_history_and_drift(self):
        t=Timeline().advance(650);a=self.run_spec(t)
        self.assertEqual(a[-1]['context']['episodes'],[])
        t=Timeline().advance(35)
        for i in range(1200):t.advance(.2,light=.6-i*.00015)
        self.run_spec(t)
    def test_light_covers_flicker_grouping_and_rearm(self):
        t=Timeline().advance(35).advance(3,light=.05).advance(3)
        for i in range(24):t.advance(3,light=.05 if i%2 else .8)
        t.advance(3).advance(9,light=.05).add('claim',id='environment-1').add('claim',id='environment-1')
        t.advance(9,light=.8).advance(9,light=.05).advance(35,light=.05).advance(9,light=.8).add('reactions')
        self.run_spec(t)
    def test_motion_bumps_jolts_haptics_and_orientation(self):
        t=Timeline().advance(35)
        for _ in range(8):t.advance(.2,peak=.4,jerk=4).advance(2)
        t.advance(3,peak=1.1,jerk=8,own=True).advance(1.4,x=.28,y=.95).add('reactions')
        t.advance(22,x=.28,y=.95).advance(.2,peak=1.1,jerk=8).add('reactions').advance(22)
        t.advance(1.4,x=.5,y=.7,peak=1.1,own=True).add('reactions')
        self.run_spec(t)
    def test_pickup_house_tour_settle_and_later_pickup(self):
        t=Timeline().advance(35).add('power',online=False).advance(1.4,peak=.4,jerk=2,y=.7)
        for i in range(8):t.advance(7,peak=.3,jerk=2,y=.7,light=.05 if i%2 else .85).advance(6,y=.7,light=.05 if i%2 else .85)
        t.advance(22,y=.7,light=.05).advance(15,y=.7,light=.05).advance(9,y=.7,light=.8).advance(1.4,peak=.4,jerk=2).add('reactions')
        self.run_spec(t)
    def test_controls_expiry_and_correlated_claims(self):
        t=Timeline().advance(35).advance(8.4,light=.05).advance(.2,light=.05,peak=1.1).add('claim',id='environment-1').add('claim',id='environment-2')
        for foreground,blocked,quiet in ((True,True,False),(True,False,True),(False,False,False)):
            t.add('controls',foreground=foreground,blocked=blocked,quiet=quiet).advance(35,light=.05).advance(9,light=.8)
            t.add('controls',foreground=True,blocked=False,quiet=False).add('claim',id='environment-3').advance(35,light=.8).advance(9,light=.05)
        t.advance(9).add('claim',id='environment-4').add('reactions');self.run_spec(t)
    def test_restart_disconnect_new_pose_and_stale_sources(self):
        t=Timeline().advance(35).advance(1.4,peak=.4,jerk=2).add('restart').add('controls',foreground=True,blocked=False,quiet=False)
        t.advance(12,light=.05,x=.5,y=.7)
        t.add('observe',observation=dict(source='fp4.light',kind='light',at=t.now+.1,confidence=.9,simulated=True,value=None,connected=False))
        t.advance(12,light=.8);t.now+=6;t.add('tick').advance(12)
        self.run_spec(t)
    def test_source_bindings_and_policy_override(self):
        t=Timeline().advance(35).advance(9,light=.05).advance(.2,peak=1.1).add('reactions')
        self.run_spec(t,light_source='android.light',motion_source='android.accelerometer')
        self.run_spec(Timeline().advance(15).advance(4,light=.05),policy=dict(version=1,history_seconds=60,calibration_seconds=10,light_persistence_seconds=3))
    def test_invalid_inputs_calibration_and_policy(self):
        t=Timeline().advance(35)
        for value in (True,2,-1):t.add('observe',observation=dict(source='fp4.light',kind='light',at=t.now+.1,confidence=.9,simulated=True,value=value))
        t.add('power',online=1);self.run_spec(t)
        for restored in (dict(version=2),dict(version=1,baselines=[]),dict(version=1,baselines=dict(light=None)),dict(version=1,baselines=dict(light=dict(center=True,noise=0)))):
            p=subprocess.run([self.binary],input=json.dumps(dict(restored=restored,steps=[])),capture_output=True,text=True);self.assertNotEqual(p.returncode,0)
        for policy in (dict(version=1,motion_peak_g=0),dict(version=1,extra=1),dict(version=1,light_change=True)):
            p=subprocess.run([self.binary],input=json.dumps(dict(policy=policy,steps=[])),capture_output=True,text=True);self.assertNotEqual(p.returncode,0)
    def test_native_adapter_and_production_isolation(self):
        subprocess.run([self.body_binary],check=True)

if __name__=='__main__':unittest.main()
