#!/usr/bin/env python3
"""Foreground speech and camera sessions. Audio and visual context are ephemeral."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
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


class Peer:
    def __init__(self,path,directory):
        self.path=str(path);self.local=Path(directory)/('voice-peer-'+uuid.uuid4().hex[:8]+'.sock')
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
            self.socket=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
            self.socket.bind(str(self.local));self.socket.settimeout(.25)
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
        busy=(self.capture or self.session or self.playback or self.turn or self.future or self.pending_pcm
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
        os.set_blocking(self.capture.stdout.fileno(),False)
        self.capture_started=time.monotonic();self.display('listening','Listening')
        return {'ok':True}

    def _read_audio(self):
        if self.capture is None:return
        while len(self.pcm)<480000:
            try:block=os.read(self.capture.stdout.fileno(),min(16384,480000-len(self.pcm)))
            except BlockingIOError:break
            if not block:break
            self.pcm.extend(block)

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
        self._stop_passive()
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
        episode=message.get('episode_id');expires=message.get('expires_at');text=message.get('text')
        if not isinstance(episode,str) or not 0<len(episode)<=64 or not isinstance(text,str) or not 0<len(text)<=180:
            return {'ok':False,'error':'Invalid ambient reply'}
        if type(expires) not in (int,float) or not time.time()<=expires<=time.time()+8.5:
            return {'ok':True,'accepted':False,'reason':'expired'}
        if episode in self.ambient_ids:return {'ok':True,'accepted':False,'reason':'already acknowledged'}
        self.ambient_ids.append(episode);self.ambient_ids=self.ambient_ids[-32:]
        body=self.body.request('status')
        if (self.session or self.turn or self.capture or self.playback or self.future or self.state['state']!='idle'
                or body.get('following_hand') or not body.get('active') or not body.get('visible')):
            return {'ok':True,'accepted':False,'reason':'explicit interaction or unavailable body'}
        self.ambient={'id':episode,'expires_at':expires}
        self._speak(text)
        return {'ok':True,'accepted':True}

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
        if not self._stop_passive():
            self.close_session('Microphone is resting');return
        self.resume_at=0;self.stream=self.recognizer.stream();self.stream_final=False
        self.pcm.clear()
        self.capture=subprocess.Popen(self.guarded(['parecord','--raw','--format=s16le','--rate=16000',
            '--channels=1','--device=source.primary_input']),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            env=dict(os.environ,XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}'))
        os.set_blocking(self.capture.stdout.fileno(),False)
        self.capture_started=time.monotonic();self.display('listening','Listening')

    def _stop_session_capture(self):
        if self.capture:
            terminate(self.capture);self.capture.stdout.close();self.capture=None
        self.pcm.clear();self.stream=None;self.stream_final=False

    def _speak(self,text):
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
            if self.ambient:self.cancel();self.display('idle','Hold to talk')
            return {'ok':True}
        if command=='ambient':return self.ambient_reply(message)
        if command=='presentation_dismiss':
            if self.turn or self.playback or self.future:self.cancel();self.display('idle','Hold to talk')
            else:self.present('dismiss');self.presentation_turn=None;self.set_sources([])
            return {'ok':True}
        if command=='status':return dict(self.state,ok=True,capturing=self.capture is not None,session=self.session,session_metrics=self.session_metrics,sources=self.sources,web_running=self.web_process is not None,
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
        if command=='stop':self.running=False;return {'ok':True}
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
