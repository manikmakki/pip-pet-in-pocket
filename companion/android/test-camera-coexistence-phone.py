#!/usr/bin/env python3
"""Observe enabled passive awareness yielding to and resuming after camera talk.

Requires camera and microphone grants, both awareness choices and calls already
enabled, and the external model off. Changes no preferences or permissions. Opens
native preview/listening only: no photo request, saved media or network fixture.
"""
import argparse,hashlib,json,re,shlex,subprocess,time
from pathlib import Path
import xml.etree.ElementTree as ET
PACKAGE='org.pipcompanion.android.test';COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
 checks=[];metrics={};original=None;permissions=None;identity=None;error=None
 def adb(*parts):
  r=subprocess.run(['adb','-s',a.serial,*parts],capture_output=True,timeout=35)
  if r.returncode:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
  return r.stdout
 def shell(*parts):return adb('shell',shlex.join(parts))
 def state():return json.loads(shell('run-as',PACKAGE,'cat','files/body-status.json'))
 def permission_lines():return [v.strip() for v in shell('dumpsys','package',PACKAGE).decode().splitlines() if any(k in v for k in ['android.permission.CAMERA: granted=','android.permission.RECORD_AUDIO: granted='])]
 def recording():return '(running)' in shell('cmd','appops','get',PACKAGE,'RECORD_AUDIO').decode()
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
 def click(text):
  shell('uiautomator','dump','/data/local/tmp/pip-coexistence-ui.xml');root=ET.fromstring(shell('cat','/data/local/tmp/pip-coexistence-ui.xml'))
  n=next((n for n in root.iter('node') if n.get('text','').casefold()==text.casefold()),None);assert n is not None,'Missing '+text
  x,y,x2,y2=map(int,re.findall(r'\d+',n.get('bounds')));shell('input','tap',str((x+x2)//2),str((y+y2)//2))
 def start():
  old=state()['body_generation'];shell('am','force-stop',PACKAGE);shell('am','start','-W','-n',COMPONENT)
  return wait(lambda:s if (s:=state())['body_generation']!=old and s['foreground'] and s['character']['preferences_ready'] and s['director']['ready'] else None,'fresh foreground coexistence body')
 def passive():
  s=state();v=s['vision'];sound=s['audio']['acoustic']
  return s if not s['camera_conversation']['active'] and not v['explicit'] and v['camera_open'] and v.get('facing')=='front' and v['body']['frames']>2 and v['inference'].get('available') and sound.get('active') and not sound.get('voice_active') else None
 try:
  apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk';metrics['apk_sha256']=hashlib.sha256(apk.read_bytes()).hexdigest()
  path=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:');assert shell('sha256sum',path).decode().split()[0]==metrics['apk_sha256'];record('installed build fingerprint verified')
  original=shell('run-as',PACKAGE,'cat','files/preferences.json');prefs=json.loads(original);permissions=permission_lines()
  assert all(prefs.get(k,False) for k in ['passive_vision','passive_acoustic','vocal_enabled']) and len(permissions)==2 and all('granted=true' in v for v in permissions)
  assert not state()['director']['configured']
  shell('input','keyevent','224');shell('wm','dismiss-keyguard');s=start();identity=s['character']['context']['identity'];pid=s['speech']['main_pid'];first=s['frames']
  baseline=wait(passive,'enabled front-camera vision and sound awareness both deliver locally')
  generation=baseline['vision']['generation'];click('Camera')
  active=wait(lambda:s if (s:=state())['camera_conversation']['ready'] and s['vision']['explicit'] and s['vision']['facing']=='rear' and s['conversation']['streaming'] and s['audio']['acoustic'].get('voice_active') and not s['audio']['acoustic'].get('active') else None,'explicit rear-camera talk replaces passive camera and microphone ownership',35)
  count=active['vision']['body']['frames'];time.sleep(1);s=state()
  assert s['vision']['body']['frames']==count and not s['audio']['active'] and not s['object_layer']['visible'];record('explicit pixels stay outside passive vision and no enabled nonverbal clip is active')
  assert recording() and s['conversation']['stream_feeds']>0;record('only deliberate local speech capture remains active during listening')
  click('Pause microphone')
  wait(lambda:s if (s:=state())['conversation']['camera_muted'] and s['conversation']['state']=='idle' and not s['audio']['acoustic'].get('active') and not s['audio']['active'] and not recording() else None,'paused explicit session keeps passive audio and calls suspended')
  click('Switch camera')
  wait(lambda:s if (s:=state())['camera_conversation']['ready'] and s['camera_conversation']['facing']=='front' and s['conversation']['camera_muted'] and not recording() else None,'paused camera switch does not unmute or restore passive microphone')
  click('Close camera');resumed=wait(passive,'closing camera restores fresh passive front vision and local sound awareness')
  assert resumed['vision']['generation']>generation and not resumed['speech']['stream_open'] and resumed['director']['actor']['session'] is None
  assert resumed['director']['transport']['image_requests']==0
  metrics['local_photos']=resumed['camera_conversation']['captures'];record('ownership round trip uses no photo persistence or external image request')
  before=resumed['vision']['body']['frames'];wait(lambda:state()['vision']['body']['frames']>before+2,'resumed passive vision accepts newly captured frames')
  assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and permission_lines()==permissions and state()['character']['context']['identity']==identity;record('enabled preferences permissions and character identity remain exact')
  s=state();assert s['speech']['main_pid']==pid and s['frames']>first+100;record('native face remains in the same process through ownership handoffs')
 except Exception as e:
  error=type(e).__name__+': '+str(e)
  try:
   s=state();metrics['failure']={k:s[k] for k in ['conversation','camera_conversation','speech']};metrics['failure']['vision']={k:s['vision'].get(k) for k in ['camera_open','explicit','requested','generation','reason']};metrics['failure']['audio']=s['audio']['acoustic']
  except Exception:pass
 finally:
  try:
   shell('am','force-stop',PACKAGE);start();shell('rm','-f','/data/local/tmp/pip-coexistence-ui.xml')
   if original is not None:assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and permission_lines()==permissions
   assert not state()['camera_conversation']['active'];record('cleanup retains normal enabled awareness with explicit session closed')
  except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(dict(passed=error is None,error=error,checks=checks,metrics=metrics),indent=2)+'\n')
 if error:raise SystemExit(error)
if __name__=='__main__':main()
