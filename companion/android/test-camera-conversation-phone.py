#!/usr/bin/env python3
"""Native camera UI, real RAM photos and local offline spoken turns.

The external model connection must be off: physical images never leave the app.
The separate public-image transport proof verifies actual HTTP image delivery.
Automatic listening is explicitly paused before the manual photo cases. Original
preferences and camera permission are restored.
"""
import argparse,hashlib,json,re,shlex,subprocess,time
from pathlib import Path
import xml.etree.ElementTree as ET
PACKAGE='org.pipcompanion.android.test';COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 checks=[];metrics={};error=None;original=None;initial=None;perms=None;identity=None
 def adb(*parts,allow_failure=False):
  r=subprocess.run(['adb','-s',a.serial,*parts],capture_output=True,timeout=35)
  if r.returncode and not allow_failure:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
  return r.stdout
 def shell(*parts,**kwargs):return adb('shell',shlex.join(parts),**kwargs)
 def read(path):return json.loads(shell('run-as',PACKAGE,'cat',path))
 def state():return read('files/body-status.json')
 def camera():return state()['camera_conversation']
 def permission():return 'android.permission.CAMERA: granted=true' in shell('dumpsys','package',PACKAGE).decode()
 def microphone_permission():return 'android.permission.RECORD_AUDIO: granted=true' in shell('dumpsys','package',PACKAGE).decode()
 def camera_running():return '(running)' in shell('cmd','appops','get',PACKAGE,'CAMERA').decode()
 def record(label):checks.append(label);print('PASS',label,flush=True)
 def wait(fn,label,seconds=30):
  end=time.monotonic()+seconds
  while time.monotonic()<end:
   try:
    v=fn()
    if v:record(label);return v
   except (RuntimeError,KeyError,ValueError):pass
   time.sleep(.12)
  raise AssertionError(label+': timed out')
 def point(text,optional=False):
  shell('uiautomator','dump','/data/local/tmp/pip-camera-conversation-ui.xml')
  root=ET.fromstring(shell('cat','/data/local/tmp/pip-camera-conversation-ui.xml'))
  n=next((n for n in root.iter('node') if n.get('text','').replace('\u2019',"'").casefold()==text.casefold()),None)
  if n is None:
   if optional:return None
   raise AssertionError('Missing control '+text)
  x,y,x2,y2=map(int,re.findall(r'\d+',n.get('bounds')));assert 0<=x<x2<=1080 and y>=0 and y2<=2400
  return str((x+x2)//2),str((y+y2)//2)
 def click(text,optional=False):
  xy=point(text,optional)
  if xy:shell('input','tap',*xy);return True
  return False
 def start():
  old=state()['body_generation'];shell('am','force-stop',PACKAGE);shell('am','start','-W','-n',COMPONENT)
  return wait(lambda:s if (s:=state())['body_generation']!=old and s['foreground'] and s['director']['ready'] and s['character']['preferences_ready'] else None,'fresh foreground camera-conversation body')
 def ready(facing):
  return wait(lambda:c if (c:=camera())['active'] and c['ready'] and c['facing']==facing and c['presentation']['surface'] and c['presentation']['preview_frames']>3 else None,'native '+facing+' camera preview ready',15)
 def pause_microphone():
  if state()['conversation']['camera_muted']:return
  wait(lambda:state()['conversation']['state']=='listening' and camera()['presentation']['microphone_action']=='Pause microphone','automatic listen is ready to pause for manual photo cases',35)
  click('Pause microphone')
  wait(lambda:state()['conversation']['camera_muted'] and state()['conversation']['state']=='idle' and not state()['audio']['acoustic'].get('voice_active'),'explicit microphone pause leaves camera preview active')
 def completed(count):
  def done():
   s=state();assert s['conversation']['failures']==0,'Photo turn failed during '+s['conversation'].get('last_failure_stage','unknown stage')
   sample=dict(at_ms=s['diagnostic_at_ms'],conversation=s['conversation'],camera=s['camera_conversation'],
       vision={k:s['vision'].get(k) for k in ['camera_open','requested','explicit','generation','reason','last_lease_revocation']},
       speech={k:s['speech'].get(k) for k in ['active','op','stage','pipe_bytes']},
       audio={k:s['audio'].get(k) for k in ['speech_playing','backend_error','reason','voice_token','speech_track']})
   timeline=metrics.setdefault('timeline',[])
   if not timeline or timeline[-1]['at_ms']!=sample['at_ms']:
    timeline.append(sample)
    if len(timeline)>512:del timeline[0]
   assert s['camera_conversation']['active'],'Camera session closed before reply: '+s['camera_conversation'].get('notice','')+'; '+str(sample['vision'])
   return s if s['conversation']['completed']>=count and s['conversation']['state']=='idle' else None
  return wait(done,'local photo reply finishes owned speech',65)
 def restore_permission():
  if initial is not False or not permission():return
  shell('am','start','-W','-a','android.settings.APPLICATION_DETAILS_SETTINGS','-d','package:'+PACKAGE)
  for _ in range(6):
   if not permission():break
   if click("Don't allow",True):continue
   if click("Don't allow anyway",True):continue
   if click('Permissions',True):continue
   if click('Camera',True):continue
   shell('input','keyevent','4')
  wait(lambda:not permission(),'original camera permission restored in Android Settings')
 try:
  apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk';metrics['apk_sha256']=hashlib.sha256(apk.read_bytes()).hexdigest()
  installed=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:');assert shell('sha256sum',installed).decode().split()[0]==metrics['apk_sha256'];record('installed build fingerprint verified')
  original=shell('run-as',PACKAGE,'cat','files/preferences.json');initial=permission();perms=microphone_permission();metrics['initial_camera_permission']=initial
  assert not json.loads(original).get('passive_vision',False) and not json.loads(original).get('passive_acoustic',False)
  shell('input','keyevent','224');shell('wm','dismiss-keyguard');s=start();identity=s['character']['context']['identity']
  assert not s['director']['configured'];assert not camera_running() and not camera()['active'];record('idle does not acquire a camera or restore a session')
  click('Camera')
  if not initial:
   click('While using the app');wait(permission,'ordinary explicit-camera permission granted')
   wait(lambda:state()['foreground'],'permission dialog returns to Pip')
   assert not camera()['active'] and not camera_running();record('camera grant requires a fresh explicit gesture and does not opt in passive vision')
   click('Camera')
  ready('rear')
  pause_microphone()
  s=state();pid=s['speech']['main_pid'];assert s['voice_state']=='camera' and not s['object_layer']['visible']
  assert not s['director']['actor']['session'] is None and not s['character']['passive_vision'];record('camera owns presentation while prior attention and passive preference remain separate')
  assert camera_running();record('Android attributes the active preview to Pip')
  click('Look again');completed(1);assert camera()['captures']==1 and camera()['photo_cached'];record('fresh rear photo reaches shared director offline fallback and real local speech')
  p=camera()['presentation'];assert p['still_shown']==1 and p['still_drawn']==1 and p['still_fade_ms']==200 and not p['still_retained'] and not p['still_pending']
  record('selected RAM photo is actually drawn and released after the reference 200ms fade')
  assert not state()['audio']['acoustic'].get('voice_active') and not state()['audio']['acoustic'].get('active')
  record('camera photo conversation requires no microphone capture')
  shell('am','broadcast','-a',PACKAGE+'.CAMERA_PUBLIC_FOLLOWUP','-p',PACKAGE)
  completed(2);assert camera()['captures']==1;record('ordinary fixed follow-up reuses the previous photo without another capture')
  assert camera()['presentation']['still_drawn']==1;record('cached follow-up does not flash the old photo again')
  click('Look again');completed(3);assert camera()['captures']==2;record('fresh-look gesture obtains a new frame')
  click('Switch camera');ready('front');assert camera()['generation']==2 and not camera()['photo_cached'] and camera()['captures']==2
  record('idle camera switch clears prior photo and waits for a new request')
  switch=point('Switch camera');look=point('Look again');shell('input','tap',*look)
  wait(lambda:state()['conversation']['state']=='speaking','front-camera reply reaches owned playback',60)
  shell('input','tap',*switch);ready('rear')
  wait(lambda:state()['conversation']['state']=='speaking' and camera()['captures']==4,'busy switch retries the current utterance once on a fresh rear photo',60)
  shell('input','tap',*switch);ready('front')
  wait(lambda:state()['conversation']['state']=='idle' and not state()['audio']['speech_playing'],'second switch cancels the replay')
  assert camera()['generation']==4 and camera()['captures']==4 and not camera()['photo_cached'];record('a second busy switch does not replay the same utterance again')
  click('Look again');completed(4);assert camera()['captures']==5;record('a new deliberate request works after bounded switch cancellation')
  p=camera()['presentation'];assert p['still_shown']==5 and p['still_drawn']==5 and p['still_dropped']==0 and not p['still_retained'];record('each newly selected rear and front photo receives one drawn acknowledgement')
  s=state();assert s['speech']['main_pid']==pid and s['conversation']['failures']==0
  assert s['director']['transport']['image_requests']==0 and s['director']['transport']['requests']==0;record('all physical photos remain local with the model connection off')
  assert b'data:image' not in shell('run-as',PACKAGE,'cat','files/character/state.json')
  shell('input','keyevent','4');wait(lambda:not camera()['active'] and not camera_running(),'Back closes camera and its actual OS client')
  assert not camera()['photo_cached'] and state()['director']['actor']['session'] is None;record('closing clears temporary photo and director session context')
  click('Camera');ready('rear');pause_microphone()
  close=point('Close camera');look=point('Look again');s=state();decoded=s['vision']['preview_decoded'];discarded=s['vision']['preview_discarded'];drawn=camera()['presentation']['still_drawn']
  shell('am','broadcast','-a',PACKAGE+'.CAMERA_DEFER_STILL','-p',PACKAGE);shell('input','tap',*look)
  wait(lambda:s if (s:=state())['camera_conversation']['presentation']['still_pending'] and s['vision']['preview_decoded']==decoded+1 else None,'actual decoded photo awaits its deferred UI publication',8)
  shell('input','tap',*close)
  after=wait(lambda:s if not (s:=state())['camera_conversation']['active'] and not s['vision']['preview_busy'] and s['vision']['preview_discarded']==discarded+1 else None,'session close discards the actual late decoded photo',8)
  assert after['vision']['last_preview_discard']=='generation' and after['vision']['last_preview_elapsed_ms']<1000
  assert after['camera_conversation']['presentation']['still_drawn']==drawn and not after['camera_conversation']['presentation']['still_retained'] and not after['camera_conversation']['presentation']['still_pending']
  record('closed-session bitmap cannot reattach before its decode deadline')
  click('Camera');ready('rear');start();assert not camera()['active'] and not camera_running();record('process restart does not restore preview photo or microphone work')
  assert state()['character']['context']['identity']==identity and shell('run-as',PACKAGE,'cat','files/preferences.json')==original and microphone_permission()==perms
  record('identity body preferences and microphone permission unchanged')
  metrics['physical_photos']=6;metrics['images_sent']=0
 except Exception as e:
  error=type(e).__name__+': '+str(e)
  try:
   s=state();metrics['failure_camera']=s['camera_conversation'];metrics['failure_conversation']=s['conversation'];metrics['failure_transport']=s['director']['transport']
   metrics['failure_speech']=s['speech']
   metrics['failure_audio']={k:s['audio'][k] for k in ['speech_playing','backend_error','reason','focus_change','submitted_frames','played_frames','voice_token','speech_track'] if k in s['audio']}
  except Exception:pass
 finally:
  try:
   shell('am','force-stop',PACKAGE);restore_permission();start()
   assert not camera()['active'] and not camera_running()
   if original is not None:assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and microphone_permission()==perms
   record('cleanup leaves foreground idle Pip with original permissions and no camera')
  except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(dict(passed=error is None,error=error,checks=checks,metrics=metrics),indent=2)+'\n')
 if error:raise SystemExit(error)
if __name__=='__main__':main()
