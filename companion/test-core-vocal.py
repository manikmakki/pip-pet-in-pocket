#!/usr/bin/env python3
"""Compare portable nonverbal decisions against the Fairphone audio owner."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from test_core_support import compare_json

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'fairphone'))
spec=importlib.util.spec_from_file_location('vocal_reference_tests',ROOT/'fairphone/test-vocal.py')
reference=importlib.util.module_from_spec(spec);spec.loader.exec_module(reference)
BODY=dict(ok=True,active=True,visible=True,settings=dict(vocal_enabled=True,vocal_volume=.2))
FIELDS=('active','call','accepted','dropped','completed','cancelled','reason','gain','variation_gain','variation_semitones')

def expected(steps):
    fixture=reference.VocalTests();fixture.setUp();s=fixture.service;results=[]
    s.vocal_quiet=True;s.vocal_quiet_until=0
    try:
        for c in steps:
            fixture.now=c['now'];op=c['op']
            if op=='offer':
                s.body.status=copy.deepcopy(c['body']);s.running=c.get('running',True)
                s.session='explicit' if c.get('busy',False) else None
                response=s.vocal(c['message'])
            elif op=='quiet':response=s.command(dict(command='vocal_quiet',quiet=c['quiet'],expires_at=c['expires_at']))
            elif op=='settings':response=s.command(dict(command='vocal_settings',enabled=c['enabled'],volume=c['volume']))
            elif op=='stop':response={'ok':s._stop_vocal(c.get('reason','Cancelled'),completed=c.get('completed',False))}
            elif op=='tick':
                s.session='explicit' if c.get('busy',False) else None
                s.acoustic_body=copy.deepcopy(c['body']);s.acoustic_body_at=c['body_at'];s._vocal_tick(c['now']);response={'ok':True}
            else:raise AssertionError(op)
            state={key:copy.deepcopy(s.vocal_state[key]) for key in FIELDS if key in s.vocal_state}
            state['quiet']=s.vocal_quiet or c['now']>=s.vocal_quiet_until
            state['settling_until']=s.vocal_capture_resume
            state['surprise_index']=s.surprise_index;state['seen_count']=len(s.vocal_ids)
            results.append(dict(response=response,state=state))
    finally:
        s.session=None
        try:fixture.tearDown()
        finally:fixture.popen.stop();fixture.clock.stop()
    return results

class VocalCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='pip-vocal-');cls.binary=str(Path(cls.tmp.name)/'replay')
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror',str(ROOT/'core/vocal-replay.cpp'),str(ROOT/'core/vocal.cpp'),'-o',cls.binary],check=True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def run_spec(self,steps,compare=True):
        p=subprocess.run([self.binary],input=json.dumps(dict(steps=steps)),capture_output=True,text=True,check=True)
        a=json.loads(p.stdout)
        if compare:
            trimmed=[]
            for entry in a:
                state={k:v for k,v in entry['state'].items() if k in FIELDS or k in ('quiet','settling_until','surprise_index','seen_count')}
                trimmed.append(dict(response=entry['response'],state=state))
            compare_json(self,trimmed,expected(steps),absolute=1e-8)
        return a
    def lease(self,t,quiet=False):return dict(op='quiet',now=t,quiet=quiet,expires_at=t+1)
    def offer(self,t,i,source='petting',call='contentment',body=None,**kwargs):
        return dict(op='offer',now=t,body=copy.deepcopy(body or BODY),message=dict(source=source,call=call,event_id=f'e-{i}',triggered_at=t,expires_at=t+.4),**kwargs)
    def test_gain_cooldowns_duplicates_and_bounded_id_history(self):
        steps=[]
        for i in range(70):
            t=100+i*31;body=copy.deepcopy(BODY);body['settings']['vocal_volume']=(.1,.2,.35,.5)[i%4]
            steps += [self.lease(t),self.offer(t,i,body=body),self.offer(t+.01,i,body=body),dict(op='stop',now=t+.02,reason='Completed',completed=True)]
        self.run_spec(steps)
    def test_quiet_muted_busy_foreground_and_invalid_inputs(self):
        steps=[self.offer(100,0),self.lease(101,True),self.offer(101,1),self.lease(102),self.offer(102,2,busy=True)]
        for i,patch in enumerate((dict(active=False),dict(visible=False),dict(ok=False),dict(settings=dict(vocal_enabled=False)),dict(settings=dict(vocal_enabled=True,open=True)),dict(settings=dict(vocal_enabled=True,vocal_volume=0)),dict(settings=dict(vocal_enabled=True,vocal_volume=True)))):
            t=103+i;body=copy.deepcopy(BODY);body.update(patch);steps += [self.lease(t),self.offer(t,i+3,body=body)]
        bad=self.offer(120,99,source='arrival',call='surprise');steps+=[self.lease(120),bad]
        old=self.offer(121,100);old['message']['expires_at']=120;steps.append(old)
        far=self.offer(122,101);far['message']['expires_at']=125;steps.append(far)
        self.run_spec(steps)
    def test_environment_surprise_arrival_and_play_context(self):
        steps=[]
        for i in range(4):
            t=100+i*130;steps += [self.lease(t),self.offer(t,i,'environment','surprise'),dict(op='stop',now=t+.01)]
        body=copy.deepcopy(BODY);body['settings']['passive_vision']=True;body['passive_visual']=dict(available=True,faces=1)
        steps += [self.lease(700),self.offer(700,10,'arrival','recognition',body)]
        gone=copy.deepcopy(body);gone['passive_visual']['faces']=0
        steps += [dict(op='tick',now=700.1,body_at=700.1,body=gone)]
        for i,(kind,call) in enumerate(dict(discover='curiosity',caught='playfulness',miss='uncertainty',tidied='contentment',bounce='surprise',settled='relaxation').items()):
            t=900+i*130;body=copy.deepcopy(BODY);body['settings']['independent_enabled']=True
            body['independent']=dict(active=True,id='a1',event=dict(id=f'e-{20+i}',kind=kind,call=call))
            offer=self.offer(t,20+i,'activity',call,body);offer['message']['activity_id']='a1'
            steps += [self.lease(t),offer,dict(op='stop',now=t+.01)]
        self.run_spec(steps)
    def test_active_cancellation_and_stale_body(self):
        for mode in ('quiet','busy','body','settings','stale'):
            steps=[self.lease(100),self.offer(100,0)]
            body=copy.deepcopy(BODY)
            if mode=='quiet':steps.append(self.lease(100.1,True))
            elif mode=='settings':steps.append(dict(op='settings',now=100.1,enabled=False,volume=.2))
            else:
                if mode=='body':body['settings']['open']=True
                steps.append(dict(op='tick',now=100.6 if mode=='stale' else 100.1,body_at=100,body=body,busy=mode=='busy'))
            self.run_spec(steps)
    def test_pending_plan_never_replays_after_failure_or_delay(self):
        offer=self.offer(100,0);offer['op']='prepare'
        steps=[self.lease(100),offer,dict(op='check',token=1,now=100.5,body=BODY),dict(op='confirm',token=1,now=100.5)]
        a=self.run_spec(steps,compare=False)
        self.assertEqual(a[-1]['state']['accepted'],0);self.assertFalse(a[-1]['state']['active'])
        steps=[self.lease(100),offer,dict(op='fail',token=1,now=100.1,reason='Audio focus unavailable'),self.offer(100.2,0)]
        a=self.run_spec(steps,compare=False)
        self.assertEqual(a[-1]['response']['reason'],'Already considered');self.assertEqual(a[-1]['state']['accepted'],0)
        a=self.run_spec([self.lease(100),offer,dict(op='confirm',token=1,now=100.1)],compare=False)
        self.assertEqual(a[-1]['state']['accepted'],0)

if __name__=='__main__':unittest.main()
