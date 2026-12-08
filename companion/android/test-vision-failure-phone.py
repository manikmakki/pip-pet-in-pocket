#!/usr/bin/env python3
"""Real passive detector failures are scoped to their original camera generation.

Uses real local frames/models, held at load/detect boundaries by a private debug
plan. Tests current-owner teardown and late failure after an explicit camera
handoff. Requires enabled awareness/calls, granted camera/microphone permissions
and model connection off. Changes no saved choices; physical media never leaves
the app. Relaunch restores healthy passive detection after each injected fault.
"""
import argparse,hashlib,json,re,shlex,subprocess,time
from pathlib import Path
import xml.etree.ElementTree as ET
PACKAGE='org.pipcompanion.android.test';COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--output',required=True,type=Path)
 p.add_argument('--case',choices=['all','current-load','current-detect','handoff-load','handoff-detect'],default='all');a=p.parse_args()
 checks=[];metrics={'cases':[]};original=None;permissions=None;identity=None;error=None
 def adb(*parts,data=None):
  r=subprocess.run(['adb','-s',a.serial,*parts],input=data,capture_output=True,timeout=35)
  if r.returncode:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
  return r.stdout
 def shell(*parts):return adb('shell',shlex.join(parts))
 def state():return json.loads(shell('run-as',PACKAGE,'cat','files/body-status.json'))
 def permission_lines():return [v.strip() for v in shell('dumpsys','package',PACKAGE).decode().splitlines() if any(k in v for k in ['android.permission.CAMERA: granted=','android.permission.RECORD_AUDIO: granted='])]
 def camera_running():return '(running)' in shell('cmd','appops','get',PACKAGE,'CAMERA').decode()
 def record(label):checks.append(label);print('PASS',label,flush=True)
 def wait(fn,label,seconds=30):
  end=time.monotonic()+seconds
  while time.monotonic()<end:
   try:
    v=fn()
    if v:record(label);return v
   except (KeyError,ValueError,RuntimeError):pass
   time.sleep(.1)
  raise AssertionError(label+': timed out')
 def click(text):
  shell('uiautomator','dump','/data/local/tmp/pip-vision-failure-ui.xml');root=ET.fromstring(shell('cat','/data/local/tmp/pip-vision-failure-ui.xml'))
  n=next((n for n in root.iter('node') if n.get('text','').casefold()==text.casefold()),None);assert n is not None,'Missing '+text
  x,y,x2,y2=map(int,re.findall(r'\d+',n.get('bounds')));shell('input','tap',str((x+x2)//2),str((y+y2)//2))
 def start(kind=None):
  old=state()['body_generation'];shell('am','force-stop',PACKAGE)
  shell('run-as',PACKAGE,'rm','-f','cache/vision-fault-plan.txt')
  if kind:
   adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > cache/vision-fault-plan.txt'),data=kind.encode())
   shell('run-as',PACKAGE,'chmod','600','cache/vision-fault-plan.txt')
  shell('am','start','-W','-n',COMPONENT)
  return wait(lambda:s if (s:=state())['body_generation']!=old and s['foreground'] and s['character']['preferences_ready'] and s['director']['ready'] else None,'fresh foreground vision-failure body')
 def healthy():
  s=state();v=s['vision']
  return s if not v['detector_failed'] and not v['explicit'] and v['camera_open'] and v['inference'].get('available') and v['body']['frames']>2 and s['audio']['acoustic'].get('active') else None
 def explicit():
  return wait(lambda:s if (s:=state())['camera_conversation']['active'] and s['camera_conversation']['ready'] and s['vision']['explicit'] and s['vision']['camera_open'] else None,'explicit preview remains independently ready',15)
 def pause():
  wait(lambda:state()['conversation']['state']=='listening' and state()['audio']['acoustic'].get('voice_active'),'explicit session obtains a real deliberate microphone',35)
  click('Pause microphone');wait(lambda:state()['conversation']['camera_muted'] and state()['conversation']['state']=='idle','explicit microphone paused for local photo proof')
 def photo():
  before=state();completed=before['conversation']['completed'];captures=before['camera_conversation']['captures'];drawn=before['camera_conversation']['presentation']['still_drawn']
  click('Look again')
  after=wait(lambda:s if (s:=state())['camera_conversation']['active'] and s['conversation']['completed']==completed+1 and s['conversation']['state']=='idle' else None,'detector failure still permits a real fresh photo and local spoken reply',65)
  assert after['camera_conversation']['captures']==captures+1 and after['camera_conversation']['presentation']['still_drawn']==drawn+1
  assert after['director']['transport']['image_requests']==0 and not after['director']['configured'];record('explicit JPEG encoding and drawn acknowledgement do not require the passive detector')
 try:
  apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk';metrics['apk_sha256']=hashlib.sha256(apk.read_bytes()).hexdigest()
  path=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:');assert shell('sha256sum',path).decode().split()[0]==metrics['apk_sha256'];record('installed build fingerprint verified')
  original=shell('run-as',PACKAGE,'cat','files/preferences.json');prefs=json.loads(original);permissions=permission_lines();identity=state()['character']['context']['identity']
  assert all(prefs.get(k,False) for k in ['passive_vision','passive_acoustic','vocal_enabled']) and len(permissions)==2 and all('granted=true' in v for v in permissions)
  assert not state()['director']['configured'];shell('input','keyevent','224');shell('wm','dismiss-keyguard')
  cases=['current-load','current-detect','handoff-load','handoff-detect'] if a.case=='all' else [a.case]
  for case in cases:
   mode,kind=case.split('-');s=start(kind);pid=s['speech']['main_pid'];frames=s['frames']
   held=wait(lambda:s if (s:=state())['vision']['test_detector_fault'].get('stage')=='held' else None,'real '+kind+' job held on its original passive frame',12)
   probe=held['vision']['test_detector_fault'];source=probe['generation'];body_frames=held['vision']['body']['frames']
   assert probe['kind']==kind and probe['production_frame'] and probe['native_ready'] and probe['injected'] and source==held['vision']['generation'] and camera_running()
   record('fault boundary follows actual camera delivery and packaged native model loading')
   target=source
   if mode=='handoff':
    click('Camera');opened=explicit();target=opened['vision']['generation'];assert target>source
    record('new explicit owner is established before the old passive job fails')
   shell('am','broadcast','-a',PACKAGE+'.RELEASE_PASSIVE_VISION_FAILURE','-p',PACKAGE)
   failed=wait(lambda:s if (s:=state())['vision']['detector_failed'] and s['vision']['test_detector_fault'].get('stage')=='failed' else None,'injected '+kind+' failure reaches production cleanup')
   v=failed['vision'];assert v['test_detector_fault']['released_by_test'] and v['last_detector_failure']['generation']==source and v['unavailable_generation']==source
   assert not v['inference'].get('available') and v['body']['frames']==body_frames and v['detector_failures']==1
   record('failure attribution and unavailable marker retain the source generation without publishing a late observation')
   if mode=='handoff':
    assert failed['camera_conversation']['active'] and failed['camera_conversation']['ready'] and v['explicit'] and v['generation']==target and camera_running()
    before=failed['camera_conversation']['presentation']['preview_frames']
    wait(lambda:state()['camera_conversation']['active'] and state()['camera_conversation']['presentation']['preview_frames']>before+3,'new explicit preview keeps receiving physical frames after old failure')
   else:
    wait(lambda:not state()['vision']['requested'] and not state()['vision']['camera_open'] and not camera_running(),'current passive failure releases actual camera ownership')
    assert state()['character']['passive_vision'] and state()['vision']['permission'];record('failed sensing stays enabled and permitted but unavailable')
    click('Camera');target=explicit()['vision']['generation'];assert target>source
   pause();photo();click('Close camera')
   wait(lambda:not state()['camera_conversation']['active'] and not state()['vision']['requested'] and not camera_running(),'closing explicit camera does not reopen the failed passive detector')
   wait(lambda:state()['audio']['acoustic'].get('active'),'independent opted-in sound awareness resumes')
   assert state()['speech']['main_pid']==pid and state()['frames']>frames+100 and state()['character']['context']['identity']==identity
   assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and permission_lines()==permissions
   record('native face identity exact choices and ordinary permissions survive the detector fault')
   metrics['cases'].append(dict(case=case,source_generation=source,explicit_generation=target,physical_photos=1,images_sent=0))
   start();wait(healthy,'ordinary app relaunch reloads native perception and restores normal awareness')
  record('all selected detector-failure cases preserve explicit camera independence')
 except Exception as e:
  error=type(e).__name__+': '+str(e)
  try:
   s=state();metrics['failure']={k:s[k] for k in ['conversation','camera_conversation','speech']};metrics['failure']['vision']=s['vision']
  except Exception:pass
 finally:
  try:
   start();shell('rm','-f','/data/local/tmp/pip-vision-failure-ui.xml')
   if original is not None:assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and permission_lines()==permissions and state()['character']['context']['identity']==identity
   assert not state()['camera_conversation']['active'];record('cleanup removes fault plan and retains original settings with explicit session closed')
  except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(dict(passed=error is None,error=error,checks=checks,metrics=metrics),indent=2)+'\n')
 if error:raise SystemExit(error)
if __name__=='__main__':main()
