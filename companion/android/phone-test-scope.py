#!/usr/bin/env python3
"""Temporarily isolate hardware proofs and restore the exact saved preferences.

Preparation opts out through ordinary app controls. Restoration happens while
the debug app is stopped, atomically replaces only the saved preferences and
checks that character identity and original Android permissions are unchanged.
The state file survives an interrupted runner so restoration can be retried.
"""
import argparse,base64,json,re,shlex,subprocess,time
from pathlib import Path
import xml.etree.ElementTree as ET
PACKAGE='org.pipcompanion.android.test';COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--state',required=True,type=Path);p.add_argument('--action',required=True,choices=['prepare','restore']);a=p.parse_args()
 def adb(*args,data=None):
  r=subprocess.run(['adb','-s',a.serial,*args],input=data,capture_output=True,timeout=35)
  if r.returncode:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
  return r.stdout
 def shell(*args):return adb('shell',shlex.join(args))
 def read(path):return json.loads(shell('run-as',PACKAGE,'cat',path))
 def optional(path):
  r=subprocess.run(['adb','-s',a.serial,'shell',shlex.join(['run-as',PACKAGE,'cat',path])],capture_output=True,timeout=35)
  return base64.b64encode(r.stdout).decode() if r.returncode==0 else None
 def state():return read('files/body-status.json')
 def permissions():return [v.strip() for v in shell('dumpsys','package',PACKAGE).decode().splitlines() if any(k in v for k in ['android.permission.CAMERA: granted=','android.permission.RECORD_AUDIO: granted='])]
 def wait(fn,label):
  until=time.monotonic()+20
  while time.monotonic()<until:
   try:
    v=fn()
    if v:return v
   except (RuntimeError,KeyError,ValueError):pass
   time.sleep(.15)
  raise AssertionError(label)
 def click(text=None,desc=None):
  shell('uiautomator','dump','/data/local/tmp/pip-test-scope-ui.xml');root=ET.fromstring(shell('cat','/data/local/tmp/pip-test-scope-ui.xml'))
  n=next((n for n in root.iter('node') if (text and n.get('text','').casefold()==text.casefold()) or (desc and n.get('content-desc')==desc)),None)
  assert n is not None,'Missing '+str(text or desc)
  x,y,x2,y2=map(int,re.findall(r'\d+',n.get('bounds')));shell('input','tap',str((x+x2)//2),str((y+y2)//2))
 def start():
  old=state()['body_generation'];shell('am','force-stop',PACKAGE);shell('am','start','-W','-n',COMPONENT)
  return wait(lambda:s if (s:=state())['body_generation']!=old and s['foreground'] and s['character']['preferences_ready'] else None,'Fresh foreground body unavailable')
 if a.action=='prepare':
  if a.state.exists():assert json.loads(a.state.read_text()).get('restored'), 'Previous phone test scope still needs restoration'
  s=state();assert not s['director']['configured'] and s['conversation']['state']=='idle' and not s['camera_conversation']['active'],'Explicit work must be idle and external connection off'
  saved=dict(serial=a.serial,preferences_b64=base64.b64encode(shell('run-as',PACKAGE,'cat','files/preferences.json')).decode(),permissions=permissions(),identity=s['character']['context']['identity'],restored=False,
      connections={name:optional('files/'+name) for name in ['model-connection.json','model-connection.json.bak']})
  a.state.parent.mkdir(parents=True,exist_ok=True);a.state.write_text(json.dumps(saved,indent=2)+'\n');a.state.chmod(0o600)
  try:
   shell('input','keyevent','224');shell('wm','dismiss-keyguard')
   v=list(map(float,s['viewport'].split(',')));o=list(map(float,s['view_origin'].split(',')))
   shell('input','tap',str(round(o[0]+(v[0]+v[2])/2)),str(round(o[1]+(v[1]+v[3])/2)))
   click(desc='Settings');wait(lambda:state()['settings']['open'],'Settings unavailable')
   for key,label in [('passive_vision','Look around'),('passive_acoustic','Sound awareness'),('vocal_enabled','Nonverbal calls')]:
    if read('files/preferences.json').get(key,False):click(text=label);wait(lambda:not read('files/preferences.json').get(key,False),'Opt-out not saved')
   click(text='Done')
   wait(lambda:not state()['vision']['requested'] and not state()['audio']['acoustic'].get('active') and not state()['audio']['speech_playing'],'Hardware proof isolation unavailable')
   print('PASS isolated sensing and calls through app controls; original choices saved',flush=True)
  except Exception:
   print('Preparation interrupted; run restore with the same state file',flush=True);raise
 else:
  saved=json.loads(a.state.read_text());assert saved['serial']==a.serial
  assert permissions()==saved['permissions'],'A test has not restored its original permissions'
  raw=base64.b64decode(saved['preferences_b64'],validate=True)
  shell('am','force-stop',PACKAGE)
  adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > files/preferences.json.test-restore'),data=raw)
  shell('run-as',PACKAGE,'chmod','600','files/preferences.json.test-restore')
  shell('run-as',PACKAGE,'mv','files/preferences.json.test-restore','files/preferences.json')
  for name,value in saved['connections'].items():
   if value is None:shell('run-as',PACKAGE,'rm','-f','files/'+name)
   else:
    adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > files/'+name+'.test-restore'),data=base64.b64decode(value,validate=True))
    shell('run-as',PACKAGE,'chmod','600','files/'+name+'.test-restore');shell('run-as',PACKAGE,'mv','files/'+name+'.test-restore','files/'+name)
  s=start();assert shell('run-as',PACKAGE,'cat','files/preferences.json')==raw and s['character']['context']['identity']==saved['identity'] and permissions()==saved['permissions']
  saved['restored']=True;a.state.write_text(json.dumps(saved,indent=2)+'\n');a.state.chmod(0o600)
  print('PASS exact original preferences, identity and permissions restored',flush=True)
if __name__=='__main__':main()
