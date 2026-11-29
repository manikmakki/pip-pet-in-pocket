#!/usr/bin/env python3
"""Conversation arbitration and bounded model transport, without real models."""
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import threading
import time
import unittest

from activity import ActivityRuntime, ScriptedDirector
from llm import LLMDirector, JsonChat


def decision(request,text='Hello there.'):
    value=ScriptedDirector().decide(dict(request,conversation=None))
    current=(request.get('conversation') or {}).get('current')
    value['reply']=None if current is None else {'turn_id':current['turn_id'],'text':text}
    return value


class Director:
    timeout=2
    def __init__(self):self.requests=[];self.wait=None;self.entered=threading.Event()
    def decide(self,request):
        self.requests.append(copy.deepcopy(request));self.entered.set()
        if self.wait:self.wait.wait(2)
        return decision(request)


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.director=Director();self.runtime=ActivityRuntime(self.director,100,conversation_enabled=True)
        self.addCleanup(self.runtime.close)

    def settle(self,start=100):
        for i in range(100):
            self.runtime.step(start+i*.001,{})
            if self.runtime._inflight is None and self.runtime._reason is None:return
            time.sleep(.002)
        self.fail('Director did not settle')

    def test_explicit_conversation_is_exactly_once_and_session_only(self):
        self.settle()
        self.runtime.converse('Hello Pip','turn-1',101)
        self.settle(101)
        self.assertEqual(self.runtime.conversation_status('turn-1')['text'],'Hello there.')
        count=len(self.director.requests)
        self.runtime.converse('Hello Pip','turn-1',102);self.settle(102)
        self.assertEqual(len(self.director.requests),count)
        persistent=self.runtime.persistent(103)
        self.assertNotIn('conversation',persistent)
        self.assertNotIn('Hello Pip',json.dumps(persistent))

    def test_environment_does_not_starve_explicit_reply(self):
        self.settle()
        self.director.entered.clear();self.director.wait=threading.Event()
        self.addCleanup(self.director.wait.set)
        self.runtime.converse('Hello','turn-2',101);self.runtime.step(101,{})
        self.assertTrue(self.director.entered.wait(1))
        revision=self.runtime.revision
        self.runtime._wake('environment',101.1,{'type':'light.changed','source':'light','at':101.1})
        self.assertEqual(self.runtime.revision,revision)
        self.director.wait.set();self.settle(101.2)
        self.assertEqual(self.runtime.conversation_status('turn-2')['status'],'ready')
        self.assertTrue(any(e['kind']=='coalesced' for e in self.runtime.drain_trace()))

    def test_contact_discards_old_choice_but_keeps_the_explicit_turn(self):
        self.settle()
        self.director.wait=threading.Event();self.director.entered.clear()
        self.addCleanup(self.director.wait.set)
        self.runtime.converse('Hello','turn-3',101);self.runtime.step(101,{})
        self.assertTrue(self.director.entered.wait(1))
        self.runtime.touch({'source':'qt-touch','event':'contact'},101.1)
        self.director.wait.set()
        for i in range(20):self.runtime.step(101.2+i*.001,{});time.sleep(.002)
        self.assertNotEqual(self.runtime.conversation_status('turn-3')['status'],'ready')
        self.runtime.touch({'source':'qt-touch','event':'hold'},101.5)
        self.settle(101.5)
        self.assertEqual(self.runtime.conversation_status('turn-3')['status'],'ready')

    def test_new_utterance_supersedes_old_inflight_reply(self):
        self.settle();self.director.wait=threading.Event();self.director.entered.clear()
        self.addCleanup(self.director.wait.set)
        self.runtime.converse('First','old',101);self.runtime.step(101,{})
        self.assertTrue(self.director.entered.wait(1))
        self.runtime.converse('Second','new',101.1);self.director.wait.set();self.settle(101.2)
        self.assertEqual(self.runtime.conversation_status('old')['status'],'cancelled')
        self.assertEqual(self.runtime.conversation_status('new')['status'],'ready')
        self.assertNotIn('First',json.dumps(self.runtime._conversation_history))

    def test_environment_speech_is_rejected(self):
        self.director.decide=lambda request:dict(decision(request),reply={'turn_id':'invented','text':'Listen to me!'})
        self.settle()
        self.assertIn('explicit conversation',self.runtime.last_error)
        self.assertEqual(self.runtime._replies,{})

    def test_passive_visual_context_is_fresh_transient_and_never_wakes_director(self):
        self.settle();count=len(self.director.requests)
        self.runtime.passive_visual={'at':101,'available':True,'faces':1,'hands':1,
                                     'attention':'anticipate','track_id':12,'raw':'excluded'}
        self.settle(101)
        self.assertEqual(len(self.director.requests),count)
        before=self.runtime.persistent(101)
        self.runtime.converse('What have you noticed?','passive-context',101.1)
        self.settle(101.1)
        context=self.director.requests[-1]['passive_visual']
        self.assertEqual(context['faces'],1);self.assertEqual(context['hands'],1)
        self.assertNotIn('raw',context);self.assertNotIn('track_id',context)
        for key in ('activity','suspended','episodes','summary'):
            self.assertEqual(before[key],self.runtime.persistent(102)[key])
        self.runtime.converse('And now?','stale-context',105);self.settle(105)
        self.assertNotIn('passive_visual',self.director.requests[-1])
        self.assertNotIn('passive_visual',self.runtime.persistent(105))

    def test_camera_session_is_not_checkpointed_and_resumes_prior_activity(self):
        self.settle();before=self.runtime.persistent(100)
        self.runtime.begin_session('camera-session',101)
        self.runtime.converse('private camera utterance','visual-turn',101,
            visual={'facing':'rear','captured_at':101,'path':'/private/frame.jpg'})
        self.settle(101)
        during=self.runtime.persistent(102)
        for key in ('activity','suspended','summary','episodes','wake_on'):
            self.assertEqual(before[key],during[key])
        self.assertNotIn('private',json.dumps(during))
        self.runtime.end_session(103)
        self.assertEqual(self.runtime._conversation_history,[])
        self.assertNotIn('private',json.dumps(self.runtime.drain_trace()))
        self.assertEqual(self.runtime.activity,before['activity'])

    def test_camera_open_defers_reply_then_accepts_visual_continuation(self):
        self.settle()
        def choose(request):
            result=decision(request)
            if not request['conversation']['current'].get('visual'):
                result.update(camera='open',reply=None)
            return result
        self.director.decide=choose
        self.runtime.converse('Please inspect the object','camera-turn',101,camera_available=True)
        self.settle(101)
        self.assertEqual(self.runtime.conversation_status('camera-turn')['status'],'camera_requested')
        self.runtime.converse('Please inspect the object','camera-turn',102,
            visual={'facing':'rear','captured_at':102})
        self.settle(102)
        self.assertEqual(self.runtime.conversation_status('camera-turn')['status'],'ready')

    def test_session_silence_does_not_generate_empty_director_turns(self):
        self.settle();self.runtime.begin_session('quiet-camera',101)
        count=len(self.director.requests)
        for i in range(100):self.runtime.step(101+i,{})
        self.assertEqual(len(self.director.requests),count)

    def test_director_can_request_fresh_view_inside_session(self):
        self.settle();self.runtime.begin_session('s',101)
        def choose(request):
            result=decision(request)
            if not request['conversation']['current']['visual']['fresh']:result.update(camera='capture',reply=None)
            return result
        self.director.decide=choose
        self.runtime.converse('What about the new object?','look',101,
            visual={'facing':'rear','captured_at':100,'fresh':False},camera_available=True)
        self.settle(101)
        self.assertEqual(self.runtime.conversation_status('look')['camera'],'capture')
        self.runtime.converse('What about the new object?','look',102,
            visual={'facing':'rear','captured_at':102,'fresh':True},camera_available=True)
        self.settle(102)
        self.assertEqual(self.runtime.conversation_status('look')['status'],'ready')

    def test_learned_phone_episodes_gate_raw_wakes_without_losing_facts(self):
        self.settle();self.runtime.episode_attention=True
        count=len(self.director.requests)
        self.runtime.observe({'source':'fp4.accelerometer','kind':'motion','at':101,
            'confidence':.9,'simulated':False,'value':{'x':0,'y':1,'strength':0}},101)
        self.runtime.observe({'source':'fp4.accelerometer','kind':'motion','at':102,
            'confidence':.9,'simulated':False,'value':{'x':0,'y':1,'strength':.9},'features':{'self_haptic':True}},102)
        self.settle(102.5)
        self.assertEqual(len(self.director.requests),count)
        snapshot=self.runtime.perception.snapshot(102.5)['fp4.accelerometer']
        self.assertTrue(snapshot['self_haptic']);self.assertEqual(snapshot['value']['strength'],.9)

    def test_ambient_reply_requires_fresh_unacknowledged_episode_and_idle_context(self):
        self.settle()
        self.runtime.environment={'speech_blocked':False,'foreground':True,'episodes':[
            {'id':'episode','at':101,'expires_at':109,'acknowledged':False}]}
        self.director.decide=lambda request:dict(decision(request),ambient_reply={'episode_id':'episode','text':'A change!'} )
        self.runtime._wake('environment',101);self.settle(101)
        self.assertEqual(len(self.runtime.ambient_out),1);self.runtime.ambient_out.clear()
        self.runtime.environment['episodes'][0]['acknowledged']=True
        self.runtime._wake('environment',102);self.settle(102)
        self.assertEqual(self.runtime.ambient_out,[])
        self.runtime.environment['episodes'][0]['acknowledged']=False
        self.runtime._wake('environment',110);self.settle(110)
        self.assertEqual(self.runtime.ambient_out,[])



class TransportTests(unittest.TestCase):
    def setUp(self):
        owner=self;self.mode='ok';self.requests=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                owner.requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                if owner.mode=='slow':time.sleep(.4)
                message={'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'ready':True})}}]}
                if owner.mode=='large':message={'padding':'x'*70000}
                if owner.mode=='truncated':message['choices'][0]['finish_reason']='length'
                raw=json.dumps(message).encode();self.send_response(200);self.end_headers()
                try:self.wfile.write(raw)
                except BrokenPipeError:pass
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url=f'http://127.0.0.1:{self.server.server_port}/v1'
    def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join()

    def test_json_transport_sets_model_and_schema(self):
        client=JsonChat(self.url,'test-model',.5)
        self.assertEqual(client.complete([{'role':'user','content':'test'}],{'type':'object'}),{'ready':True})
        self.assertEqual(self.requests[0]['model'],'test-model')
        self.assertEqual(self.requests[0]['response_format']['type'],'json_schema')
        self.assertFalse(self.requests[0]['chat_template_kwargs']['enable_thinking'])

    def test_bounds_timeout_and_truncation(self):
        client=JsonChat(self.url,'test-model',.2)
        for mode in ('large','truncated','slow'):
            self.mode=mode
            with self.assertRaises(Exception):client.complete([],{'type':'object'})
        self.assertIsNotNone(client.status()['last_error'])

    def test_director_falls_back_without_unprompted_speech(self):
        runtime=ActivityRuntime(None,100,conversation_enabled=True)
        self.addCleanup(runtime.close)
        runtime.director=ScriptedDirector();runtime._request(100,{})
        request=runtime._jobs.get_nowait()
        director=LLMDirector(self.url,'test-model',.5)
        # The fake server's generic response is not a valid activity decision.
        self.assertIsNone(director.decide(request)['reply'])
        request['conversation']={'current':{'turn_id':'explicit','text':'Hi'},'recent':[]}
        self.assertEqual(director.decide(request)['reply']['turn_id'],'explicit')
        self.assertEqual(director.status()['fallbacks'],2)

    def test_ambient_schema_and_validation_forbid_english_even_for_fresh_episode(self):
        runtime=ActivityRuntime(None,100,conversation_enabled=True)
        self.addCleanup(runtime.close)
        runtime.director=ScriptedDirector();runtime._request(100,{})
        request=runtime._jobs.get_nowait()
        request['environment']={'foreground':True,'speech_blocked':False,'episodes':[
            {'id':'fresh','acknowledged':False,'expires_at':108}]}
        director=LLMDirector(self.url,'test-model',.5)
        spoken=dict(decision(request),ambient_reply={'episode_id':'fresh','text':'Automatic English'})
        with patch.object(director.transport,'complete',return_value=spoken) as complete:
            result=director.decide(request)
        self.assertEqual(complete.call_args.args[1]['properties']['ambient_reply'],{'type':'null'})
        self.assertIsNone(result.get('ambient_reply'));self.assertIsNone(result.get('reply'))
        self.assertEqual(director.status()['fallbacks'],1)

    def test_image_transport_uses_validated_local_jpeg_without_path_leak(self):
        with tempfile.TemporaryDirectory() as directory:
            file=Path(directory)/'frame.jpg';file.write_bytes(b'\xff\xd8\xff'+bytes(60000))
            runtime=ActivityRuntime(None,100,conversation_enabled=True)
            self.addCleanup(runtime.close);runtime.converse('What is this?','v',100)
            runtime._request(100,{});request=runtime._jobs.get_nowait()
            request['conversation']['current']['visual']={'session_id':'s','camera_generation':1,
                'frame_id':'f','captured_at':100,'facing':'rear','path':str(file)}
            director=LLMDirector(self.url,'test',.5,image_root=directory)
            with patch.object(director.transport,'complete',return_value=decision(request)) as complete:
                result=director.decide(request)
                content=complete.call_args.args[0][1]['content']
                self.assertIsInstance(content,list)
                self.assertNotIn(directory,content[0]['text'])
                self.assertTrue(content[1]['image_url']['url'].startswith('data:image/jpeg;base64,'))
                self.assertEqual(result['reply']['turn_id'],'v')
            file.unlink()
            self.assertIn('connection',director.decide(request)['reply']['text'])


if __name__=='__main__':unittest.main(verbosity=2)
