#!/usr/bin/env python3
"""Deterministic vocal ownership checks; no speaker, microphone, model or phone."""
from concurrent.futures import Future
import ctypes
from pathlib import Path
import io
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from voice import VoiceService, pulse_volume


class Peer:
    def __init__(self,path,directory):
        self.messages=[]
        self.status={'ok':True,'active':True,'visible':True,
                     'settings':{'vocal_enabled':True,'vocal_volume':.2}}
    def request(self,message):self.messages.append(message);return dict(self.status)
    def close(self):pass


class Recognizer:
    def __init__(self):self.last_pcm=None
    def recognize(self,pcm):self.last_pcm=pcm;return {'text':''}
    def stream(self):return object()
    def close(self):pass


class Synthesizer:
    primary=None;load_error=None
    def synthesize(self,*args):raise AssertionError('A creature call must never synthesize English')


class Buffer(io.BytesIO):
    def fileno(self):return 99


class Process:
    def __init__(self):
        self.returncode=None;self.terminated=False;self.stdout=Buffer();self.stdin=Buffer()
    def poll(self):return self.returncode
    def terminate(self):self.returncode=-15;self.terminated=True
    def kill(self):self.returncode=-9;self.terminated=True
    def wait(self,timeout=None):return self.returncode


class VocalTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='pip-vocal-test-');self.root=Path(self.temp.name)
        with patch('voice.Peer',Peer),patch('voice.socket.socket'),patch('voice.os.chmod'),\
                patch.object(VoiceService,'_load',return_value=(Recognizer(),Synthesizer())):
            self.service=VoiceService(self.root,self.root)
            self.service.future.result(timeout=1);self.service._jobs()
        self.now=100.;self.sequence=0;self.processes=[];self.arguments=[]
        self.clock=patch('voice.time.monotonic',side_effect=lambda:self.now);self.clock.start()
        self.popen=patch('voice.subprocess.Popen',side_effect=self.spawn);self.popen.start()
        folder=self.root/'vocal';folder.mkdir()
        for name,duration in [('01_curiosity.wav',.54),('02_recognition.wav',.76),
                              ('03_contentment.wav',2.45),('04_surprise.wav',.32),('05_playfulness.wav',.8),
                              ('06_uncertainty.wav',.91),('07_relaxation.wav',1.28)]:
            with wave.open(str(folder/name),'wb') as audio:
                audio.setparams((1,2,44100,0,'NONE','not compressed'))
                audio.writeframes(bytes(round(duration*44100)*2))
        for name in ('04_surprise_low.wav','04_surprise_high.wav'):
            (folder/name).write_bytes((folder/'04_surprise.wav').read_bytes())
        self.lease()

    def spawn(self,arguments,**kwargs):
        process=Process();self.processes.append(process);self.arguments.append(arguments);return process

    def tearDown(self):
        self.service.running=False;self.service.run()
        self.popen.stop();self.clock.stop();self.temp.cleanup()

    def lease(self,quiet=False):
        return self.service.command({'command':'vocal_quiet','quiet':quiet,'expires_at':self.now+1})

    def call(self,source='petting',**changes):
        self.sequence+=1
        message={'command':'vocal','call':'contentment' if source=='petting' else 'curiosity',
                 'source':source,'event_id':'event-'+str(self.sequence),
                 'expires_at':self.now+.4,'triggered_at':self.now}
        message.update(changes)
        return self.service.command(message)

    def test_call_uses_original_wav_guard_and_gain_without_speech_or_model(self):
        state=dict(self.service.state)
        self.assertTrue(self.call()['accepted'])
        arguments=self.arguments[0]
        self.assertTrue(arguments[0].endswith('/pip-guard'));self.assertEqual(arguments[1],'paplay')
        self.assertEqual(arguments[2],'--volume='+str(pulse_volume(.3)));self.assertEqual(Path(arguments[3]).name,'03_contentment.wav')
        self.assertIn('--property=media.role=multimedia',arguments)
        self.assertEqual(self.service.state,state)
        self.assertFalse(any(isinstance(m,dict) and m.get('command')=='converse' for m in self.service.mind.messages))
        self.assertEqual(self.service.vocal_state['event_to_spawn_ms'],0)

    def test_environment_has_half_setting_gain_and_only_supported_mapping(self):
        self.assertTrue(self.call('environment')['accepted']);self.assertEqual(self.arguments[0][2],'--volume=30419')
        self.assertFalse(self.call('environment',call='contentment')['ok'])
        self.assertFalse(self.call(call='recognition')['ok'])

    def test_contentment_boost_is_bounded_and_other_calls_keep_their_gain(self):
        for selected,expected in ((.1,.15),(.2,.3),(.35,.5),(.5,.5)):
            self.now+=100;self.lease()
            self.service.body.status['settings']['vocal_volume']=selected
            self.assertTrue(self.call()['accepted'])
            self.assertAlmostEqual(self.service.vocal_state['gain'],expected)
            self.service._stop_vocal()
        self.now+=100;self.lease()
        self.service.body.status['settings']['vocal_volume']=.35
        self.assertTrue(self.call('environment')['accepted'])
        self.assertAlmostEqual(self.service.vocal_state['gain'],.175)

    def test_gain_is_linear_amplitude_instead_of_raw_pulse_percentage(self):
        pulse=ctypes.CDLL('libpulse.so.0');decibels=pulse.pa_sw_volume_to_dB
        decibels.argtypes=[ctypes.c_uint32];decibels.restype=ctypes.c_double
        self.assertEqual(pulse_volume(0),0)
        self.assertEqual(pulse_volume(1),65536)
        self.assertAlmostEqual(decibels(pulse_volume(.2)),-13.9794,places=2)
        self.assertAlmostEqual(decibels(pulse_volume(.1)),-20,places=2)
        with patch('voice.pulse_volume',side_effect=OSError):
            self.assertFalse(self.call()['accepted'])
        self.assertEqual(self.processes,[])

    def test_surprise_cycles_bounded_gains_and_offline_pitch_variants_on_accepted_calls(self):
        for filename,semitones,factor in (('04_surprise.wav',0.,1.),('04_surprise_low.wav',-.5,.75),
                                         ('04_surprise_high.wav',.5,.9),('04_surprise.wav',0.,1.)):
            self.now+=100;self.lease()
            self.assertTrue(self.call('environment',call='surprise')['accepted'])
            self.assertAlmostEqual(self.service.vocal_state['gain'],.1*factor)
            self.assertEqual(self.service.vocal_state['variation_gain'],factor)
            self.assertEqual(Path(self.arguments[-1][3]).name,filename)
            self.assertEqual(self.service.vocal_state['variation_semitones'],semitones)
            self.service._stop_vocal()
        self.assertEqual(self.service.surprise_index,4)

    def test_surprise_shares_environment_cooldown_and_dropped_offers_do_not_advance_variation(self):
        self.assertFalse(self.call('arrival',call='surprise')['ok'])
        self.lease(quiet=True)
        self.assertFalse(self.call('environment',call='surprise')['accepted'])
        self.assertEqual(self.service.surprise_index,0)
        self.lease();self.assertTrue(self.call('environment',call='surprise')['accepted'])
        self.service._stop_vocal();self.now+=20;self.lease()
        self.assertFalse(self.call('environment',call='curiosity')['accepted'])
        self.assertFalse(self.call('environment',call='surprise')['accepted'])
        self.assertEqual(self.service.surprise_index,1)

    def test_arrival_requires_current_opted_in_face_and_yields_to_hand_or_touch(self):
        def arrival():return self.call('arrival',call='recognition')
        self.assertFalse(arrival()['accepted'])
        body=self.service.body.status
        body['settings']['passive_vision']=True
        body['passive_visual']={'available':True,'faces':1}
        body['following_hand']=True;self.assertFalse(arrival()['accepted'])
        body['following_hand']=False;body['touching']=True;self.assertFalse(arrival()['accepted'])
        body['touching']=False
        self.assertTrue(arrival()['accepted']);self.assertEqual(self.arguments[-1][2],'--volume=30419')
        self.assertEqual(Path(self.arguments[-1][3]).name,'02_recognition.wav')
        body['passive_visual']['available']=False
        self.service.acoustic_body=body;self.service._vocal_tick(self.now)
        self.assertIsNone(self.service.vocal_playback)

    def test_arrival_has_long_cooldown_and_cannot_bypass_quiet_or_speech(self):
        self.service.body.status['settings']['passive_vision']=True
        self.service.body.status['passive_visual']={'available':True,'faces':1}
        self.assertTrue(self.call('arrival',call='recognition')['accepted']);self.service._stop_vocal()
        self.now+=119;self.lease()
        self.assertFalse(self.call('arrival',call='recognition')['accepted'])
        self.now+=2;self.lease(quiet=True)
        self.assertFalse(self.call('arrival',call='recognition')['accepted'])
        self.lease();self.service.turn='explicit'
        self.assertFalse(self.call('arrival',call='recognition')['accepted'])
        self.service.turn=None
        self.assertTrue(self.call('arrival',call='recognition')['accepted'])

    def test_defaults_disabled_quiet_and_invalid_volume_degrade_to_silence(self):
        for settings in ({},{'vocal_enabled':False},{'vocal_enabled':True,'vocal_volume':0},
                         {'vocal_enabled':True,'vocal_volume':float('nan')}):
            self.service.body.status['settings']=settings
            self.assertFalse(self.call()['accepted'])
        self.service.body.status['settings']={'vocal_enabled':True,'vocal_volume':.2}
        self.lease(quiet=True);self.assertFalse(self.call()['accepted'])
        self.assertEqual(self.processes,[])

    def activity(self,event='catch-1',**changes):
        body=self.service.body.status
        body['settings']['independent_enabled']=True
        body['independent']={'active':True,'phase':'caught','id':'firefly-1','outcome_id':event}
        return self.call('activity',call='playfulness',event_id=event,activity_id='firefly-1',**changes)

    def test_activity_call_requires_current_catch_and_yields_on_touch(self):
        self.assertTrue(self.activity()['accepted'])
        self.assertEqual(Path(self.arguments[-1][3]).name,'05_playfulness.wav')
        self.assertAlmostEqual(self.service.vocal_state['gain'],.1)
        self.service.body.status['touching']=True
        self.service.acoustic_body=self.service.body.status
        self.service._vocal_tick(self.now)
        self.assertIsNone(self.service.vocal_playback)
        self.now+=130;self.lease()
        self.assertFalse(self.activity('catch-2')['accepted'])

    def test_activity_context_cannot_bypass_global_family_or_quiet_limits(self):
        self.assertTrue(self.activity()['accepted']);self.service._stop_vocal()
        self.now+=13;self.lease()
        self.assertFalse(self.activity('catch-2')['accepted'])
        self.now+=120;self.lease(quiet=True)
        self.assertFalse(self.activity('catch-3')['accepted'])
        self.lease();self.service.turn='explicit'
        self.assertFalse(self.activity('catch-4')['accepted'])
        self.service.turn=None
        self.assertTrue(self.activity('catch-5')['accepted']);self.service._stop_vocal()
        self.now+=1;self.lease()
        self.assertFalse(self.call('environment')['accepted'])

    def test_stale_activity_provenance_is_dropped_and_disable_cancels_playback(self):
        body=self.service.body.status
        body['settings']['independent_enabled']=True
        body['independent']={'active':True,'phase':'caught','id':'new-pursuit','outcome_id':'new-catch'}
        self.assertFalse(self.call('activity',call='playfulness',activity_id='old-pursuit',event_id='old-catch')['accepted'])
        self.assertTrue(self.activity()['accepted'])
        body['settings']['independent_enabled']=False
        self.service.acoustic_body=body;self.service._vocal_tick(self.now)
        self.assertIsNone(self.service.vocal_playback)

    def test_activity_vocabulary_requires_matching_current_event(self):
        for kind,call in (('discover','curiosity'),('caught','playfulness'),('miss','uncertainty'),
                          ('tidied','contentment'),('bounce','surprise'),('settled','relaxation')):
            self.now+=130;self.lease();body=self.service.body.status
            body['settings']['independent_enabled']=True
            body['independent']={'active':True,'id':'world','phase':'observe',
                'event':{'id':kind,'kind':kind,'call':call}}
            self.assertTrue(self.call('activity',call=call,activity_id='world',event_id=kind)['accepted'])
            if call=='contentment':self.assertAlmostEqual(self.service.vocal_state['gain'],.1)
            self.service._stop_vocal()
        self.now+=130;self.lease()
        self.assertFalse(self.call('activity',call='playfulness',activity_id='world',event_id='settled')['accepted'])

    def test_changing_activity_event_cancels_obsolete_sound(self):
        self.assertTrue(self.activity()['accepted'])
        self.service.body.status['independent']['event']={'id':'new','kind':'discover','call':'curiosity'}
        self.service.acoustic_body=self.service.body.status
        self.service._vocal_tick(self.now)
        self.assertIsNone(self.service.vocal_playback)

    def test_expired_duplicate_and_busy_contexts_are_dropped_without_queue(self):
        self.assertFalse(self.call(expires_at=self.now-.1)['accepted'])
        self.service.turn='deliberate'
        self.assertFalse(self.call(event_id='busy')['accepted'])
        self.service.turn=None
        self.assertFalse(self.call(event_id='busy')['accepted'])
        self.assertFalse(self.call(expires_at=self.now+10)['ok'])
        self.assertFalse(self.call(expires_at=float('nan'))['ok'])
        self.assertTrue(self.call()['accepted']);self.assertFalse(self.call()['accepted'])
        self.assertEqual(len(self.processes),1)

    def test_speech_loader_or_failure_does_not_disable_nonverbal_playback(self):
        self.service.future=Future();self.service.job=('load',0);self.service.state['state']='starting'
        try:self.assertTrue(self.call()['accepted'])
        finally:self.service.future.cancel();self.service.future=None;self.service.job=None
        self.service._stop_vocal();self.now+=100;self.lease()
        future=Future();future.set_exception(FileNotFoundError('No speech model'))
        self.service.future=future;self.service.job=('load',0);self.service._jobs()
        self.assertEqual(self.service.state['state'],'error')
        self.assertTrue(self.call()['accepted'])

    def test_speech_recognition_processing_and_camera_own_output(self):
        for field,value in [('capture',Process()),('session',{'id':'camera'}),('turn','conversation'),
                            ('pending_pcm',(0,b'pcm')),('pending_speech',(0,'words')),('web_process',Process())]:
            setattr(self.service,field,value)
            self.assertFalse(self.call()['accepted'])
            setattr(self.service,field,None)
        future=Future();self.service.future=future;self.service.job=('recognize',0)
        self.assertFalse(self.call()['accepted'])
        future.cancel();self.service.future=None;self.service.job=None
        self.assertEqual(self.processes,[])

    def test_passive_recorder_is_closed_before_playback_and_settles_after(self):
        self.service.body.status['settings']['passive_acoustic']=True
        passive=Process();self.service.passive_capture=passive
        original=self.spawn
        def spawn(arguments,**kwargs):
            self.assertTrue(passive.terminated);self.assertIsNone(self.service.passive_capture)
            return original(arguments,**kwargs)
        self.popen.stop();self.popen=patch('voice.subprocess.Popen',side_effect=spawn);self.popen.start()
        self.assertTrue(self.call()['accepted'])
        self.assertGreaterEqual(self.service.acoustic_resume,self.now+.3)
        self.service._acoustic_tick(self.now)
        self.assertIsNone(self.service.passive_capture)
        self.assertEqual(len(self.processes),1)
        self.service.command({'command':'cancel'})
        self.assertGreaterEqual(self.service.acoustic_resume,self.now+.3)
        self.service._acoustic_tick(self.now);self.assertEqual(len(self.processes),1)

    def test_completion_keeps_master_and_does_not_count_a_spoken_turn(self):
        self.assertTrue(self.call()['accepted']);self.processes[-1].returncode=0
        self.service._vocal_tick(self.now)
        self.assertIsNone(self.service.vocal_playback)
        self.assertTrue((self.root/'vocal/03_contentment.wav').exists())
        self.assertEqual(self.service.vocal_state['completed'],1)
        self.assertEqual(self.service.state['turns_completed'],0)
        self.assertEqual(self.service.state['state'],'idle')

    def test_global_and_source_cooldowns_prevent_repeated_stimuli(self):
        self.assertTrue(self.call()['accepted']);self.service._stop_vocal()
        self.now+=11;self.lease();self.assertFalse(self.call('environment')['accepted'])
        self.now+=2;self.lease();self.assertTrue(self.call('environment')['accepted']);self.service._stop_vocal()
        self.now+=18;self.lease();self.assertTrue(self.call()['accepted']);self.service._stop_vocal()
        self.now+=60;self.lease();self.assertFalse(self.call('environment')['accepted'])
        self.now+=12;self.lease();self.assertTrue(self.call('environment')['accepted'])

    def test_disable_background_stop_and_quiet_cancel_active_output(self):
        for action in ({'command':'vocal_settings','enabled':False,'volume':.2},
                       {'command':'background'}, {'command':'stop'},
                       {'command':'vocal_quiet','quiet':True,'expires_at':self.now+1}):
            self.service.running=True;self.service.vocal_disabled=False;self.now+=100;self.lease()
            action=dict(action)
            if action['command']=='vocal_quiet':action['expires_at']=self.now+1
            self.assertTrue(self.call()['accepted']);process=self.processes[-1]
            self.service.command(action)
            self.assertTrue(process.terminated);self.assertIsNone(self.service.vocal_playback)

    def test_foreground_optout_quiet_expiry_and_playback_deadline_cancel(self):
        self.assertTrue(self.call()['accepted']);process=self.processes[-1]
        self.now+=1.01;self.service._vocal_tick(self.now)
        self.assertTrue(process.terminated)
        self.now+=100;self.lease();self.assertTrue(self.call()['accepted']);process=self.processes[-1]
        self.service.acoustic_body=dict(self.service.body.status,active=False)
        self.service._vocal_tick(self.now);self.assertTrue(process.terminated)
        self.now+=100;self.lease();self.assertTrue(self.call()['accepted']);process=self.processes[-1]
        self.service.body.status['settings']['vocal_enabled']=False
        self.service.acoustic_body=dict(self.service.body.status)
        self.service._vocal_tick(self.now);self.assertTrue(process.terminated)
        self.service.body.status['settings']['vocal_enabled']=True
        self.now+=100;self.lease();self.assertTrue(self.call()['accepted']);process=self.processes[-1]
        self.now+=4;self.lease();self.service.acoustic_body_at=self.now
        self.service._vocal_tick(self.now);self.assertTrue(process.terminated)
        self.assertEqual(self.service.vocal_state['reason'],'Playback deadline')

    def test_hold_to_talk_cancels_call_before_even_checking_recognizer(self):
        self.assertTrue(self.call()['accepted']);process=self.processes[-1]
        self.service.state['recognizer_ready']=False
        self.assertFalse(self.service.begin()['ok'])
        self.assertTrue(process.terminated)
        self.assertEqual(len(self.processes),1)

    def test_camera_request_cancels_call_even_when_speech_not_ready(self):
        self.assertTrue(self.call()['accepted']);process=self.processes[-1]
        self.service.state['recognizer_ready']=False
        self.assertFalse(self.service.start_session()['ok']);self.assertTrue(process.terminated)

    def test_ptt_starts_immediately_but_excludes_vocal_tail_from_recognizer(self):
        self.assertTrue(self.call()['accepted']);process=self.processes[-1]
        with patch('voice.os.set_blocking'):
            self.assertTrue(self.service.begin()['ok'])
        self.assertTrue(process.terminated);self.assertIsNotNone(self.service.capture)
        self.assertEqual(self.service.capture_discard_bytes,9600)
        with patch('voice.os.read',side_effect=[b't'*9600,b'u'*8000,b'',b'',b'',b'']):
            self.service._read_audio()
            self.assertEqual(self.service.pcm,b'u'*8000)
            self.service.release()
        self.service.future.result(timeout=1);self.service._jobs()
        self.assertEqual(self.service.recognizer.last_pcm,b'u'*8000)

    def test_camera_listening_excludes_tail_and_noop_cancel_does_not_extend_it(self):
        self.assertTrue(self.call()['accepted']);self.service._stop_vocal()
        self.now+=.1;self.service._stop_vocal();self.service._stop_vocal()
        self.service.session={'ready':True,'muted':False}
        with patch('voice.os.set_blocking'):self.service._listen_session()
        self.assertEqual(self.service.capture_discard_bytes,6400)
        with patch('voice.os.read',side_effect=[b't'*6400,b'u'*4000,b'']):self.service._read_audio()
        self.assertEqual(self.service.pcm,b'u'*4000)

    def test_missing_asset_and_missing_backend_are_silent(self):
        (self.root/'vocal/03_contentment.wav').unlink()
        self.assertFalse(self.call()['accepted']);self.assertEqual(self.processes,[])
        with patch('voice.subprocess.Popen',side_effect=FileNotFoundError):
            self.assertFalse(self.call('environment')['accepted'])
        self.assertIsNone(self.service.vocal_playback);self.assertEqual(self.service.state['state'],'idle')

    def test_automatic_english_is_always_discarded(self):
        self.assertFalse(self.service.command({'command':'ambient','text':'Hello there!'})['accepted'])
        self.assertEqual(self.processes,[]);self.assertIsNone(self.service.future)

    def test_invalid_quiet_lease_fails_closed_and_no_backlog_replays(self):
        self.assertTrue(self.call()['accepted']);process=self.processes[-1]
        self.assertFalse(self.service.command({'command':'vocal_quiet','quiet':False,'expires_at':float('inf')})['ok'])
        self.assertTrue(process.terminated)
        self.now+=100;self.assertFalse(self.call(event_id='suppressed')['accepted'])
        self.lease();self.assertFalse(self.call(event_id='suppressed')['accepted'])
        self.assertTrue(self.call()['accepted'])

    def test_quiet_heartbeats_do_not_disable_existing_passive_awareness(self):
        self.service.acoustic_resume=0
        self.lease(quiet=True);self.now+=.3;self.lease(quiet=True)
        self.assertEqual(self.service.acoustic_resume,0)


if __name__=='__main__':unittest.main(verbosity=2)
