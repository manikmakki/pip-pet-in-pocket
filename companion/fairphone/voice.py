#!/usr/bin/env python3
"""Foreground speech and camera sessions. Audio and visual context are ephemeral."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes
import json
import math
import os
import re
from pathlib import Path
import select
import signal
import socket
import struct
import subprocess
import time
import uuid
import wave

from speech import Voice, Vosk
from web_tool import validate_result
from acoustic import AcousticAwareness
from independent import ACTIVITY_CALLS


# Original masters stay unchanged; surprise also has two approved offline derivatives.
VOCAL_FILES={'curiosity':'01_curiosity.wav','recognition':'02_recognition.wav',
             'contentment':'03_contentment.wav','surprise':'04_surprise.wav',
             'playfulness':'05_playfulness.wav','uncertainty':'06_uncertainty.wav',
             'relaxation':'07_relaxation.wav'}
VOCAL_GLOBAL_COOLDOWN=12.0
VOCAL_COOLDOWNS={'petting':30.0,'environment':90.0,'arrival':120.0,'activity':120.0}
VOCAL_DEFAULT_VOLUME=.20
VOCAL_MAX_VOLUME=.50
CONTENTMENT_GAIN=1.5  # Help the low petting call carry; retain the 0.50 ceiling.
SURPRISE_VARIANTS=(('04_surprise.wav',0.,1.),('04_surprise_low.wav',-.5,.75),
                   ('04_surprise_high.wav',.5,.9))


def pulse_volume(linear_gain):
    """Convert amplitude gain with libpulse; pa_volume_t is not a linear scale."""
    pulse=ctypes.CDLL('libpulse.so.0')
    convert=pulse.pa_sw_volume_from_linear
    convert.argtypes=[ctypes.c_double];convert.restype=ctypes.c_uint32
    return convert(linear_gain)


class Peer:
    def __init__(self,path,directory):
        self.path=str(path);self.directory=Path(directory)
        self._open()
    def _open(self):
        self.local=self.directory/('voice-peer-'+uuid.uuid4().hex[:12]+'.sock')
        self.socket=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
        self.socket.bind(str(self.local));self.socket.settimeout(.25)
    def request(self,message):
        payload=message.encode() if isinstance(message,str) else json.dumps(message,ensure_ascii=False).encode()
        try:
            self.socket.sendto(payload,self.path)
            return json.loads(self.socket.recv(65536))
        except (OSError,ValueError):
            # A late datagram belongs to this old request, never a future request.
            self.socket.close();self.local.unlink(missing_ok=True)
            # Rotate the pathname too: a delayed server still has the old
            # address and must not deliver its reply to the replacement socket.
            self._open()
            return {'ok':False,'error':'Service unavailable'}
    def close(self):self.socket.close();self.local.unlink(missing_ok=True)


def terminate(process):
    if process and process.poll() is None:
        process.terminate()
        try:process.wait(timeout=1)
        except subprocess.TimeoutExpired:process.kill();process.wait()


class VoiceService:
    def __init__(self,runtime,assets):
        self.runtime=Path(runtime);self.assets=Path(assets)
        self.path=self.runtime/'voice.sock'
        self.server=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
        self.server.bind(str(self.path));os.chmod(self.path,0o600)
        self.server.setblocking(False)
        self.body=Peer(self.runtime/'face.sock',runtime)
        self.mind=Peer(self.runtime/'mind.sock',runtime)
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='pip-local-speech')
        self.recognizer=None;self.synthesizer=None
        self.future=self.pool.submit(self._load)
        self.job=('load',0)
        self.generation=0;self.capture=None;self.capture_started=0;self.pcm=bytearray()
        self.playback=None;self.playback_file=None
        self.turn=None;self.turn_started=0;self.next_poll=0;self.notice_until=0
        self.web_process=None;self.web_buffer=bytearray();self.web_started=0;self.web_query=None
        self.web_phase='';self.sources=[];self.presentation_turn=None;self.ambient=None;self.ambient_ids=[]
        self.running=True
        self.next_health=0;self.health_failures=0
        self.pending_pcm=None;self.pending_speech=None
        self.session=None;self.stream=None;self.stream_final=False;self.resume_at=0
        self.frame=None;self.frame_id=None;self.frame_deadline=0;self.last_visual=None
        self.session_metrics={"utterances":0,"empty_segments":0,"frames":0}
        self.state={'state':'starting','message':'Waking up','turn_id':None,'last_transcript':'',
                    'last_reply':'','recognizer_ready':False,'audio_retained':False,
                    'stt':None,'tts':None,'last_error':None,'turns_completed':0}
        self.passive_capture=None;self.passive_pcm=bytearray();self.acoustic=AcousticAwareness()
        self.acoustic_body=None;self.acoustic_body_at=0;self.acoustic_resume=0
        self.acoustic_suppressed=0;self.acoustic_retry=0;self.acoustic_fault=None
        self.acoustic_reported=None;self.acoustic_report_at=0;self.passive_read_at=0
        self.acoustic_reason='Sound awareness is off'
        self.vocal_playback=None;self.vocal_call=None;self.vocal_deadline=0
        self.vocal_capture_resume=0;self.capture_discard_bytes=0
        self.vocal_quiet=True;self.vocal_quiet_until=0;self.vocal_disabled=False
        self.vocal_ids=[];self.vocal_last=None;self.vocal_last_source={}
        self.surprise_index=0
        self.vocal_state={'active':False,'call':None,'accepted':0,'dropped':0,
                          'completed':0,'cancelled':0,'reason':'Experiment is off'}

    def _load(self):return Vosk(self.assets),Voice(self.assets)
    def guarded(self,arguments):return [str(Path(__file__).with_name('pip-guard')),*arguments]
    def _stop_passive(self,reason='Explicit interaction',settle=.3):
        """Close the optional idle recorder before another microphone owner starts.

        Termination has a short bounded budget. If even SIGKILL cannot be reaped,
        keep the handle and fail closed rather than start a competing recorder.
        """
        self.acoustic_reason=reason
        self.acoustic_resume=max(self.acoustic_resume,time.monotonic()+settle)
        self.passive_pcm.clear();self.acoustic.pause()
        process=self.passive_capture
        if process is None:return True
        if process.poll() is None:
            try:
                process.terminate()
                try:process.wait(timeout=.03)
                except subprocess.TimeoutExpired:
                    process.kill()
                    try:process.wait(timeout=.03)
                    except subprocess.TimeoutExpired:
                        self.acoustic_fault='Microphone teardown unavailable'
                        return False
            except OSError:
                if process.poll() is None:return False
        process.stdout.close()
        if process.stdin:process.stdin.close()
        self.passive_capture=None
        return True

    def _acoustic_status(self,now):
        value={'active':self.passive_capture is not None and self.passive_capture.poll() is None,
               'available':self.acoustic_fault is None,'reason':self.acoustic_reason,
               'events':self.acoustic.events,'level':round(self.acoustic.level,4)}
        signature=(value['active'],value['available'],value['reason'])
        if signature!=self.acoustic_reported or now-self.acoustic_report_at>=1:
            self.body.request('acoustic_state '+json.dumps(value))
            self.acoustic_reported=signature;self.acoustic_report_at=now
        return value

    def _acoustic_tick(self,now):
        body=self.acoustic_body
        fresh=isinstance(body,dict) and now-self.acoustic_body_at<=.5
        settings=body.get('settings') if fresh else None
        opted=isinstance(settings,dict) and settings.get('passive_acoustic') is True
        foreground=fresh and body.get('visible') is True and body.get('active') is True
        haptics=body.get('haptics') if fresh else None
        own_haptic=isinstance(haptics,dict) and haptics.get('active') is True
        busy=(self.capture or self.session or self.playback or self.vocal_playback or self.turn or self.future or self.pending_pcm
              or self.pending_speech or self.web_process or self.state['state']!='idle')
        if not self.running or not opted or not foreground:
            self._stop_passive('Sound awareness is off' if not opted else 'Sound awareness paused')
        elif own_haptic or now<self.acoustic_suppressed:
            self._stop_passive('Pausing for Pip\'s own sounds')
        elif busy:
            self._stop_passive('Explicit interaction')
        elif now<self.acoustic_resume:
            self._stop_passive('Settling',settle=0)
        elif now<self.acoustic_retry:
            self._stop_passive('Microphone unavailable',settle=0)
        else:
            if self.passive_capture is None:
                try:
                    environment=dict(os.environ,XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}')
                    self.passive_capture=subprocess.Popen(self.guarded(['--lease-stdin','parecord','--raw','--format=s16le',
                        '--rate=16000','--channels=1','--device=source.primary_input']),stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,env=environment)
                    os.set_blocking(self.passive_capture.stdout.fileno(),False)
                    os.set_blocking(self.passive_capture.stdin.fileno(),False)
                    self.passive_read_at=now;self.acoustic_fault=None
                except OSError:
                    self._stop_passive('Microphone unavailable')
                    self.acoustic_fault='Microphone capture unavailable';self.acoustic_retry=now+5
            if self.passive_capture is not None:
                if self.passive_capture.poll() is not None:
                    self._stop_passive('Microphone unavailable')
                    self.acoustic_fault='Microphone capture unavailable';self.acoustic_retry=now+5
                elif now-self.passive_read_at>.4:
                    self._stop_passive('Discarding delayed audio')
                else:
                    self.acoustic_reason='Local sound awareness'
                    try:
                        # Never renew past the cached foreground/consent expiry.
                        # The guard closes capture independently if this worker stalls.
                        grant=struct.pack('<Q',int((self.acoustic_body_at+.5)*1e9))
                        if os.write(self.passive_capture.stdin.fileno(),grant)!=len(grant):raise OSError('Incomplete capture lease')
                        self._read_passive(now)
                    except OSError:
                        self._stop_passive('Microphone unavailable')
                        self.acoustic_fault='Microphone capture unavailable';self.acoustic_retry=now+5
        self._acoustic_status(now)

    def _read_passive(self,now):
        # No utterance buffer, recognizer, text, worker queue, or file is involved.
        # Bound each drain to 400 ms; a backed-up pipe is discarded wholesale.
        self.passive_read_at=now
        block=bytearray()
        while len(block)<12800:
            try:chunk=os.read(self.passive_capture.stdout.fileno(),min(4096,12800-len(block)))
            except BlockingIOError:break
            if not chunk:break
            block.extend(chunk)
        if len(block)>=12800:
            self._stop_passive('Discarding delayed audio');return
        self.passive_pcm.extend(block)
        while len(self.passive_pcm)>=1600:
            pcm=bytes(self.passive_pcm[:1600]);del self.passive_pcm[:1600]
            event=self.acoustic.feed(pcm,now)
            if event:self.body.request('acoustic_event '+json.dumps(event))

    def display(self,state,message=''):
        self.state.update(state=state,message=message)
        self.body.request('voice_state '+json.dumps({'state':state,'message':message,'ambient':self.ambient is not None},ensure_ascii=False))
        if self.presentation_turn and state in ('searching','reading','thinking','speaking'):
            self.present('update',phase=message or state)

    def cancel(self):
        self._stop_vocal('Explicit interaction')
        self._stop_passive()
        self.present('dismiss');self.presentation_turn=None;self.ambient=None
        self.generation+=1
        self.notice_until=0
        self._stop_web();self.set_sources([]);self.state.pop('web',None)
        old_turn=self.turn
        self.turn=None;self.resume_at=0;self.stream=None;self.stream_final=False
        self._clear_frame()
        if self.session:self.session["pending_text"]=None
        self.pending_pcm=None;self.pending_speech=None
        terminate(self.playback);self.playback=None
        if self.playback_file:self.playback_file.unlink(missing_ok=True);self.playback_file=None
        if self.capture:
            terminate(self.capture);self.capture.stdout.close();self.capture=None
        self.pcm.clear()
        self.mind.request({"command":"cancel_conversation","turn_id":old_turn} if old_turn else {"command":"cancel_conversation"})

    def _clear_frame(self,drop_cache=False):
        cached=self.last_visual.get('path') if self.last_visual else None
        if self.frame and self.frame!=cached:Path(self.frame).unlink(missing_ok=True)
        self.frame=None;self.frame_id=None;self.frame_deadline=0
        if drop_cache:
            if cached:Path(cached).unlink(missing_ok=True)
            self.last_visual=None

    @staticmethod
    def visual_intent(text):
        normalized=re.sub(r"[^a-z ]","",text.lower().replace("’", "'"))
        return bool(re.search(r"\b(whats this|what is this|look at this|what am i looking at|identify this|what kind of .+ is this|what about this one|look again|take another look|what do you see now|read this|identify that)\b",normalized))

    def begin(self):
        # Capture priority applies even while speech recognition is waking up.
        if not self._stop_vocal('Hold to talk'):return {'ok':False,'error':'Audio output unavailable'}
        if not self.state['recognizer_ready']:
            self.display('error','Speech is still waking up');self.notice_until=time.monotonic()+2
            return {'ok':False,'error':'Recognizer not ready'}
        self.cancel()
        if not self._stop_passive():return {'ok':False,'error':'Microphone unavailable'}
        self.state.update(last_error=None,last_transcript='',last_reply='',turn_id=None)
        environment=dict(os.environ,XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}')
        self.capture=subprocess.Popen(self.guarded(['parecord','--raw','--format=s16le','--rate=16000',
            '--channels=1','--device=source.primary_input']),stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,env=environment)
        self._capture_vocal_settle()
        os.set_blocking(self.capture.stdout.fileno(),False)
        self.capture_started=time.monotonic();self.display('listening','Listening')
        return {'ok':True}

    def _read_audio(self):
        if self.capture is None:return
        while len(self.pcm)<480000:
            try:block=os.read(self.capture.stdout.fileno(),min(16384,480000-len(self.pcm)))
            except BlockingIOError:break
            if not block:break
            discard=min(len(block),self.capture_discard_bytes)
            self.capture_discard_bytes-=discard;block=block[discard:]
            self.pcm.extend(block)

    def _capture_vocal_settle(self):
        # Start deliberate capture immediately, but exclude a cancelled call's
        # residual speaker tail from Vosk. At 16 kHz mono s16 this is <=9,600
        # initial bytes (300 ms); an immediately spoken leading edge may be lost.
        samples=round(max(0.,self.vocal_capture_resume-time.monotonic())*16000)
        self.capture_discard_bytes=samples*2

    def release(self):
        if self.capture is None:return {'ok':True,'capturing':False}
        self._read_audio();terminate(self.capture);self._read_audio()
        returncode=self.capture.returncode
        self.capture.stdout.close();self.capture=None
        pcm=bytes(self.pcm[:len(self.pcm)//2*2]);self.pcm.clear()
        if len(pcm)<3200:
            if returncode not in (0,-15):
                self.state['last_error']='Microphone capture unavailable'
                self.display('error','Microphone is resting');self.notice_until=time.monotonic()+3
                return {'ok':False,'error':'Microphone capture unavailable'}
            self.display('idle','Hold to talk');return {'ok':True,'heard':False}
        if self.future is not None:
            self.pending_pcm=(self.generation,pcm)
            self.display('transcribing','Finding the words')
            return {'ok':True,'queued':True}
        self.display('transcribing','Finding the words')
        self.future=self.pool.submit(self.recognizer.recognize,pcm)
        self.job=('recognize',self.generation)
        return {'ok':True}

    @staticmethod
    def search_intent(text):
        match=re.match(r"^(?:hey pip[, ]+)?(?:please )?(?:search (?:the web|online|the internet)(?: for)?|look up|look online for)\s+(.+)",text.strip(),re.I)
        if not match:return None
        query=re.split(r'[.!?](?:\s|$)',match.group(1),maxsplit=1)[0]
        return ' '.join(query.split())[:256] or None

    def _submit(self,text,visual=None):
        if not isinstance(text,str) or not text.strip() or len(text)>1000:
            return {'ok':False,'error':'Expected 1–1000 characters'}
        self._stop_vocal('Conversation');self._stop_passive()
        self.turn=uuid.uuid4().hex;self.state['turn_id']=self.turn
        self.state['last_transcript']=text.strip()
        reply=self.mind.request({'command':'converse','turn_id':self.turn,'text':text.strip(),
                                 'visual':visual,'camera_available':True,'web_available':True,'search_query':self.search_intent(text)})
        if not reply.get('ok'):
            self._speak("My connection is resting. I'm still here with you.")
        else:
            self.turn_started=time.monotonic();self.next_poll=0
            self.display('thinking','Thinking')
        return {'ok':True,'turn_id':self.turn}

    def present(self,operation,**fields):
        if self.presentation_turn:
            return self.body.request('presentation '+json.dumps(dict(operation=operation,
                turn_id=self.presentation_turn,**fields),ensure_ascii=False))
        return {'ok':True,'accepted':False}

    def ambient_reply(self,message):
        # Compatibility with older senders must never restore automatic English.
        return {'ok':True,'accepted':False,'reason':'Automatic speech is replaced by nonverbal calls'}

    def _stop_vocal(self,reason='Cancelled',completed=False):
        process=self.vocal_playback
        if process is not None:
            if process.poll() is None:
                try:
                    process.terminate()
                    try:process.wait(timeout=.03)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        try:process.wait(timeout=.03)
                        except subprocess.TimeoutExpired:
                            self.vocal_state['reason']='Audio teardown unavailable';return False
                except OSError:
                    if process.poll() is None:return False
            self.vocal_state['completed' if completed else 'cancelled']+=1
            self.vocal_capture_resume=time.monotonic()+.3
            # Renew settling only for real output. Quiet-policy heartbeats must
            # not suspend existing passive sound awareness throughout the night.
            self.acoustic_resume=max(self.acoustic_resume,time.monotonic()+.3)
        self.vocal_playback=None;self.vocal_call=None;self.vocal_deadline=0
        self.vocal_state.update(active=False,call=None,reason=reason)
        return True

    def _vocal_body_reason(self,body,source,activity_id=None,event_id=None,call=None):
        settings=body.get('settings',{})
        if not isinstance(settings,dict):settings={}
        if (not body.get('ok') or body.get('visible') is not True or body.get('active') is not True):
            return 'Foreground body unavailable'
        if self.vocal_disabled or settings.get('vocal_enabled') is not True:return 'Experiment is off'
        if settings.get('open'):return 'Settings are open'
        if source=='activity':
            activity=body.get('independent') or {}
            event=activity.get('event') or {}
            current=(event.get('id')==event_id and event.get('call')==call and
                     ACTIVITY_CALLS.get(event.get('kind'))==call)
            # Compatible with the first firefly slice during rolling updates.
            if not event:current=activity.get('phase')=='caught' and activity.get('outcome_id')==event_id and call=='playfulness'
            if (settings.get('independent_enabled') is not True or body.get('touching') or body.get('visual_active') or
                    activity.get('active') is not True or not current or
                    not activity_id or activity.get('id')!=activity_id):
                return 'Activity context expired or interrupted'
        if source in ('environment','arrival') and body.get('following_hand'):return 'Hand attention has priority'
        if source=='arrival':
            visual=body.get('passive_visual') or {}
            if (not isinstance(visual,dict) or settings.get('passive_vision') is not True or visual.get('available') is not True or
                    not visual.get('faces') or body.get('touching')):
                return 'Arrival context unavailable'
        return None

    def _vocal_busy(self):
        # Loading/failure of Vosk/Piper does not disable the local creature voice.
        deliberate_job=self.future is not None and (not self.job or self.job[0]!='load')
        return bool(self.session or self.capture or self.playback or self.turn or deliberate_job or
                    self.pending_pcm or self.pending_speech or self.web_process)

    def vocal(self,message):
        now=time.monotonic();call=message.get('call');source=message.get('source')
        event=message.get('event_id');expires=message.get('expires_at')
        mapping=(source,call) in (('petting','contentment'),('environment','curiosity'),
                ('environment','surprise'),('arrival','recognition')) or (source=='activity' and call in ACTIVITY_CALLS.values())
        if (call not in VOCAL_FILES or not mapping or
                not isinstance(event,str) or not 0<len(event)<=64 or type(expires) not in (int,float) or
                not math.isfinite(expires) or expires>now+1):
            return {'ok':False,'error':'Invalid nonverbal call'}
        def drop(reason):
            self.vocal_state['dropped']+=1;self.vocal_state['reason']=reason
            return {'ok':True,'accepted':False,'reason':reason}
        if expires<now:return drop('Expired context')
        if event in self.vocal_ids:return drop('Already considered')
        self.vocal_ids.append(event);self.vocal_ids=self.vocal_ids[-64:]
        if not self.running:return drop('Stopped')
        if self.vocal_quiet or now>=self.vocal_quiet_until:return drop('Quiet')
        if self._vocal_busy() or self.vocal_playback:return drop('Other interaction has priority')
        if self.vocal_last is not None and now-self.vocal_last<VOCAL_GLOBAL_COOLDOWN:return drop('Global cooldown')
        if source in self.vocal_last_source and now-self.vocal_last_source[source]<VOCAL_COOLDOWNS[source]:
            return drop('Episode cooldown')
        body=self.body.request('status')
        self.acoustic_body=body if body.get('ok') else None;self.acoustic_body_at=time.monotonic()
        reason=self._vocal_body_reason(body,source,message.get('activity_id'),event,call)
        if reason:return drop(reason)
        volume=body.get('settings',{}).get('vocal_volume',VOCAL_DEFAULT_VOLUME)
        if type(volume) not in (int,float) or not math.isfinite(volume):return drop('Invalid volume')
        volume=max(0.,min(VOCAL_MAX_VOLUME,volume))*(1. if source=='petting' else .5)
        if call=='contentment' and source=='petting':volume=min(VOCAL_MAX_VOLUME,volume*CONTENTMENT_GAIN)
        filename,semitones,variation=(SURPRISE_VARIANTS[self.surprise_index%len(SURPRISE_VARIANTS)]
                                     if call=='surprise' else (VOCAL_FILES[call],0.,1.))
        volume*=variation
        if volume<=0:return drop('Muted')
        try:output_volume=pulse_volume(volume)
        except (OSError,AttributeError):return drop('Audio volume conversion unavailable')
        file=self.assets/'vocal'/filename
        try:
            with wave.open(str(file),'rb') as audio:
                if (audio.getframerate(),audio.getnchannels(),audio.getsampwidth(),audio.getcomptype())!=(44100,1,2,'NONE'):
                    return drop('Unsupported vocal asset')
                duration=audio.getnframes()/audio.getframerate()
                if not 0<duration<=3:return drop('Unsupported vocal duration')
        except (OSError,EOFError,wave.Error):return drop('Vocal asset unavailable')
        if not self._stop_passive('Pip is vocalizing'):return drop('Microphone teardown unavailable')
        started=time.monotonic()
        if started>=expires or self.vocal_quiet or started>=self.vocal_quiet_until:return drop('Expired context')
        try:
            self.vocal_playback=subprocess.Popen(self.guarded(['paplay','--volume='+str(output_volume),str(file),
                '--property=media.role=multimedia']),
                env=dict(os.environ,XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}'),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except OSError:return drop('Audio playback unavailable')
        self.vocal_call={'call':call,'source':source,'event_id':event,'variant':filename,
                         'activity_id':message.get('activity_id') if source=='activity' else None}
        self.vocal_deadline=started+duration+1
        self.vocal_last=started;self.vocal_last_source[source]=started
        if call=='surprise':self.surprise_index+=1
        spawned=time.monotonic()
        self.vocal_state.update(active=True,call=dict(self.vocal_call),reason='Playing',gain=volume,
                                variation_gain=variation,
                                variation_semitones=semitones,
                                pulse_volume=output_volume,
                                accepted=self.vocal_state['accepted']+1,
                                request_to_spawn_ms=round((spawned-now)*1000,3),last_exit_code=None)
        triggered=message.get('triggered_at')
        if type(triggered) in (int,float) and math.isfinite(triggered) and 0<=spawned-triggered<=1:
            self.vocal_state['event_to_spawn_ms']=round((spawned-triggered)*1000,3)
        return {'ok':True,'accepted':True,'gain':volume}

    def _vocal_tick(self,now):
        if not self.vocal_playback:return
        if self.vocal_quiet or now>=self.vocal_quiet_until:self._stop_vocal('Quiet');return
        if self._vocal_busy():self._stop_vocal('Other interaction has priority');return
        body=self.acoustic_body
        if not isinstance(body,dict) or now-self.acoustic_body_at>.5:
            self._stop_vocal('Foreground status expired');return
        reason=self._vocal_body_reason(body,self.vocal_call['source'],self.vocal_call.get('activity_id'),self.vocal_call['event_id'],self.vocal_call['call'])
        if reason:self._stop_vocal(reason);return
        if self.vocal_playback.poll() is not None:
            self.vocal_state['last_exit_code']=self.vocal_playback.returncode
            failed=self.vocal_playback.returncode!=0
            self._stop_vocal('Audio playback failed' if failed else 'Completed',completed=not failed)
        elif now>=self.vocal_deadline:self._stop_vocal('Playback deadline')

    def set_sources(self,sources):
        self.sources=sources[:4]
        self.present('update',sources=self.sources)
        self.body.request('voice_sources '+json.dumps({'sources':self.sources},ensure_ascii=False))

    def _stop_web(self):
        if self.web_process:
            terminate(self.web_process)
            self.web_process.stdout.close();self.web_process=None
        self.web_buffer.clear();self.web_query=None

    def _start_web(self,query):
        self._stop_web();self.web_query=query;self.web_started=time.monotonic();self.web_phase='searching'
        self.presentation_turn=None if self.session else self.turn
        self.present('search',query=query,phase='Searching the web')
        self.display('searching','Searching the web')
        try:
            self.web_process=subprocess.Popen(self.guarded(['python3',str(Path(__file__).with_name('web_tool.py')),
                '--assets',str(self.assets)]),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            self.web_process.stdin.write(json.dumps({'query':query}).encode());self.web_process.stdin.close()
            os.set_blocking(self.web_process.stdout.fileno(),False)
        except OSError:self._finish_web(None)

    def _finish_web(self,result):
        query=self.web_query
        self._stop_web()
        try:
            result=validate_result(result)
            if result['query']!=query:raise ValueError('Search query mismatch')
        except (ValueError,TypeError):
            result={'query':query,'results':[],'pages':[],'error':'Search unavailable; no verified web evidence'}
        self.set_sources([{'title':hit['title'],'url':hit['url'],'read':any(page.get('requested_url',page['url'])==hit['url'] for page in result['pages'])} for hit in result['results']])
        response=self.mind.request({'command':'web_result','turn_id':self.turn,'result':result})
        self.state['web']={'query':query,'results':len(result['results']),'pages':len(result['pages']),
                           'error':result['error'],'seconds':round(time.monotonic()-self.web_started,3)}
        if response.get('ok'):
            self.turn_started=time.monotonic();self.display('thinking','Thinking about what I found' if result['results'] else 'No useful results')
        else:self._speak("I couldn't finish that lookup. I'm still here with you.")

    def _web_tick(self,now):
        process=self.web_process
        if process is None:return
        while len(self.web_buffer)<=40000:
            try:block=os.read(process.stdout.fileno(),8192)
            except BlockingIOError:break
            if not block:break
            self.web_buffer.extend(block)
        if len(self.web_buffer)>40000 or now-self.web_started>18:
            self._finish_web(None);return
        if b'"phase": "reading"' in self.web_buffer and self.web_phase!='reading':
            self.web_phase='reading';self.display('reading','Reading what I found')
        if process.poll() is not None:
            try:
                messages=[json.loads(line) for line in self.web_buffer.splitlines()]
                result=next(message['result'] for message in messages if 'result' in message)
            except (ValueError,KeyError,StopIteration):result=None
            self._finish_web(result)

    def converse(self,text):
        if not isinstance(text,str) or not text.strip() or len(text)>1000:
            return {'ok':False,'error':'Expected 1–1000 characters'}
        if self.session:
            self.session['retry']=False
            if self.visual_intent(text):return self._fresh_look(text)
            visual=dict(self.last_visual,fresh=False) if self.last_visual else None
            return self._submit(text,visual)
        if self.visual_intent(text):return self.start_session(text)
        return self._submit(text)

    def _fresh_look(self,text):
        self.cancel()
        self.session['pending_text']=text.strip()
        self.state['last_transcript']=text.strip()
        if self.session['ready']:self._capture_frame()
        return {'ok':True,'status':'looking'}

    def camera_command(self,operation,**fields):
        return self.body.request('camera '+json.dumps(dict(operation=operation,**fields)))

    def start_session(self,text=None):
        if not self._stop_vocal('Camera session'):return {'ok':False,'error':'Audio output unavailable'}
        if not self.state['recognizer_ready']:return {'ok':False,'error':'Speech is not ready'}
        self.cancel()
        session_id=uuid.uuid4().hex
        result=self.mind.request({'command':'session_start','session_id':session_id})
        if not result.get('ok'):return {'ok':False,'error':'Mind unavailable'}
        self.session={'id':session_id,'generation':1,'facing':'rear','ready':False,
                      'muted':False,'pending_text':text,'deadline':time.monotonic()+8,'retry':False}
        self._open_camera()
        return {'ok':True,'session_id':session_id}

    def _open_camera(self):
        self.display('opening','Opening camera')
        result=self.camera_command('start',session_id=self.session['id'],
            camera_generation=self.session['generation'],facing=self.session['facing'])
        if not result.get('ok'):self.close_session('The camera could not open')

    def close_session(self,error=None):
        print("PIP_SESSION_END "+(error or "closed"),flush=True)
        self.cancel();self._clear_frame(drop_cache=True)
        self.session=None
        self.camera_command('stop')
        self.mind.request({'command':'session_close'})
        self.state.update(last_transcript='',last_reply='',turn_id=None,stt=None,tts=None)
        self.display('error' if error else 'idle',error or 'Hold to talk')
        if error:self.notice_until=time.monotonic()+4
        return {'ok':True}

    def switch_camera(self):
        if not self.session:return {'ok':False,'error':'No camera session'}
        text=self.session['pending_text']
        # The latest utterance can be retried once; later switches return to listening.
        if text or self.turn:
            text=None if self.session['retry'] else (text or self.state['last_transcript'])
            self.session['retry']=True
        self.cancel();self._clear_frame(drop_cache=True)
        self.session.update(generation=self.session['generation']+1,
            facing='front' if self.session['facing']=='rear' else 'rear',
            ready=False,pending_text=text,deadline=time.monotonic()+8)
        self._open_camera();return {'ok':True}

    def microphone(self):
        if not self.session:return {'ok':False,'error':'No camera session'}
        listening=self.capture is not None
        self.cancel()
        self.session['muted']=listening
        if listening:self.display('paused','Microphone paused')
        else:self.resume_at=time.monotonic()+.05
        return {'ok':True}

    def _capture_frame(self):
        if self.frame_id:return
        self.frame_id=uuid.uuid4().hex;self.frame_deadline=time.monotonic()+5
        self.display('looking','Looking')
        if not self.camera_command('capture',frame_id=self.frame_id).get('ok'):
            self.close_session('I could not take a look')

    def camera_event(self,event):
        if (not self.session or event.get('session_id')!=self.session['id'] or
                event.get('camera_generation')!=self.session['generation']):
            self._remove_camera_file(event.get('path'));return
        state=event.get('state')
        if state=='error':self.close_session('The camera is resting');return
        if state=='ready':
            self.session['ready']=True
            if self.session['pending_text']:self._capture_frame()
            elif not self.session['muted']:self.resume_at=time.monotonic()+.3
        elif state=='frame':
            if event.get('frame_id')!=self.frame_id:
                self._remove_camera_file(event.get('path'));return
            if any(key not in event for key in ('captured_at','facing','path')):
                self._remove_camera_file(event.get('path'))
                self.close_session('The image was unavailable');return
            path=Path(event.get('path','')).resolve()
            if not path.is_relative_to(self.runtime.resolve()) or not path.is_file():
                self.close_session('The image was unavailable');return
            if self.last_visual:Path(self.last_visual['path']).unlink(missing_ok=True)
            self.frame=str(path);self.frame_deadline=0
            self.session_metrics['frames']+=1
            text=self.session['pending_text'];self.session['pending_text']=None
            visual={key:event[key] for key in ('session_id','camera_generation','frame_id','captured_at','facing','path')}
            visual['fresh']=True;self.last_visual=visual
            self._submit(text,visual)

    def _remove_camera_file(self,path):
        if isinstance(path,str):
            file=Path(path).resolve()
            if file.is_relative_to(self.runtime.resolve()) and file.name.startswith(('frame-','camera-raw-')):
                file.unlink(missing_ok=True)

    def _listen_session(self):
        if not self.session or not self.session['ready'] or self.session['muted']:return
        if self.future is not None:return
        if not self._stop_vocal('Camera listening') or not self._stop_passive():
            self.close_session('Microphone is resting');return
        self.resume_at=0;self.stream=self.recognizer.stream();self.stream_final=False
        self.pcm.clear()
        self.capture=subprocess.Popen(self.guarded(['parecord','--raw','--format=s16le','--rate=16000',
            '--channels=1','--device=source.primary_input']),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            env=dict(os.environ,XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}'))
        self._capture_vocal_settle()
        os.set_blocking(self.capture.stdout.fileno(),False)
        self.capture_started=time.monotonic();self.display('listening','Listening')

    def _stop_session_capture(self):
        if self.capture:
            terminate(self.capture);self.capture.stdout.close();self.capture=None
        self.pcm.clear();self.stream=None;self.stream_final=False

    def _speak(self,text):
        if not self._stop_vocal('Conversational speech'):
            self.display('error','Audio output is resting');self.notice_until=time.monotonic()+3;return
        self._stop_passive('Pip is speaking')
        self.present('update',answer=text if len(text)<=220 else text[:217]+'…')
        self._clear_frame()
        if self.future is not None:
            self.pending_speech=(self.generation,text)
            self.display('thinking','Finding my voice');return
        self.state['last_reply']=text
        output=self.runtime/('voice-'+uuid.uuid4().hex+'.wav')
        self.display('thinking','Finding my voice')
        self.future=self.pool.submit(self.synthesizer.synthesize,text,output)
        self.job=('synthesize',self.generation,output)

    def _jobs(self):
        if self.future is None or not self.future.done():return
        future,job=self.future,self.job;self.future=None;self.job=None
        try:
            if job[0]!='load' and job[1]!=self.generation:
                if job[0]=='synthesize':job[2].unlink(missing_ok=True)
                return
            result=future.result()
            if job[0]=='load':
                self.recognizer,self.synthesizer=result;self.state['recognizer_ready']=True
                self.state['voice_engine']='piper-amy-low' if self.synthesizer.primary else 'espeak-ng'
                self.state['voice_load_error']=self.synthesizer.load_error
                self.display('idle','Hold to talk')
            elif job[0]=='stream':
                if result['text']:
                    self._stop_session_capture()
                    self.session_metrics['utterances']+=1
                    self.converse(result['text'])
                elif result['final']:
                    self._stop_session_capture();self.session_metrics['empty_segments']+=1
                    self.resume_at=time.monotonic()+.05
            elif job[0]=='recognize':
                self.state['stt']=result
                if result['text']:self.converse(result['text'])
                else:self.display('idle',"I didn't catch that");self.notice_until=time.monotonic()+3
            elif job[0]=='synthesize':
                if self.ambient and time.time()>self.ambient['expires_at']:
                    job[2].unlink(missing_ok=True);self.ambient=None;self.display('idle','Hold to talk');return
                self.state['tts']=result;self.playback_file=job[2]
                environment=dict(os.environ,XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}')
                self.playback=subprocess.Popen(self.guarded(['paplay','--volume=49152',str(job[2])]),
                    env=environment,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                self.display('speaking','Speaking')
        except Exception as error:
            if job and job[0]=='synthesize':job[2].unlink(missing_ok=True)
            self.state['last_error']=str(error)[:256]
            if self.session:self.close_session('Speech is resting');return
            self.display('error','Speech is resting');self.notice_until=time.monotonic()+4

    def tick(self):
        self._jobs()
        now=time.monotonic()
        if self.future is None and self.pending_pcm:
            generation,pcm=self.pending_pcm;self.pending_pcm=None
            if generation==self.generation:
                self.future=self.pool.submit(self.recognizer.recognize,pcm);self.job=('recognize',generation)
        elif self.future is None and self.pending_speech:
            generation,text=self.pending_speech;self.pending_speech=None
            if generation==self.generation:self._speak(text)
        if now>=self.next_health:
            self.next_health=now+.2
            body=self.body.request('status')
            self.acoustic_body=body if body.get('ok') else None
            self.acoustic_body_at=now
            self.health_failures=0 if body.get('ok') else self.health_failures+1
            camera_busy=self.session and ((not self.session['ready'] and now<self.session['deadline']) or (self.frame_deadline and now<self.frame_deadline))
            if self.health_failures>=2 and not camera_busy:
                self.cancel();self.running=False;return
            if body.get('ok') and (body.get('visible') is False or body.get('active') is False):
                if self.session:self.close_session()
                elif self.capture or self.playback or self.turn:self.cancel();self.display('idle','Hold to talk')
        self._vocal_tick(now)
        if self.session:
            if not self.session['ready'] and now>=self.session['deadline']:
                self.close_session('The camera took too long');return
            if self.frame_deadline and now>=self.frame_deadline:
                self.close_session('I could not take a look');return
            if self.resume_at and now>=self.resume_at and self.capture is None:self._listen_session()
        if self.capture and self.stream:
            self._read_audio()
            final=now-self.capture_started>=12 or len(self.pcm)>=384000 or self.capture.poll() is not None
            if self.future is None and (len(self.pcm)>=4000 or final):
                pcm=bytes(self.pcm);self.pcm.clear()
                self.future=self.pool.submit(self.stream.feed,pcm,final)
                self.job=('stream',self.generation,self.stream)
        elif self.capture:
            self._read_audio()
            if now-self.capture_started>=12 or len(self.pcm)>=384000:self.release()
            elif self.capture.poll() is not None:
                self.release()
        self._web_tick(now)
        if self.state['state']=='thinking' and self.turn and self.future is None and now>=self.next_poll:
            self.next_poll=now+.25
            result=self.mind.request({'command':'conversation','turn_id':self.turn})
            if result.get('status')=='ready':
                self.set_sources(result.get('sources',[]));self._clear_frame();self._speak(result['text'])
            elif result.get('status')=='web_requested':self._start_web(result['web']['query'])
            elif result.get('status')=='camera_requested':
                text=self.state['last_transcript']
                if self.session:self._fresh_look(text)
                else:self.start_session(text)
            elif result.get('status')=='cancelled':self.turn=None;self.display('idle','Hold to talk')
            elif now-self.turn_started>45:
                self.mind.request({'command':'cancel_conversation','turn_id':self.turn})
                self._speak("My connection is taking a little nap. I'm still here.")
        if self.playback and self.playback.poll() is not None:
            if self.playback.returncode:self.state['last_error']='Audio playback failed'
            self.playback=None
            if self.playback_file:self.playback_file.unlink(missing_ok=True);self.playback_file=None
            self.present('complete',phase='Found it' if self.sources else 'Search complete')
            self.turn=None
            if self.ambient:
                self.ambient=None;self.state['ambient_completed']=self.state.get('ambient_completed',0)+1
                self.state.update(last_reply='',tts=None)
            else:self.state['turns_completed']+=1
            if self.session and not self.session['muted']:
                self.resume_at=now+.3;self.display('thinking','Ready in a moment')
            elif self.session:self.display('paused','Microphone paused')
            else:self.display('idle','Hold to talk')
        if self.notice_until and now>=self.notice_until and self.capture is None and self.future is None:
            self.notice_until=0;self.display('idle','Hold to talk')
        self._acoustic_tick(time.monotonic())

    def command(self,message):
        command=message.get('command')
        if command=='vocal':return self.vocal(message)
        if command=='vocal_cancel':return {'ok':self._stop_vocal('Cancelled')}
        if command=='vocal_quiet':
            now=time.monotonic();expires=message.get('expires_at');quiet=message.get('quiet')
            if (type(quiet) is not bool or type(expires) not in (int,float) or
                    not math.isfinite(expires) or not now<expires<=now+1.5):
                self.vocal_quiet=True;self.vocal_quiet_until=0;self._stop_vocal('Quiet policy unavailable')
                return {'ok':False,'error':'Invalid quiet lease'}
            self.vocal_quiet=quiet;self.vocal_quiet_until=expires
            if quiet:self._stop_vocal('Quiet')
            return {'ok':True}
        if command=='vocal_settings':
            enabled=message.get('enabled');volume=message.get('volume')
            if (type(enabled) is not bool or type(volume) not in (int,float) or
                    not math.isfinite(volume) or not 0<=volume<=VOCAL_MAX_VOLUME):
                return {'ok':False,'error':'Invalid vocal settings'}
            self.vocal_disabled=not enabled
            self._stop_vocal('Settings changed' if enabled else 'Experiment is off')
            return {'ok':True}
        if command=='acoustic_suppress':
            now=time.monotonic();until=message.get('until')
            if type(until) not in (int,float) or not now<=until<=now+2:
                return {'ok':False,'error':'Invalid acoustic suppression deadline'}
            self.acoustic_suppressed=max(self.acoustic_suppressed,until)
            self._stop_passive('Pausing for Pip\'s own sounds')
            self._acoustic_status(now)
            return {'ok':True}
        if message.get('event')=='camera':self.camera_event(message);return {'ok':True}
        if command=='ambient_cancel':
            self._stop_vocal('Quiet or ambient cancellation')
            if self.ambient:self.cancel();self.display('idle','Hold to talk')
            return {'ok':True}
        if command=='ambient':return self.ambient_reply(message)
        if command=='presentation_dismiss':
            if self.turn or self.playback or self.future:self.cancel();self.display('idle','Hold to talk')
            else:self.present('dismiss');self.presentation_turn=None;self.set_sources([])
            return {'ok':True}
        if command=='status':return dict(self.state,ok=True,capturing=self.capture is not None,session=self.session,session_metrics=self.session_metrics,sources=self.sources,web_running=self.web_process is not None,
            vocal=dict(self.vocal_state,quiet=self.vocal_quiet or time.monotonic()>=self.vocal_quiet_until,
                       quiet_lease_ms=round(max(0.,self.vocal_quiet_until-time.monotonic())*1000),
                       capture_discard_bytes=self.capture_discard_bytes),
            acoustic={'active':self.passive_capture is not None,'events':self.acoustic.events,'level':self.acoustic.level,'reason':self.acoustic_reason})
        if command=='session_start':return self.start_session(message.get('text'))
        if command in ('session_close','background'):return self.close_session() if self.session else self.command({'command':'cancel'})
        if command=='camera_switch':return self.switch_camera()
        if command=='microphone':return self.microphone()
        if command=='begin':return self.begin()
        if command=='end':return self.release()
        if command=='cancel':
            if self.session:return self.close_session()
            self.cancel();self.display('idle','Hold to talk');return {'ok':True}
        if command=='text':
            self.cancel();return self.converse(message.get('text'))
        if command=='fixture':
            # Explicit local test file; never a model-selected path or a production recording.
            path=Path(message.get('path','')).resolve()
            if not path.is_relative_to(self.runtime.resolve()) or not path.is_file():
                return {'ok':False,'error':'Fixture must be inside the isolated runtime directory'}
            self.cancel()
            with wave.open(str(path),'rb') as audio:
                if (audio.getframerate(),audio.getnchannels(),audio.getsampwidth())!=(16000,1,2):
                    raise ValueError('Expected 16 kHz mono fixture')
                pcm=audio.readframes(240000)
            if self.future is not None:return {'ok':False,'error':'Local speech worker busy'}
            self.display('transcribing','Finding the words')
            self.future=self.pool.submit(self.recognizer.recognize,pcm);self.job=('recognize',self.generation)
            return {'ok':True}
        if command=='stop':self._stop_vocal('Stopped');self.running=False;return {'ok':True}
        return {'ok':False,'error':'Unknown voice command'}

    def run(self):
        try:
            while self.running:
                readers=[self.server]
                if self.capture:readers.append(self.capture.stdout)
                if self.passive_capture:readers.append(self.passive_capture.stdout)
                readable,_,_=select.select(readers,[],[],.03)
                if self.server in readable:
                    for _ in range(16):
                        try:data,peer=self.server.recvfrom(8192)
                        except BlockingIOError:break
                        try:result=self.command(json.loads(data))
                        except Exception as error:result={'ok':False,'error':str(error)[:256]}
                        if peer:
                            try:self.server.sendto(json.dumps(result).encode(),peer)
                            except OSError:pass
                self.tick()
        finally:
            self._stop_passive('Stopped')
            if self.session:self.close_session()
            else:self.cancel()
            self.pool.shutdown(wait=True,cancel_futures=True)
            self.stream=None
            if self.recognizer:self.recognizer.close()
            self.body.close();self.mind.close();self.server.close();self.path.unlink(missing_ok=True)
            for pattern in ('voice-*.wav','frame-*.jpg','camera-raw-*.jpg'):
                for file in self.runtime.glob(pattern):file.unlink(missing_ok=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime',type=Path,required=True)
    parser.add_argument('--assets',type=Path,required=True)
    args=parser.parse_args();service=VoiceService(args.runtime,args.assets)
    signal.signal(signal.SIGTERM,lambda *_:setattr(service,'running',False))
    signal.signal(signal.SIGINT,lambda *_:setattr(service,'running',False))
    service.run()
