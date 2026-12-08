#!/usr/bin/env python3
"""Native automatic camera listening, fixed public streaming ASR and half duplex.

Requires granted camera/microphone permissions and isolated sensing/calls; run
phone-test-scope.py around this runner to preserve the owner's exact preferences.
The external model stays off. Physical media is neither saved nor transferred.
Public test.wav is hash-pinned inside the app; generated silence tests empty
segments. Real microphone ownership is checked separately through Android appops.
"""
import argparse,hashlib,json,re,shlex,subprocess,time
from pathlib import Path
import xml.etree.ElementTree as ET
PACKAGE='org.pipcompanion.android.test';COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--output',required=True,type=Path);p.add_argument('--fixtures',required=True,type=Path);a=p.parse_args()
 checks=[];metrics={};error=None;original=None;permissions=None;identity=None;positions={}
 def adb(*parts,data=None):
  r=subprocess.run(['adb','-s',a.serial,*parts],input=data,capture_output=True,timeout=35)
  if r.returncode:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
  return r.stdout
 def shell(*parts):return adb('shell',shlex.join(parts))
 def read(path):return json.loads(shell('run-as',PACKAGE,'cat',path))
 def state():return read('files/body-status.json')
 def c():return state()['conversation']
 def permission_lines():return [v.strip() for v in shell('dumpsys','package',PACKAGE).decode().splitlines() if any(k in v for k in ['android.permission.CAMERA: granted=','android.permission.RECORD_AUDIO: granted='])]
 def recording():return '(running)' in shell('cmd','appops','get',PACKAGE,'RECORD_AUDIO').decode()
 def record(label):checks.append(label);print('PASS',label,flush=True)
 def wait(fn,label,seconds=25):
  end=time.monotonic()+seconds
  while time.monotonic()<end:
   try:
    v=fn()
    if v:record(label);return v
   except (RuntimeError,KeyError,ValueError):pass
   time.sleep(.08)
  raise AssertionError(label+': timed out')
 def click(text):
  shell('uiautomator','dump','/data/local/tmp/pip-camera-listening-ui.xml');root=ET.fromstring(shell('cat','/data/local/tmp/pip-camera-listening-ui.xml'))
  for node in root.iter('node'):
   if node.get('text') and node.get('bounds'):
    x,y,x2,y2=map(int,re.findall(r'\d+',node.get('bounds')))
    if x<x2 and y<y2:positions[node.get('text').casefold()]=(str((x+x2)//2),str((y+y2)//2))
  n=next((n for n in root.iter('node') if n.get('text','').casefold()==text.casefold()),None)
  assert n is not None,'Missing '+text
  x,y,x2,y2=map(int,re.findall(r'\d+',n.get('bounds')));shell('input','tap',str((x+x2)//2),str((y+y2)//2))
 def start():
  old=state()['body_generation'];shell('am','force-stop',PACKAGE);shell('am','start','-W','-n',COMPONENT)
  return wait(lambda:s if (s:=state())['body_generation']!=old and s['foreground'] and s['character']['preferences_ready'] and s['director']['ready'] else None,'fresh foreground listening body')
 def listening():
  s=state();return s if s['camera_conversation']['ready'] and s['conversation']['streaming'] and s['conversation']['state']=='listening' and s['audio']['acoustic'].get('voice_active') and s['speech']['stream_open'] else None
 def pause():
  click('Pause microphone')
  return wait(lambda:s if (s:=state())['conversation']['camera_muted'] and s['conversation']['state']=='idle' and not s['conversation']['streaming'] and not recording() else None,'microphone pause revokes stream and OS recording while preview remains')
 def public(suffix):shell('am','broadcast','-a',PACKAGE+'.CAMERA_PUBLIC_'+suffix,'-p',PACKAGE)
 try:
  apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk';metrics['apk_sha256']=hashlib.sha256(apk.read_bytes()).hexdigest()
  path=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:');assert shell('sha256sum',path).decode().split()[0]==metrics['apk_sha256'];record('installed build fingerprint verified')
  original=shell('run-as',PACKAGE,'cat','files/preferences.json');prefs=json.loads(original);permissions=permission_lines()
  assert all('granted=true' in v for v in permissions) and len(permissions)==2,'Grant camera/microphone through ordinary Settings before this stage'
  assert not any(prefs.get(k,False) for k in ['passive_vision','passive_acoustic','vocal_enabled'])
  assert not state()['director']['configured']
  data=(a.fixtures/'test.wav').read_bytes();assert hashlib.sha256(data).hexdigest()=='dcfea5712c43a43ba7ae8083afb39d36993e5a69c46e88b68aaa72b65cb615bb'
  shell('run-as',PACKAGE,'mkdir','-p','cache/speech-fixtures')
  adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > cache/speech-fixtures/test.wav'),data=data)
  shell('input','keyevent','224');shell('wm','dismiss-keyguard');s=start();identity=s['character']['context']['identity'];pid=s['speech']['main_pid'];frames=s['frames']
  click('Camera');wait(listening,'ready camera automatically starts real microphone and local streaming decoder',35)
  assert recording();record('Android attributes the deliberate microphone to Pip independently of passive opt-in')
  feeds=c()['stream_feeds'];wait(lambda:c()['stream_feeds']>=feeds+4 and recording(),'actual microphone PCM is decoded incrementally while the preview stays live')
  s=pause();assert s['camera_conversation']['active'] and s['camera_conversation']['presentation']['surface'];before=s['conversation']['turns'];segments=s['conversation']['stream_segments']
  time.sleep(1);s=state();assert s['conversation']['turns']==before and s['conversation']['stream_segments']==segments and not recording();record('paused microphone stays paused without generating a new turn')
  click('Resume microphone');wait(listening,'fresh microphone gesture opens another bounded stream')
  pause();before=c();started=time.monotonic();public('SILENCE')
  wait(lambda:c()['stream_segments']>before['stream_segments'] and c()['streaming'] and not recording(),'generated silence enters the real streaming recognizer without physical capture')
  after=wait(lambda:s if (s:=listening()) and s['conversation']['empty_segments']==before['empty_segments']+1 and s['conversation']['stream_segments']>=before['stream_segments']+2 else None,'empty twelve-second segment automatically resumes fresh microphone listening',22)
  metrics['silent_segment_seconds']=round(time.monotonic()-started,3)
  assert 11<=metrics['silent_segment_seconds']<=17 and after['conversation']['turns']==before['turns'];record('empty segment neither reaches the model nor becomes a spoken fallback')
  pause();before=c();public('STREAM')
  wait(lambda:c()['stream_segments']>before['stream_segments'] and c()['streaming'] and not recording(),'pinned public recording enters the production stream and bounded PCM ring')
  speaking=wait(lambda:s if (s:=state())['conversation']['state']=='speaking' and s['audio']['speech_playing'] else None,'segmented Vosk text reaches actual local reply playback',60)
  assert speaking['conversation']['stream_utterances']==before['stream_utterances']+1 and speaking['conversation']['stream_feeds']>before['stream_feeds']+5
  metrics['public_stream_peak_bytes']=speaking['conversation']['stream_peak_bytes']
  assert not recording() and not speaking['conversation']['streaming'] and not speaking['speech']['stream_open'];record('recognizer and microphone close before reasoning and owned speech output')
  wait(lambda:s if (s:=listening()) and s['conversation']['completed']==before['completed']+1 else None,'completed playback automatically resumes a fresh real microphone segment',25)
  pause();before=c();photos=state()['camera_conversation']['captures'];public('FOLLOWUP')
  wait(lambda:s if (s:=state())['conversation']['state']=='thinking' and s['speech']['active'] and s['speech']['op']=='synthesize' and s['camera_conversation']['presentation']['microphone_action']=='Interrupt' else None,'native Interrupt control is available during reply preparation',35)
  shell('input','tap',*positions['resume microphone'])
  after=wait(listening,'Interrupt during preparation cancels the reply and starts fresh listening',35)
  assert after['conversation']['completed']==before['completed'] and after['conversation']['cancelled']>before['cancelled'] and after['camera_conversation']['captures']==photos
  record('preparation interruption retains the cached photo and cannot complete old speech')
  pause();before=c();public('FOLLOWUP')
  wait(lambda:s if (s:=state())['conversation']['state']=='speaking' and s['audio']['speech_playing'] and s['camera_conversation']['presentation']['microphone_action']=='Interrupt' else None,'native Interrupt control replaces Pause during actual playback',60)
  shell('input','tap',*positions['resume microphone'])
  after=wait(listening,'Interrupt stops owned playback and reopens the real microphone',35)
  assert after['conversation']['completed']==before['completed'] and not after['audio']['speech_playing'] and after['camera_conversation']['captures']==photos
  record('interrupted playback is not reported complete or replayed on microphone resume')
  pause();before=c();s=state();photos=s['camera_conversation']['captures'];stale=s['camera_conversation']['stale_events'];failed=s['vision']['test_encode_failures']
  shell('am','broadcast','-a',PACKAGE+'.CAMERA_FAIL_CAPTURE','-p',PACKAGE);shell('input','tap',*positions['look again'])
  wait(lambda:s if (s:=state())['vision']['encoding'] and s['vision']['test_encode_until_ms']>s['diagnostic_at_ms']+300 else None,'actual capture encoding is held before its injected failure',8)
  shell('input','tap',*positions['resume microphone'])
  after=wait(lambda:s if (s:=listening()) and s['vision']['test_encode_failures']==failed+1 and s['camera_conversation']['stale_events']>stale else None,'late cancelled capture failure cannot close the new listening pipeline',35)
  assert after['camera_conversation']['captures']==photos and after['conversation']['completed']==before['completed'] and after['conversation']['failures']==before['failures']
  record('cancelled capture error is bound to its own frame request')
  pause();before=c();photos=state()['camera_conversation']['captures'];generation=state()['camera_conversation']['generation']
  shell('input','tap',*positions['Resume microphone'.casefold()])
  wait(lambda:c()['state']=='transcribing' and state()['speech']['op']=='stream_begin','stream preparation is in flight before switching the camera')
  shell('input','tap',*positions['Switch camera'.casefold()])
  wait(lambda:s if (s:=listening()) and s['camera_conversation']['generation']==generation+1 else None,'switch during stream preparation starts fresh listening on the other camera',35)
  assert c()['turns']==before['turns'] and state()['camera_conversation']['captures']==photos
  record('preparing a new listen cannot replay the previous completed utterance')
  pause();click('Resume microphone');wait(listening,'fresh capture begins for worker stall proof');before=c();guards=state()['audio']['acoustic']['guard_stops']
  shell('am','broadcast','-a',PACKAGE+'.STALL_AUDIO','-p',PACKAGE,'--ei','milliseconds','2000')
  stalled=wait(lambda:s if (s:=state())['audio']['test_stall_until']>s['diagnostic_at_ms']+100 and s['audio']['acoustic']['guard_stops']>guards and not recording() else None,'OS microphone stops before stalled audio owner can resume',8)
  metrics['stalled_microphone_guard_stops']=stalled['audio']['acoustic']['guard_stops']-guards
  wait(lambda:c()['camera_muted'] and c()['state']=='idle' and c()['failures']>before['failures'],'stalled streaming audio is discarded and requires a new microphone gesture',8)
  assert c()['turns']==before['turns'];record('capture failure cannot submit a delayed transcript')
  click('Resume microphone');wait(listening,'ordinary microphone gesture recovers after a capture failure')
  shell('input','keyevent','3');wait(lambda:not state()['foreground'] and not recording() and not state()['camera_conversation']['active'],'Home cancels stream microphone and camera session')
  shell('am','start','-W','-n',COMPONENT);wait(lambda:state()['foreground'] and c()['state']=='idle' and not c()['streaming'] and not recording(),'foreground return does not restart cancelled listening')
  click('Camera');wait(listening,'new explicit camera session can start after Home')
  click('Close camera');wait(lambda:not state()['camera_conversation']['active'] and not recording() and c()['state']=='idle','Close camera cancels automatic microphone ownership')
  s=state();assert s['speech']['main_pid']==pid and s['frames']>frames+200 and not s['director']['configured'];record('same native face remains active through stream recognition reply and recovery')
  assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and permission_lines()==permissions and s['character']['context']['identity']==identity;record('identity exact preferences and original permissions preserved')
 except Exception as e:
  error=type(e).__name__+': '+str(e)
  try:
   s=state();metrics['failure']={k:s[k] for k in ['conversation','camera_conversation','speech']};metrics['failure']['audio']=s['audio']['acoustic']
  except Exception:pass
 finally:
  try:
   shell('am','force-stop',PACKAGE);start();shell('rm','-f','/data/local/tmp/pip-camera-listening-ui.xml')
   assert not recording() and not state()['camera_conversation']['active']
   if original is not None:assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and permission_lines()==permissions
   record('cleanup leaves Pip foreground idle with original choices')
  except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(dict(passed=error is None,error=error,checks=checks,metrics=metrics),indent=2)+'\n')
 if error:raise SystemExit(error)
if __name__=='__main__':main()
