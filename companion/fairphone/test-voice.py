#!/usr/bin/env python3
import json
from pathlib import Path
import sys
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import wave

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from voice import VoiceService


class Recognizer:
    def __init__(self):self.wait=None
    def recognize(self,pcm):
        if self.wait:self.wait.wait(2)
        return {'text':'fixture words','audio_seconds':len(pcm)/32000,'decode_seconds':.01}
    def close(self):pass


class Synthesizer:
    primary=None;load_error=None
    def synthesize(self,text,path):
        with wave.open(str(path),'wb') as audio:
            audio.setparams((1,2,16000,0,'NONE','not compressed'));audio.writeframes(bytes(3200))
        return {'engine':'fake','audio_seconds':.1}


class Playback:
    returncode=0
    def poll(self):return 0


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='pip-voice-test-');self.root=Path(self.temp.name)
        self.done=threading.Event();self.sockets={};self.threads=[];self.turn=None;self.conversations=[]
        for name in ['face','mind']:
            server=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
            server.bind(str(self.root/(name+'.sock')));server.settimeout(.02);self.sockets[name]=server
            thread=threading.Thread(target=self.serve,args=(name,server));thread.start();self.threads.append(thread)
        self.body_active=True;self.messages=[]
        self.recognizer=Recognizer()
        with patch.object(VoiceService,'_load',return_value=(self.recognizer,Synthesizer())):
            self.service=VoiceService(self.root,self.root)
        self.poll(lambda:self.service.state['recognizer_ready'])

    def serve(self,name,server):
        while not self.done.is_set():
            try:raw,peer=server.recvfrom(8192)
            except socket.timeout:continue
            reply={'ok':True}
            if name=='face':reply.update(visible=True,active=getattr(self,'body_active',True))
            else:
                message=json.loads(raw);command=message['command'];self.messages.append(message)
                if command=='converse':
                    self.turn=message['turn_id'];self.conversations.append(message)
                    reply.update(status='queued',turn_id=self.turn)
                elif command=='conversation':reply.update(status='ready',text='A local test reply.',turn_id=self.turn)
                elif command=='cancel_conversation':self.turn=None
            if peer:
                try:server.sendto(json.dumps(reply).encode(),peer)
                except OSError:pass

    def poll(self,predicate):
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            self.service.tick()
            if predicate():return
            time.sleep(.005)
        self.fail('Voice condition did not arrive')

    def tearDown(self):
        if self.recognizer.wait:self.recognizer.wait.set()
        self.service.running=False;self.service.run()
        self.done.set()
        for thread in self.threads:thread.join()
        for server in self.sockets.values():server.close()
        self.temp.cleanup()

    def fixture(self):
        path=self.root/'fixture.wav'
        with wave.open(str(path),'wb') as audio:
            audio.setparams((1,2,16000,0,'NONE','not compressed'));audio.writeframes(bytes(8000))
        return path

    def test_fixture_to_recognition_conversation_and_voice(self):
        with patch('voice.subprocess.Popen',return_value=Playback()):
            result=self.service.command({'command':'fixture','path':str(self.fixture())})
            self.assertTrue(result['ok'])
            self.poll(lambda:self.service.state['turns_completed']==1)
        self.assertEqual(self.conversations[0]['text'],'fixture words')
        self.assertFalse(list(self.root.glob('voice-*.wav')))
        self.assertFalse(self.service.state['audio_retained'])

    def test_idle_never_opens_microphone_or_requests_conversation(self):
        with patch('voice.subprocess.Popen') as popen:
            for _ in range(10):self.service.tick()
            popen.assert_not_called()
        self.assertEqual(self.conversations,[])

    def test_cancelled_recognition_never_reaches_model(self):
        self.recognizer.wait=threading.Event()
        self.service.command({'command':'fixture','path':str(self.fixture())})
        self.service.command({'command':'cancel'});self.recognizer.wait.set()
        self.poll(lambda:self.service.future is None)
        self.assertEqual(self.conversations,[])

    def test_model_does_not_choose_fixture_paths(self):
        self.assertFalse(self.service.command({'command':'fixture','path':'/etc/passwd'})['ok'])

    def test_playback_child_has_parent_death_guard(self):
        with patch('voice.subprocess.Popen',return_value=Playback()) as popen:
            self.service.command({'command':'text','text':'Hello'})
            self.poll(lambda:self.service.state['turns_completed']==1)
            self.assertTrue(popen.call_args.args[0][0].endswith('/pip-guard'))
            self.assertEqual(popen.call_args.args[0][1],'paplay')

    def ready_camera(self,text='What is this?'):
        result=self.service.start_session(text);self.assertTrue(result['ok'])
        session=self.service.session
        self.service.camera_event({'event':'camera','state':'ready','session_id':session['id'],
            'camera_generation':session['generation']})
        return session

    def test_visual_intent_fast_path(self):
        for text in ("Hey Pip, what's this?",'Look at this','What am I looking at?'):
            self.assertTrue(self.service.visual_intent(text))
        self.assertFalse(self.service.visual_intent('How was your day?'))
        self.service.converse('What is this?')
        self.assertEqual(self.conversations,[])
        self.assertEqual(self.service.session['pending_text'],'What is this?')

    def test_pending_question_waits_for_fresh_frame(self):
        session=self.ready_camera()
        file=self.root/'frame-test.jpg';file.write_bytes(b'jpeg fixture')
        with patch('voice.subprocess.Popen',return_value=Playback()):
            self.service.camera_event({'event':'camera','state':'frame','session_id':session['id'],
                'camera_generation':1,'frame_id':self.service.frame_id,'path':str(file),
                'captured_at':123,'facing':'rear'})
            self.poll(lambda:self.service.state['turns_completed']==1)
        self.assertEqual(self.conversations[0]['text'],'What is this?')
        self.assertEqual(self.conversations[0]['visual']['facing'],'rear')
        self.assertTrue(file.exists())
        self.assertFalse(self.service.capture)
        self.service.close_session();self.assertFalse(file.exists())

    def test_close_invalidates_late_image_and_clears_context(self):
        session=dict(self.ready_camera());frame_id=self.service.frame_id
        self.service.close_session()
        file=self.root/'frame-late.jpg';file.write_bytes(b'old')
        self.service.camera_event({'event':'camera','state':'frame','session_id':session['id'],
            'camera_generation':1,'frame_id':frame_id,'path':str(file)})
        self.assertFalse(file.exists());self.assertEqual(self.conversations,[])
        self.assertEqual(self.service.state['last_transcript'],'')

    def test_camera_switch_retries_pending_question_only_once(self):
        self.ready_camera()
        old=self.service.frame_id
        self.service.switch_camera()
        self.assertEqual(self.service.session['facing'],'front')
        self.assertEqual(self.service.session['pending_text'],'What is this?')
        self.assertIsNone(self.service.frame_id)
        self.service.switch_camera()
        self.assertIsNone(self.service.session['pending_text'])
        self.assertNotEqual(old,self.service.frame_id)

    def test_camera_timeouts_and_background_end_session(self):
        self.service.start_session('Look at this');self.service.session['deadline']=0
        self.service.tick();self.assertIsNone(self.service.session)
        self.ready_camera();self.service.frame_deadline=time.monotonic()-.1
        self.service.tick();self.assertIsNone(self.service.session)
        self.ready_camera();self.body_active=False;self.service.next_health=0
        self.service.tick();self.assertIsNone(self.service.session)

    def test_muted_silence_never_submits_empty_turn(self):
        self.service.start_session();self.service.session['muted']=True
        self.ready_camera(None);self.service.session['muted']=True;self.service.resume_at=0
        with patch('voice.subprocess.Popen') as popen:
            for _ in range(10):self.service.tick()
            popen.assert_not_called()
        self.assertEqual(self.conversations,[])

    def test_cancelled_failed_worker_does_not_close_new_session(self):
        from concurrent.futures import Future
        self.service.start_session('What is this?')
        old=Future();old.set_exception(RuntimeError('obsolete failure'))
        self.service.future=old;self.service.job=('recognize',self.service.generation-1)
        self.service._jobs()
        self.assertIsNotNone(self.service.session)
        self.assertIsNone(self.service.state['last_error'])

    def test_empty_stream_endpoint_never_calls_model(self):
        from concurrent.futures import Future
        self.service.start_session();self.service.session['ready']=True
        result=Future();result.set_result({'text':'','partial':'','final':True})
        self.service.future=result;self.service.job=('stream',self.service.generation,object())
        self.service._jobs()
        self.assertEqual(self.conversations,[])
        self.assertEqual(self.service.session_metrics['empty_segments'],1)

    def test_interruption_during_synthesis_discards_generated_audio(self):
        from concurrent.futures import Future
        file=self.root/'voice-old.wav';file.write_bytes(b'old audio')
        result=Future();result.set_result({'engine':'fake'})
        self.service.future=result;self.service.job=('synthesize',self.service.generation,file)
        self.service.cancel()
        with patch('voice.subprocess.Popen') as popen:
            self.service._jobs();popen.assert_not_called()
        self.assertFalse(file.exists())

    def test_old_camera_generation_cannot_answer_new_view(self):
        session=dict(self.ready_camera());old=self.service.frame_id
        self.service.switch_camera()
        file=self.root/'frame-old-generation.jpg';file.write_bytes(b'old')
        self.service.camera_event({'event':'camera','state':'frame','session_id':session['id'],
            'camera_generation':session['generation'],'frame_id':old,'path':str(file)})
        self.assertEqual(self.conversations,[])
        self.assertFalse(file.exists())
        self.assertEqual(self.service.session['generation'],2)

    def test_camera_unavailable_restores_normal_face(self):
        with patch.object(self.service,'camera_command',return_value={'ok':False}):
            self.service.start_session('What is this?')
        self.assertIsNone(self.service.session)
        self.assertEqual(self.service.state['state'],'error')
        self.assertEqual(self.conversations,[])

    def test_pending_frame_uses_capture_deadline_before_body_health_shutdown(self):
        self.ready_camera();self.service.health_failures=2;self.service.next_health=0
        with patch.object(self.service.body,'request',return_value={'ok':False}):self.service.tick()
        self.assertTrue(self.service.running)
        self.assertIsNotNone(self.service.session)
        self.service.frame_deadline=time.monotonic()-1;self.service.next_health=0
        with patch.object(self.service.body,'request',return_value={'ok':False}):self.service.tick()
        self.assertFalse(self.service.running)

    def test_fallback_speech_releases_frame_for_next_turn(self):
        self.ready_camera()
        file=self.root/'frame-fallback.jpg';file.write_bytes(b'old')
        self.service.frame=str(file)
        with patch('voice.subprocess.Popen',return_value=Playback()):
            self.service._speak('My connection is resting.')
            self.poll(lambda:self.service.state['turns_completed']==1)
        self.assertIsNone(self.service.frame_id)
        self.assertFalse(file.exists())

    def test_contextual_followup_reuses_last_image_without_capture(self):
        self.service.start_session();self.service.session['ready']=True
        file=self.root/'frame-context.jpg';file.write_bytes(b'image')
        self.service.last_visual={'path':str(file),'facing':'rear','captured_at':1,'fresh':True}
        with patch.object(self.service,'_submit',return_value={'ok':True}) as submit, patch.object(self.service,'_capture_frame') as capture:
            self.service.converse('Why do you think that?')
            capture.assert_not_called();self.assertFalse(submit.call_args.args[1]['fresh'])
        self.service.close_session();self.assertFalse(file.exists())

    def test_look_again_requests_new_photo(self):
        self.service.start_session();self.service.session['ready']=True
        with patch.object(self.service,'_capture_frame') as capture:
            self.service.converse('Look again, what about this one?')
            capture.assert_called_once()

    def test_explicit_search_intent_fast_path_preserves_query(self):
        self.assertEqual(self.service.search_intent('Please search the web for Fairphone repair'), 'Fairphone repair')
        self.assertEqual(self.service.search_intent('Look up the latest Ubuntu Touch release'), 'the latest Ubuntu Touch release')
        self.assertIsNone(self.service.search_intent('I feel curious today'))

    def test_search_subprocess_result_returns_to_same_turn(self):
        import sys
        result={'query':'test','results':[],'pages':[],'error':'No results'}
        script='import json; print(json.dumps({"phase":"reading"}),flush=True); print('+repr(json.dumps({'result':result}))+',flush=True)'
        self.service.turn='web-turn';self.service.state['state']='thinking'
        with patch.object(self.service,'guarded',return_value=[sys.executable,'-c',script]):
            self.service._start_web('test')
            self.poll(lambda:self.service.web_process is None)
        messages=[m for m in self.messages if m['command']=='web_result']
        self.assertEqual(len(messages),1);self.assertEqual(messages[0]['turn_id'],'web-turn')
        self.assertEqual(messages[0]['result']['error'],'No results')

    def test_cancel_terminates_search_without_resuming_or_speaking(self):
        import sys
        self.service.turn='cancel-web'
        with patch.object(self.service,'guarded',return_value=[sys.executable,'-c','import time;time.sleep(30)']):
            self.service._start_web('test');process=self.service.web_process
            start=time.monotonic();self.service.cancel()
        self.assertLess(time.monotonic()-start,1);self.assertIsNotNone(process.poll())
        self.assertIsNone(self.service.web_process)
        self.assertFalse([m for m in self.messages if m['command']=='web_result'])

    def test_search_timeout_returns_explicit_failure_evidence(self):
        import sys
        self.service.turn='timeout-web'
        with patch.object(self.service,'guarded',return_value=[sys.executable,'-c','import time;time.sleep(30)']):
            self.service._start_web('test');self.service.web_started-=19
            self.service._web_tick(time.monotonic())
        messages=[m for m in self.messages if m['command']=='web_result']
        self.assertEqual(messages[-1]['result']['pages'],[])
        self.assertIn('unavailable',messages[-1]['result']['error'])
        self.assertIsNone(self.service.web_process)

    def test_ambient_reply_is_short_lived_and_never_joins_conversation_history(self):
        self.service.state['state']='idle'
        message={'command':'ambient','episode_id':'e-1','text':'Ooh, brighter!', 'expires_at':time.time()+7}
        with patch('voice.subprocess.Popen',return_value=Playback()):
            self.assertTrue(self.service.command(message)['accepted'])
            self.poll(lambda:self.service.state.get('ambient_completed')==1)
        self.assertEqual(self.conversations,[]);self.assertEqual(self.service.state['turns_completed'],0)
        self.assertEqual(self.service.state['last_reply'],'')
        self.assertFalse(self.service.command(message)['accepted'])

    def test_ambient_speech_cannot_interrupt_camera_or_explicit_turn(self):
        self.service.state['state']='idle';self.service.turn='explicit'
        message={'command':'ambient','episode_id':'e-2','text':'We moved.', 'expires_at':time.time()+7}
        self.assertFalse(self.service.command(message)['accepted'])
        self.assertIsNone(self.service.ambient)
        message.update(episode_id='e-3',expires_at=time.time()-1)
        self.assertFalse(self.service.command(message)['accepted'])

    def test_expired_ambient_synthesis_never_starts_playback(self):
        from concurrent.futures import Future
        output=self.root/'voice-ambient.wav';output.write_bytes(b'old')
        future=Future();future.set_result({'engine':'fake'})
        self.service.ambient={'id':'e-old','expires_at':time.time()-1}
        self.service.future=future;self.service.job=('synthesize',self.service.generation,output)
        with patch('voice.subprocess.Popen') as popen:self.service._jobs();popen.assert_not_called()
        self.assertFalse(output.exists());self.assertEqual(self.service.state['state'],'idle')

    def test_presentation_is_keyed_to_turn_and_cancel_dismisses_it(self):
        self.service.presentation_turn='search-old'
        with patch.object(self.service.body,'request',return_value={'ok':True}) as request:
            self.service.present('update',phase='Reading')
            message=json.loads(request.call_args.args[0].split(' ',1)[1])
            self.assertEqual(message['turn_id'],'search-old')
            self.service.cancel()
            messages=[x.args[0] for x in request.call_args_list]
            self.assertTrue(any('"operation": "dismiss"' in x for x in messages))
        self.assertIsNone(self.service.presentation_turn)


if __name__=='__main__':unittest.main(verbosity=2)
