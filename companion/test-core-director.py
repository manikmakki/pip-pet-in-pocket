#!/usr/bin/env python3
"""Cross-runtime director contracts against unchanged activity.py and llm.py.

No network/model/hardware is opened. Temporary image bytes are fixed public
contract fixtures passed only to an in-process fake transport.
"""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch
from io import BytesIO

from activity import _decision, ScriptedDirector
from llm import DECISION_SCHEMA, LLMDirector
from test_core_support import compare_json

ROOT=Path(__file__).resolve().parent

def request(**patch):
    base=dict(activity=None,suspended=None,changes=[],wake_reason='startup',results=[],
        simulated=False,at=100,environment=None,wake_on=[],review_after_remaining=None,
        conversation=None)
    base.update(patch);return base

def turn(**patch):
    value=dict(turn_id='explicit-turn',text='Hello Pip.',at=100,visual=None,camera_available=False,web_available=False,web=None)
    value.update(patch);return dict(session_id=None,current=value,recent=[])

def decision(**patch):
    result=dict(operation='rest',activity=None,wake_on=['touch'],review_after=None,
        summary='Rest quietly.',actions=[],reply=None,camera=None,web=None,ambient_reply=None)
    result.update(patch);return result

class Transport:
    def __init__(self,value):
        self.value=value;self.schema=None;self.lock=threading.Lock();self._status=dict(fallbacks=0)
    def complete(self,messages,schema):
        self.schema=copy.deepcopy(schema);return copy.deepcopy(self.value)

class DirectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vectors=0
        cls.tmp=tempfile.TemporaryDirectory(prefix='pip-director-');cls.binary=str(Path(cls.tmp.name)/'replay')
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror',str(ROOT/'core/director-replay.cpp'),
                        str(ROOT/'core/director.cpp'),'-o',cls.binary],check=True)
        cls.image=Path(cls.tmp.name)/'public-contract.jpg';cls.image.write_bytes(b'\xff\xd8\xff')
    @classmethod
    def tearDownClass(cls):
        print('Compared',cls.vectors,'native director contract vectors',flush=True)
        cls.tmp.cleanup()
    def actual(self,op,**args):
        type(self).vectors+=1
        r=subprocess.run([self.binary],input=json.dumps(dict(op=op,**args),allow_nan=False)+'\n',text=True,capture_output=True,check=True)
        return json.loads(r.stdout)
    def director(self,value):
        d=LLMDirector.__new__(LLMDirector);d.transport=Transport(value);d.image_root=self.tmp.name;d.fallback=ScriptedDirector();return d
    def compare(self,actual,expected):compare_json(self,actual,expected)
    def normalize(self,value,simulated=False):
        try:expected=_decision(copy.deepcopy(value),simulated);ok=True
        except (TypeError,ValueError,KeyError,OverflowError):ok=False;expected=None
        actual=self.actual('normalize',value=value,simulated=simulated);self.assertEqual(actual['ok'],ok)
        if ok:self.compare(actual['value'],expected)
        return ok
    def validate(self,value,req):
        d=self.director(value);d.decide(copy.deepcopy(req));expected=d.transport._status['fallbacks']==0
        actual=self.actual('validate',value=value,request=req);self.assertEqual(actual['ok'],expected,(value,req,actual))
        if expected:self.compare(actual['value'],value)
        return expected
    def test_normalized_defaults_and_operations(self):
        for op in ['rest','start','continue','suspend','resume','finish']:
            value=decision(operation=op,activity=dict(id='interest',goal='Watch.',kind='observe') if op in ('start','suspend') else None)
            with self.subTest(op=op):self.assertTrue(self.normalize(value))
        self.assertTrue(self.normalize(dict(operation='rest',summary='Wait.')))
        self.assertTrue(self.normalize(decision(actions=[dict(expression='curious')])))
    def test_invalid_decision_shapes_and_enums(self):
        vectors=[None,True,[],{},decision(operation='execute'),decision(summary=''),decision(summary=1),
            decision(operation='start'),decision(operation='suspend'),decision(wake_on='touch'),decision(wake_on=['unknown']),
            decision(wake_on=['touch']*7),decision(actions={}),decision(actions=[{}]),decision(actions=[dict(expression='angry')]),
            decision(actions=[dict(expression='curious')]*3),decision(camera='record'),decision(web=[]),decision(reply=[])]
        for value in vectors:
            with self.subTest(value=value):self.assertFalse(self.normalize(value))
    def test_activity_bounds_and_simulation(self):
        good=dict(id='watch',goal='Watch quietly.',kind='observe')
        for patch in [dict(id=''),dict(id='x'*65),dict(goal=''),dict(goal='x'*257),dict(kind='work'),dict(progress=''),
                      dict(duration=True),dict(duration=0),dict(duration=3600.01),dict(remaining=-.1),dict(remaining=3600.01)]:
            with self.subTest(patch=patch):self.assertFalse(self.normalize(decision(operation='start',activity=dict(good,**patch))))
        self.assertFalse(self.normalize(decision(operation='start',activity=dict(good,kind='simulated_work',duration=1))))
        self.assertFalse(self.normalize(decision(operation='start',activity=dict(good,kind='simulated_work')),True))
        self.assertTrue(self.normalize(decision(operation='start',activity=dict(good,kind='simulated_work',duration=.1,remaining=0)),True))
    def test_numeric_limits_reject_booleans(self):
        for key,values in [('duration',[True,False,0,.09,8.01,'1']),('x',[True,-1.01,1.01,'0']),('y',[False,-1.01,1.01,None])]:
            for value in values:
                with self.subTest(key=key,value=value):self.assertFalse(self.normalize(decision(actions=[dict(expression='neutral',**{key:value})])))
        for value in [True,False,0,.09,86400.1,'10']:
            with self.subTest(review=value):self.assertFalse(self.normalize(decision(review_after=value)))
        for value in [.1,10,3600,86400]:self.assertTrue(self.normalize(decision(review_after=value)))
        self.assertTrue(self.normalize(decision(actions=[dict(expression='playful',duration=.1,x=-1,y=1),dict(expression='sleepy',duration=8)])))
    def test_unicode_lengths_match_python_codepoints(self):
        self.assertTrue(self.normalize(decision(summary='🌙'*512,reply=dict(turn_id='t',text='🌙'*400))))
        self.assertFalse(self.normalize(decision(summary='🌙'*513)))
        self.assertFalse(self.normalize(decision(reply=dict(turn_id='t',text='🌙'*401))))
        self.assertFalse(self.normalize(decision(reply=dict(turn_id='🌙'*65,text='Hi'))))
    def test_python_web_whitespace_and_bounds(self):
        self.assertTrue(self.normalize(decision(web=dict(query=' \t🌙\u0085  current\u2003facts\u3000'))))
        for query in ['', ' '*256,'x'*257]:self.assertFalse(self.normalize(decision(web=dict(query=query))))
        self.assertFalse(self.normalize(decision(web=dict(query='weather'),camera='open')))
        self.assertFalse(self.normalize(decision(web=dict(query='weather'),reply=dict(turn_id='t',text='Hi'))))
        self.assertTrue(self.normalize(decision(wake_on=['touch','light.changed','touch'])))
    def test_schemas_match_fairphone_dynamic_tool_authority(self):
        visual=dict(session_id='camera-session',frame_id='frame-1',camera_generation=1,captured_at=99,facing='rear',fresh=False,path=str(self.image))
        cases=[request(),request(activity=dict(id='a',kind='observe')),request(suspended=dict(id='s',kind='observe')),
            request(conversation=turn()),request(conversation=turn(camera_available=True)),request(conversation=turn(web_available=True)),
            request(conversation=turn(camera_available=True,web_available=True)),request(conversation=dict(turn(camera_available=True),session_id='camera-session')),
            request(conversation=dict(turn(camera_available=True,visual=visual),session_id='camera-session')),
            request(conversation=dict(turn(camera_available=True,visual=dict(visual,fresh=True)),session_id='camera-session')),
            request(conversation=turn(camera_available=True,web_available=True,web=dict(results=[dict(title='source')],pages=[])))]
        for req in cases:
            with self.subTest(req=req):
                d=self.director(decision(reply=dict(turn_id='explicit-turn',text='Hi') if req['conversation'] else None));d.decide(copy.deepcopy(req))
                self.assertIsNotNone(d.transport.schema)
                actual=self.actual('schema',base=DECISION_SCHEMA,request=req);self.assertTrue(actual['ok']);self.compare(actual['value'],d.transport.schema)
    def test_model_replies_require_exact_current_turn(self):
        for req in [request(),request(conversation=turn())]:
            for reply in [None,dict(turn_id='wrong-turn',text='Hi'),dict(turn_id='explicit-turn',text='Hi')]:
                with self.subTest(req=req,reply=reply):self.validate(decision(reply=reply),req)
        self.assertFalse(self.validate(decision(ambient_reply=dict(episode_id='episode',text='Hi')),request()))
    def test_model_tool_exclusivity_and_authority(self):
        cases=[request(),request(conversation=turn()),request(conversation=turn(camera_available=True)),
            request(conversation=dict(turn(camera_available=True),session_id='session')),request(conversation=turn(web_available=True)),
            request(conversation=turn(web_available=True,web=dict(results=[{}],pages=[])))]
        for req in cases:
            for patch in [dict(camera='open'),dict(camera='capture'),dict(web=dict(query='current facts')),
                          dict(camera='open',reply=dict(turn_id='explicit-turn',text='Hi'))]:
                with self.subTest(req=req,patch=patch):self.validate(decision(**patch),req)
    def test_model_activity_replacement_constraints(self):
        active=dict(id='active',kind='observe')
        self.assertFalse(self.validate(decision(operation='resume'),request()))
        self.assertTrue(self.validate(decision(operation='resume'),request(suspended=active)))
        for identity in ['active','replacement']:
            value=decision(operation='continue',activity=dict(id=identity,goal='Watch.',kind='observe'))
            for prior in [None,active]:
                with self.subTest(identity=identity,prior=prior):self.validate(value,request(activity=prior))
    def test_scripted_fallback_is_identical_in_all_branches(self):
        active=dict(id='a',kind='observe');suspended=dict(id='b',kind='observe')
        cases=[request(),request(simulated=True),request(activity=active),request(activity=active,wake_on=['touch'],review_after_remaining=17),
            request(activity=active,wake_reason='review'),request(activity=active,suspended=suspended,wake_reason='review'),
            request(wake_reason='task_completed'),request(results=[dict(kind='simulated_work',status='completed')]),
            request(conversation=turn()),request(conversation=turn(web=dict(results=[],pages=[],error='Unavailable')))]
        for kind in ['touch','presence.arrived','motion.changed','light.changed','source.unknown']:
            for prior in [None,active,dict(id='rest',kind='rest')]:
                cases.append(request(activity=prior,wake_reason='environment',changes=[dict(type=kind,direction=[-.3,.4])]))
        cases.append(request(wake_reason='environment',changes=[dict(type='motion.changed',direction=[-1,0]),dict(type='motion.changed',direction=[0,1])]))
        for req in cases:
            with self.subTest(req=req):
                actual=self.actual('scripted',request=req);self.assertTrue(actual['ok']);self.compare(actual['value'],ScriptedDirector().decide(copy.deepcopy(req)))
                d=self.director(None);expected=d.decide(copy.deepcopy(req));actual=self.actual('fallback',request=req)
                self.assertTrue(actual['ok']);self.compare(actual['value'],expected)

    def test_bounded_response_envelope_and_current_turn(self):
        req=request(conversation=turn())
        good=decision(reply=dict(turn_id='explicit-turn',text='Hello Pip 🌙'))
        envelope=lambda value,finish='stop':json.dumps(dict(choices=[dict(finish_reason=finish,message=dict(content=json.dumps(value)))]))
        vectors=[envelope(good),envelope(good,'length'),envelope(decision()),envelope(decision(reply=dict(turn_id='old',text='Hi'))),
                 '{}','[]','not json',envelope([]),json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=['invalid']))])),
                 json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=' '*12001))])),envelope(good)+' '*65536]
        class Response(BytesIO):
            def __enter__(self):return self
            def __exit__(self,*args):self.close()
        class Opener:
            def __init__(self,raw):self.raw=raw
            def open(self,*args,**kwargs):return Response(self.raw.encode())
        for raw in vectors:
            with self.subTest(raw=raw[:30]):
                d=LLMDirector('http://example.test/v1','public-model',1)
                with patch('urllib.request.build_opener',return_value=Opener(raw)):
                    expected=d.decide(copy.deepcopy(req))
                actual=self.actual('response',raw=raw,request=req)
                self.assertEqual(actual['ok'],d.transport._status['fallbacks']==0)
                if actual['ok']:self.compare(actual['value'],expected)
        # The shared native boundary deliberately rejects duplicate keys and
        # excessive nesting instead of accepting ambiguous model metadata.
        duplicate=envelope(good).replace('"choices":','"choices": [], "choices":',1)
        self.assertFalse(self.actual('response',raw=duplicate,request=req)['ok'])

if __name__=='__main__':unittest.main()
