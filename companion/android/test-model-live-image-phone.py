#!/usr/bin/env python3
"""Direct Wi-Fi configured-model OCR of a fixed generated public test card.

No camera image or character context is used. No ADB route is added. Replies
stay ephemeral; only successful code-reading and content-free counters are saved.
The normal app model settings remain off and unchanged.
"""
import argparse,hashlib,json,shlex,subprocess,time
from pathlib import Path
PACKAGE='org.pipcompanion.android.test';COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--config',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 checks=[];proof=None;error=None;original=None;connection=None;apk_hash=None
 def adb(*parts,data=None,allow_failure=False):
  r=subprocess.run(['adb','-s',a.serial,*parts],input=data,capture_output=True,timeout=35)
  if r.returncode and not allow_failure:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
  return r.stdout
 def shell(*parts,**kwargs):return adb('shell',shlex.join(parts),**kwargs)
 def read(path):return json.loads(shell('run-as',PACKAGE,'cat',path))
 def state():return read('files/body-status.json')
 def permissions():return [v.strip() for v in shell('dumpsys','package',PACKAGE).decode().splitlines() if any(k in v for k in ['android.permission.CAMERA: granted=','android.permission.RECORD_AUDIO: granted='])]
 def record(label):checks.append(label);print('PASS',label,flush=True)
 def wait(fn,label,seconds=35):
  end=time.monotonic()+seconds
  while time.monotonic()<end:
   try:
    v=fn()
    if v:record(label);return v
   except (RuntimeError,KeyError,ValueError):pass
   time.sleep(.15)
  raise AssertionError(label+': timed out')
 try:
  apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk';apk_hash=hashlib.sha256(apk.read_bytes()).hexdigest()
  path=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:');assert shell('sha256sum',path).decode().split()[0]==apk_hash;record('installed build fingerprint verified')
  before=state();assert not before['director']['configured']
  assert not before['camera_conversation']['active'] and before['conversation']['state']=='idle','Phone is in an explicit conversation'
  original=shell('run-as',PACKAGE,'cat','files/preferences.json');connection=shell('run-as',PACKAGE,'cat','files/model-connection.json',allow_failure=True)
  perms=permissions();identity=before['character']['context']['identity'];routes=adb('reverse','--list')
  source=json.loads(a.config.read_text());selected=dict(base_url=source['llm_base_url'],model=source['llm_model'],timeout=source.get('llm_timeout',15))
  shell('run-as',PACKAGE,'mkdir','-p','cache/model-live-image')
  adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > cache/model-live-image/connection.json'),data=json.dumps(selected).encode())
  shell('run-as',PACKAGE,'chmod','600','cache/model-live-image/connection.json');shell('run-as',PACKAGE,'rm','-f','files/live-model-image-report.json')
  shell('input','keyevent','224');shell('wm','dismiss-keyguard');shell('am','force-stop',PACKAGE)
  shell('am','start','-W','-n',COMPONENT,'--ez','pip_test_live_model_image','true')
  first=wait(lambda:s if (s:=state())['body_generation']!=before['body_generation'] and s['foreground'] else None,'fresh native face foreground for direct public image request')
  proof=wait(lambda:read('files/live-model-image-report.json'),'configured Wi-Fi model completes fixed public image probe',45)
  assert proof['passed'],proof['error'];assert proof['valid_model_reply'] and proof['public_code_read']
  record('configured model reads the generated public image code in a validated exact-turn reply')
  assert proof['transport']['image_requests']==1 and proof['transport']['turn_successes']==1 and proof['transport']['turn_fallbacks']==0
  record('real image inference succeeds with no fallback')
  after=state();assert after['speech']['main_pid']==first['speech']['main_pid'] and after['frames']>first['frames'];record('same native face remains responsive through direct image inference')
  assert not after['camera_conversation']['active'] and not after['speech']['bound'] and not after['audio']['speech_playing']
  assert not after['audio']['acoustic'].get('voice_active');record('public image request starts no camera conversation microphone turn or speech')
  assert permissions()==perms and shell('run-as',PACKAGE,'cat','files/preferences.json')==original and after['character']['context']['identity']==identity
  record('character body preferences and sensing permissions unchanged')
  assert adb('reverse','--list')==routes;record('direct Wi-Fi image traffic uses no added ADB route')
 except Exception as e:error=type(e).__name__+': '+str(e)
 finally:
  try:
   shell('run-as',PACKAGE,'rm','-f','cache/model-live-image/connection.json','files/live-model-image-report.json')
   if original is not None:assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original
   if connection is not None:assert shell('run-as',PACKAGE,'cat','files/model-connection.json',allow_failure=True)==connection
   record('temporary endpoint file removed and normal connection settings retained')
  except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(dict(passed=error is None,error=error,checks=checks,proof=proof,apk_sha256=apk_hash,scope='Direct Wi-Fi public test-card OCR; no physical image used or sent; saved awareness preferences retained'),indent=2)+'\n')
 if error:raise SystemExit(error)
if __name__=='__main__':main()
