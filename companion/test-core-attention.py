#!/usr/bin/env python3
"""Full deterministic attention timelines against unchanged activity.py.

The Python worker queue is driven explicitly; no background thread or network
participates. The native actor exposes the same one-job/one-result boundary.
"""
import copy
import json
from pathlib import Path
import queue
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

from activity import ActivityRuntime,ScriptedDirector,validate_persistent
from test_core_support import compare_json

ROOT=Path(__file__).resolve().parent

def event(op,now,**values):return dict(op=op,now=now,**values)
def settle(now,**values):return [event('step',now,**values),event('take',now),event('complete',now),event('step',now,**values)]
def touch(kind,now,source='replay'):return event('touch',now,event=dict(event=kind,source=source))
def observation(kind,value,now,source=None,**extra):
    return event('observe',now,observation=dict(kind=kind,source=source or kind,at=now,value=value,confidence=1,**extra))
def decision(**patch):
    value=dict(operation='rest',activity=None,wake_on=['touch'],review_after=None,summary='Rest quietly.',actions=[],reply=None,camera=None,web=None,ambient_reply=None)
    value.update(patch);return value
def pursuit(identity='watch',kind='observe',**extra):
    value=dict(id=identity,goal='Watch quietly.',kind=kind);value.update(extra);return value

def reference(spec):
    config=spec.get('perception_config');sim=spec.get('simulated',False);convo=spec.get('conversation',False)
    def make(now,restored=None):
        # No constructor worker is started. Supply the same asynchronous queue
        # responses at explicit timeline events, so scheduling is deterministic.
        result=ActivityRuntime(None,now,restored=restored,perception_config=config,simulated=sim,conversation_enabled=convo)
        result.director=SimpleNamespace(timeout=2);return result
    actor=make(spec.get('start',0),spec.get('restored'));requests=[];outputs=[]
    for item in spec['steps']:
        now=item['now'];op=item['op'];value=None
        if op=='step':value=actor.step(now,item.get('character',{}),item.get('quiet',False),item.get('body_available',True))
        elif op=='take':
            try:value=actor._jobs.get_nowait()
            except queue.Empty:value=None
            if value is not None:requests.append(copy.deepcopy(value))
        elif op=='complete':
            req=requests[item.get('request',len(requests)-1)]
            chosen=item.get('value',ScriptedDirector().decide(copy.deepcopy(req)))
            if actor._completed.full():value=False
            else:
                actor._completed.put_nowait((item.get('id',req['request_id']),item.get('revision',req['revision']),chosen,item.get('error')));value=True
        elif op=='observe':actor.observe(item['observation'],now)
        elif op=='touch':actor.touch(item['event'],now)
        elif op=='sync_touch':actor.sync_touch(item['touching'],now)
        elif op=='converse':value=actor.converse(item['text'],item['turn_id'],now,visual=item.get('visual'),camera_available=item.get('camera_available',False),web_available=item.get('web_available',False),search_query=item.get('search_query'))
        elif op=='cancel':actor.cancel_conversation(now,item.get('turn_id'))
        elif op=='conversation':value=actor.conversation_status(item['turn_id'])
        elif op=='begin_session':actor.begin_session(item['session_id'],now)
        elif op=='end_session':actor.end_session(now)
        elif op=='web_result':value=actor.web_result(item['turn_id'],item['result'],now)
        elif op=='action_result':actor.action_result(item['id'],item['result'],now)
        elif op=='environment':actor.environment=copy.deepcopy(item['value']);actor.episode_attention=item.get('episode_attention',False)
        elif op=='visual':actor.passive_visual=copy.deepcopy(item['value'])
        elif op=='timeout':actor.director.timeout=item['seconds']
        elif op=='reconsider':actor._wake(item['reason'],now,item.get('event'))
        elif op=='director':actor.director=SimpleNamespace(timeout=2) if item['enabled'] else None
        elif op=='trace':value=actor.drain_trace()
        elif op=='ambient':value=actor.ambient_out;actor.ambient_out=[]
        elif op=='restart':actor=make(now,actor.persistent(item.get('saved_at',now)))
        elif op=='close':actor.close()
        else:raise AssertionError(op)
        outputs.append(copy.deepcopy(dict(result=value,context=actor.context(now),persistent=actor.persistent(now))))
    return outputs

class AttentionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='pip-attention-');cls.binary=str(Path(cls.tmp.name)/'replay');cls.samples=0
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror',str(ROOT/'core/attention-replay.cpp'),
            str(ROOT/'core/attention.cpp'),str(ROOT/'core/director.cpp'),str(ROOT/'core/perception.cpp'),'-o',cls.binary],check=True)
    @classmethod
    def tearDownClass(cls):
        print('Compared',cls.samples,'full attention snapshots',flush=True);cls.tmp.cleanup()
    def compare(self,steps,**options):
        spec=dict(steps=steps,**options);expected=reference(spec)
        process=subprocess.run([self.binary],input=json.dumps(spec,allow_nan=False)+'\n',text=True,capture_output=True,check=True)
        actual=json.loads(process.stdout);self.assertTrue(actual['ok'],actual)
        compare_json(self,actual['value'],expected,absolute=1e-9);type(self).samples+=len(steps)
        return actual['value']
    def test_startup_review_and_no_empty_deadlines(self):
        steps=settle(0)+settle(45)+[event('step',t) for t in range(46,100)]+[event('trace',100)]
        values=self.compare(steps);self.assertEqual(values[-2]['context']['activity']['kind'],'rest')
    def test_simulated_progress_suspension_and_offline_restore(self):
        steps=settle(0)+[event('step',20),touch('contact',21),event('step',21),touch('stroke',22)]+settle(22)+settle(25)
        steps += [event('restart',1000,saved_at=25)]+settle(1000)+[event('trace',1000)]
        values=self.compare(steps,simulated=True);self.assertEqual(values[-2]['context']['activity']['remaining'],19)
        self.assertEqual(values[-1]['result'][0]['elapsed'],975)
    def test_single_slot_preserves_original_pursuit_through_layered_interruptions(self):
        self.compare(settle(0)+[touch('tap',1)]+settle(1)+[touch('hold',2)]+settle(2)+settle(5)+[event('trace',5)],simulated=True)
    def test_in_flight_touch_coalesces_and_rejects_stale_response(self):
        steps=[event('step',0),event('take',0),touch('contact',.1),touch('hold',.2),touch('tap',.3),event('step',.3),event('take',.3),
            event('complete',.3,request=0),event('step',.3),event('take',.3),event('complete',.3),event('step',.3),event('trace',.3)]
        values=self.compare(steps,simulated=True);self.assertIsNone(values[6]['result'])
        self.assertEqual(values[9]['result']['changes'][0]['gesture'],'tap')
        self.assertTrue(any(v['kind']=='stale' for v in values[-1]['result']))
    def test_timeout_keeps_worker_slot_until_completion(self):
        steps=[event('step',0),event('take',0),event('step',3),touch('tap',3),event('step',3),event('take',3),
            event('complete',3),event('step',3),event('take',3),event('complete',3),event('step',3),event('trace',3)]
        values=self.compare(steps,simulated=True);self.assertFalse(values[2]['context']['available']);self.assertIsNone(values[5]['result'])
        self.assertTrue(values[-2]['context']['available'])
    def test_error_waits_for_new_opportunity_and_recovery(self):
        steps=[event('step',0),event('take',0),event('complete',0,error='Unavailable'),event('step',0),event('step',20),event('take',20),
            touch('tap',21,'qt-touch')]+settle(21)+[event('trace',21)]
        self.compare(steps)
    def test_physical_source_and_lost_contact_reconciliation(self):
        steps=settle(0)+[touch('tap',1,'control'),event('step',1),touch('tap',2,'replay'),event('step',2),
            event('sync_touch',3,touching=True),event('step',3),event('sync_touch',4,touching=False)]+settle(4)+[event('trace',4)]
        self.compare(steps)
    def test_quiet_and_unavailable_body_decline_only_actions(self):
        for controls in [dict(quiet=True),dict(body_available=False)]:
            with self.subTest(controls=controls):
                values=self.compare(settle(0,**controls)+[touch('tap',1)]+settle(1,**controls)+[event('trace',1)],simulated=True)
                self.assertEqual(values[-2]['result'],[]);self.assertTrue(values[-2]['context']['available'])
    def test_anonymous_perception_staleness_and_episode_owned_sources(self):
        steps=settle(0)+[observation('presence',False,1),event('step',1),observation('presence',True,2)]+settle(2.2)+settle(6.2)
        steps += [event('step',20),event('take',20),event('complete',20),event('step',20),event('trace',20)]
        self.compare(steps,simulated=True,perception_config={'presence':{'persist_seconds':.1}})
        steps=settle(0)+[event('environment',1,value={'episodes':[]},episode_attention=True),observation('light',.1,1,'fp4.light'),
            observation('light',.9,2,'fp4.light'),event('step',3),event('trace',3)]
        values=self.compare(steps);self.assertFalse(any(x['kind']=='wake' and x['at']==3 for x in values[-1]['result']))
    def test_explicit_reply_history_is_bounded_and_never_persisted(self):
        steps=settle(0)
        for i in range(7):
            at=i+1;steps += [event('converse',at,text=' \tHello  Pip.\n',turn_id=f'turn-{i}')]+settle(at)+[event('conversation',at,turn_id=f'turn-{i}')]
        steps += [event('converse',9,text='Next',turn_id='next'),event('step',9),event('take',9),event('trace',9)]
        values=self.compare(steps,conversation=True)
        req=values[-2]['result'];self.assertEqual(len(req['conversation']['recent']),8)
        self.assertNotIn('conversation',values[-1]['persistent']);self.assertEqual(len(values[-1]['persistent']['episodes']),1)
    def test_cancelled_duplicate_and_superseded_turns(self):
        steps=settle(0)+[event('converse',1,text='Hello',turn_id='first'),event('step',1),event('take',1),
            event('converse',1.1,text='A newer question',turn_id='second'),event('complete',1.2,request=1),event('step',1.2),event('take',1.2),
            event('complete',1.2),event('step',1.2),event('conversation',1.2,turn_id='first'),event('conversation',1.2,turn_id='second'),
            event('converse',1.3,text='Duplicate ID',turn_id='second'),event('converse',2,text='Cancel me',turn_id='third'),event('cancel',2,turn_id='wrong'),
            event('cancel',2,turn_id='third'),event('conversation',2,turn_id='third'),event('trace',2)]
        self.compare(steps,conversation=True)
    def test_conversation_coalesces_environment_without_replacing_reply(self):
        steps=settle(0)+[observation('presence',False,.1),event('converse',1,text='Hello',turn_id='turn'),event('step',1),event('take',1),
            observation('presence',True,1.1),event('step',1.3),event('complete',1.3),event('step',1.3),event('take',1.3),event('trace',1.3)]
        values=self.compare(steps,conversation=True,perception_config={'presence':{'persist_seconds':.1}})
        trace=values[-1]['result'];self.assertTrue(any(x['kind']=='coalesced' for x in trace));self.assertTrue(any(x['kind']=='conversation_ready' for x in trace))
    def test_camera_session_preserves_prior_attention_and_visual_history_labels(self):
        visual=dict(session_id='camera-session',frame_id='frame',camera_generation=1,captured_at=1.5,facing='rear',fresh=True,path='/public/fixed.jpg')
        steps=settle(0)+[event('begin_session',1,session_id='camera-session'),event('converse',2,text='What is this?',turn_id='visual',visual=visual,camera_available=True),
            event('step',2),event('take',2),event('complete',2),event('step',2),event('converse',3,text='Tell me more.',turn_id='followup',visual=dict(visual,fresh=False),camera_available=True),
            event('step',3),event('take',3),event('complete',3),event('step',3),event('end_session',4),event('trace',4)]+settle(4)
        values=self.compare(steps,conversation=True)
        followup=next(v['result'] for v in values if isinstance(v['result'],dict) and
                      ((v['result'].get('conversation') or {}).get('current') or {}).get('turn_id')=='followup')
        self.assertIn('earlier observation',followup['conversation']['recent'][0]['content'])
    def test_camera_tool_request_then_fresh_frame_continues_same_turn(self):
        visual=dict(session_id='camera',frame_id='frame',camera_generation=1,captured_at=1,facing='front',fresh=True)
        steps=settle(0)+[event('converse',1,text='Look here',turn_id='look',camera_available=True),event('step',1),event('take',1),
            event('complete',1,value=decision(camera='open')),event('step',1),event('conversation',1,turn_id='look'),
            event('begin_session',1.1,session_id='camera'),event('converse',1.2,text='Look here',turn_id='look',visual=visual,camera_available=True)]+settle(1.2)+[event('trace',1.2)]
        self.compare(steps,conversation=True)
    def test_web_request_explicit_search_results_sources_and_trace_redaction(self):
        result=dict(query='current facts',error=None,results=[dict(title='Primary source',url='https://example.test/source')],
            pages=[dict(url='https://example.test/redirect',requested_url='https://example.test/source',text='Public fixed evidence.')])
        steps=settle(0)+[event('converse',1,text='Check this fact.',turn_id='web',web_available=True,search_query=' current\u2003 facts '),
            event('conversation',1,turn_id='web'),event('web_result',2,turn_id='web',result=result)]+settle(2)+[event('conversation',2,turn_id='web'),event('trace',2)]
        values=self.compare(steps,conversation=True);self.assertTrue(values[-2]['result']['sources'][0]['read'])
        self.assertNotIn('Public fixed evidence.',json.dumps(values[-1]['result']))
    def test_fresh_passive_visual_context_only_during_conversation(self):
        for age in [0,2.999,3,4]:
            with self.subTest(age=age):
                visual=dict(at=10-age,available=True,faces=1,hands=1,attention='hand',tracking_ids=['never export'])
                steps=settle(0)+[event('visual',9,value=visual),event('converse',10,text='Hello.',turn_id='turn'),event('step',10),event('take',10)]
                values=self.compare(steps,conversation=True);req=values[-1]['result'];self.assertEqual('passive_visual' in req,age<3)
                self.assertNotIn('tracking_ids',json.dumps(req))
    def test_action_outcomes_consumed_once_and_survive_supersession(self):
        steps=settle(0)+[event('action_result',.1,id='unknown',result=dict(accepted=True)),touch('tap',1,'qt-touch'),
            event('action_result',1,id='action-1',result=dict(accepted=False,reason='Higher priority'))]+settle(1)+[
            event('action_result',2,id='action-2',result=dict(accepted=True)),event('action_result',2,id='action-2',result=dict(accepted=False)),event('trace',2)]
        self.compare(steps)
    def test_close_returns_without_waiting_for_in_flight_worker(self):
        self.compare([event('step',0),event('take',0),event('close',1),event('complete',1),event('step',1),event('trace',1)])
    def test_pending_source_coalescing_is_bounded_to_sixteen(self):
        steps=[event('step',0),event('take',0)]
        steps += [observation('presence',False,1,f'presence{i:02}') for i in range(25)]
        steps += [observation('presence',True,2,f'presence{i:02}') for i in range(25)]
        steps += [event('step',3),event('complete',3),event('step',3),event('take',3),event('trace',3)]
        values=self.compare(steps);changes=values[-2]['result']['changes'];self.assertEqual(len(changes),16)
        self.assertEqual(changes[0]['source'],'presence09');self.assertEqual(changes[-1]['source'],'presence24')
    def test_trace_episodes_actions_and_outcomes_have_reference_caps(self):
        two=decision(operation='rest',actions=[dict(expression='curious'),dict(expression='content')])
        steps=settle(0)
        for i in range(20):
            at=i+1;steps += [touch('tap',at,'qt-touch'),event('step',at),event('take',at),event('complete',at,value=two),event('step',at)]
        steps += [event('action_result',21,id='action-1',result=dict(accepted=True))]
        steps += [event('action_result',21,id=f'action-{i}',result=dict(accepted=True)) for i in range(30,42)]
        steps += [touch('tap',22,'qt-touch'),event('step',22),event('take',22)]
        values=self.compare(steps);self.assertEqual(len(values[-1]['persistent']['episodes']),12)
        self.assertEqual(len(values[-1]['result']['results']),8)
        values=self.compare([touch('tap',i,'control') for i in range(300)]+[event('trace',301)])
        self.assertEqual(len(values[-1]['result']),256)
    def test_reply_lookup_and_history_expire_at_eight_entries(self):
        steps=settle(0)
        for i in range(10):steps += [event('converse',i+1,text='Fixed public greeting.',turn_id=f'turn-{i}')]+settle(i+1)
        steps += [event('conversation',11,turn_id='turn-0'),event('conversation',11,turn_id='turn-9')]
        values=self.compare(steps,conversation=True);self.assertEqual(values[-2]['result']['status'],'unknown');self.assertEqual(values[-1]['result']['status'],'ready')
    def test_invalid_decision_never_creates_an_action(self):
        cases=[decision(operation='resume'),decision(operation='start'),decision(camera='open'),
            decision(actions=[dict(expression='playful',duration=True)]),decision(summary=''),
            decision(operation='continue',activity=pursuit('replacement'))]
        for value in cases:
            with self.subTest(value=value):
                values=self.compare(settle(0)+[touch('tap',1,'qt-touch'),event('step',1),event('take',1),event('complete',1,value=value),event('step',1),event('trace',1)])
                self.assertFalse(values[-2]['context']['available']);self.assertEqual(values[-2]['result'],[])
    def test_persistent_validation_and_restore_boundaries(self):
        saved=dict(version=1,saved_at=10,simulated=False,activity=pursuit(),suspended=None,wake_on=['touch','touch'],
            review_remaining=0,summary='Remember an interest, not offline facts.',episodes=[dict(at=1,summary='A decision.')])
        self.compare([event('step',1000),event('take',1000),event('complete',1000),event('step',1000),event('trace',1000)],start=1000,restored=saved)
        for patch in [dict(version=2),dict(saved_at=True),dict(saved_at=-1),dict(saved_at=1e12+1),dict(simulated=1),dict(summary=''),
                      dict(wake_on=['unknown']),dict(review_remaining=True),dict(review_remaining=-1),dict(review_remaining=86401),
                      dict(episodes={}),dict(episodes=[dict(at=1,summary='x')]*13),dict(episodes=[dict(at=-1,summary='x')]),
                      dict(activity=pursuit(kind='simulated_work',duration=1)),dict(suspended=pursuit(goal=''))]:
            bad=dict(saved,**patch)
            with self.subTest(patch=patch):
                with self.assertRaises((ValueError,TypeError,KeyError)):validate_persistent(copy.deepcopy(bad))
                raw=json.dumps(dict(start=1000,restored=bad,steps=[]))+'\n'
                result=json.loads(subprocess.run([self.binary],input=raw,text=True,capture_output=True,check=True).stdout)
                self.assertFalse(result['ok'])
    def test_episode_owner_wakes_once_with_factual_episode_provenance(self):
        episode=dict(id='episode-1',kind='brightened',at=3,expires_at=33,acknowledged=False)
        steps=settle(0)+[event('environment',1,value={'episodes':[]},episode_attention=True),observation('light',.1,1,'fp4.light'),
            observation('light',.9,2,'fp4.light'),event('step',3),event('environment',3,value={'episodes':[episode]},episode_attention=True),
            event('reconsider',3,reason='environment',event=dict(type='light.changed',source='fp4.light',episode_id='episode-1',at=3,salience=.8))]+settle(3)+[event('trace',3)]
        values=self.compare(steps);request=values[-4]['result'];self.assertEqual(request['changes'][0]['episode_id'],'episode-1')
        self.assertEqual(len(request['changes']),1)

    def test_foreground_pause_preserves_history_and_freezes_timers(self):
        steps=settle(0)+[event('converse',1,text='Fixed public greeting.',turn_id='first')]+settle(1)+[
            observation('light',.5,2),event('pause',5),event('step',500),event('resume',1000),event('step',1000),event('take',1000),
            event('complete',1000),event('step',1000),event('converse',1001,text='A public follow-up.',turn_id='second'),event('step',1001),event('take',1001)]
        process=subprocess.run([self.binary],input=json.dumps(dict(conversation=True,steps=steps))+'\n',text=True,capture_output=True,check=True)
        result=json.loads(process.stdout);self.assertTrue(result['ok'],result);values=result['value']
        paused=next(v for step,v in zip(steps,values) if step['op']=='pause')
        hidden=next(v for step,v in zip(steps,values) if step['now']==500)
        self.assertEqual(paused['persistent']['review_remaining'],hidden['persistent']['review_remaining'])
        self.assertEqual(hidden['context']['perception'],{})
        reqs=[v['result'] for step,v in zip(steps,values) if step['op']=='take' and v['result']]
        self.assertEqual(reqs[-1]['conversation']['recent'][0]['content'],'Fixed public greeting.')
        restored=reqs[-2];self.assertEqual(restored['restored_elapsed_seconds'],995)
        self.assertEqual(restored['observations'],{});self.assertEqual(restored['review_after_remaining'],40)

if __name__=='__main__':unittest.main()
