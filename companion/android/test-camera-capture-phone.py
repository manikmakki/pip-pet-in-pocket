#!/usr/bin/env python3
"""Real rear/front RAM image capture through Pip's sole camera owner.

No physical image is saved, pulled or sent to a model. Permission changes use
ordinary Android Settings, remain separate from passive opt-in, and are restored.
"""
import argparse,hashlib,json,re,shlex,subprocess,time
from pathlib import Path
import xml.etree.ElementTree as ET
PACKAGE='org.pipcompanion.android.test';COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 checks=[];error=None;proof=None;original=None;initial=None;identity=None;metrics={}
 def adb(*parts,allow_failure=False):
  r=subprocess.run(['adb','-s',a.serial,*parts],capture_output=True,timeout=35)
  if r.returncode and not allow_failure:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
  return r.stdout
 def shell(*parts,**kwargs):return adb('shell',shlex.join(parts),**kwargs)
 def read(path):return json.loads(shell('run-as',PACKAGE,'cat',path))
 def state():return read('files/body-status.json')
 def permission():return 'android.permission.CAMERA: granted=true' in shell('dumpsys','package',PACKAGE).decode()
 def running():return '(running)' in shell('cmd','appops','get',PACKAGE,'CAMERA').decode()
 def record(label):checks.append(label);print('PASS',label,flush=True)
 def wait(fn,label,seconds=25):
  end=time.monotonic()+seconds
  while time.monotonic()<end:
   try:
    v=fn()
    if v:record(label);return v
   except (ValueError,KeyError,RuntimeError):pass
   time.sleep(.1)
  raise AssertionError(label+': timed out')
 def click(text):
  shell('uiautomator','dump','/data/local/tmp/pip-camera-ui.xml');root=ET.fromstring(shell('cat','/data/local/tmp/pip-camera-ui.xml'))
  n=next((n for n in root.iter('node') if n.get('text','').replace('\u2019',"'").casefold()==text.casefold()),None)
  if n is None:return False
  x,y,x2,y2=map(int,re.findall(r'\d+',n.get('bounds')));shell('input','tap',str((x+x2)//2),str((y+y2)//2));return True
 def set_permission(enabled):
  if permission()==enabled:return
  shell('am','start','-W','-a','android.settings.APPLICATION_DETAILS_SETTINGS','-d','package:'+PACKAGE)
  for _ in range(6):
   if permission()==enabled:break
   if click('Allow only while using the app' if enabled else "Don't allow"):continue
   if not enabled and click("Don't allow anyway"):continue
   if click('Permissions'):continue
   if click('Camera'):continue
   shell('input','keyevent','4')
  wait(lambda:permission()==enabled,'ordinary Android camera permission '+('granted' if enabled else 'restored'))
 def start(probe=False):
  old=state()['body_generation'];shell('am','force-stop',PACKAGE)
  shell('am','start','-W','-n',COMPONENT,*(['--ez','pip_test_camera_capture','true'] if probe else []))
  return wait(lambda:s if (s:=state())['body_generation']!=old and s['foreground'] and s['character']['preferences_ready'] else None,'fresh foreground camera body')
 try:
  apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk';metrics['apk_sha256']=hashlib.sha256(apk.read_bytes()).hexdigest()
  path=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:');assert shell('sha256sum',path).decode().split()[0]==metrics['apk_sha256'];record('installed build fingerprint verified')
  original=shell('run-as',PACKAGE,'cat','files/preferences.json');initial=permission();metrics['initial_camera_permission']=initial;s=state();identity=s['character']['context']['identity']
  assert not json.loads(original).get('passive_vision',False) and not s['director']['configured']
  shell('input','keyevent','224');shell('wm','dismiss-keyguard');set_permission(True)
  shell('run-as',PACKAGE,'rm','-f','files/camera-capture-report.json');s=start(True);pid=s['speech']['main_pid'];frames=s['frames']
  lease=wait(lambda:v if (v:=read('files/camera-capture-report.json'))['stage']=='lease-expired' else None,'camera lease expires during an actual camera-worker stall',35)
  metrics['lease_report']=lease
  # Sample OS ownership and its observation interval in one ADB round trip.
  # A delayed host must report a missed window rather than an empty assertion.
  samples=metrics['lease_os_samples']=[]
  while True:
   sample=shell('sh','-c','cat /proc/uptime; cmd appops get '+PACKAGE+' CAMERA; cat /proc/uptime').decode().splitlines()
   samples.append(sample)
   assert float(sample[-1].split()[0])*1000<lease['worker_stalled_until_ms'],'Camera release was not observed before the worker resumed: '+repr(samples)
   if '(running)' not in '\n'.join(sample[1:-1]):break
   time.sleep(.05)
  record('Android confirms camera inactive while camera worker remains stalled')
  proof=wait(lambda:v if (v:=read('files/camera-capture-report.json'))['stage']=='complete' else None,'local camera capture proof completes',15)
  assert proof['passed'],proof['error'];assert len(proof['tests'])==9 and all(t['passed'] for t in proof['tests']);record('public JPEG rotation bounds fresh rear/front capture and recovery pass')
  after=wait(lambda:s if not (s:=state())['vision']['requested'] and not s['vision']['camera_open'] else None,'explicit session releases sole camera owner')
  assert not running() and after['speech']['main_pid']==pid and after['frames']>frames+50;record('same native face draws throughout capture encoding and camera failure recovery')
  assert after['vision']['body']['frames']==s['vision']['body']['frames'] and not after['speech']['bound'] and after['conversation']['state']=='idle'
  record('explicit pixels do not enter passive perception speech or model work')
  assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and after['character']['context']['identity']==identity
  record('character identity and passive opt-in preferences unchanged')
 except Exception as e:error=type(e).__name__+': '+str(e)
 finally:
  try:
   shell('am','force-stop',PACKAGE)
   if initial is not None:set_permission(initial)
   start();shell('run-as',PACKAGE,'rm','-f','files/camera-capture-report.json')
   assert not running() and not state()['vision']['requested']
   if original is not None:assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original
   record('original permission restored and idle Pip has no camera client')
  except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(dict(passed=error is None,error=error,checks=checks,proof=proof,metrics=metrics),indent=2)+'\n')
 if error:raise SystemExit(error)
if __name__=='__main__':main()
