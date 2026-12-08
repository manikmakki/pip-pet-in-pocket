#!/usr/bin/env python3
"""Fixed public lookup through native Android conversation, direct phone Internet.

No ADB routes, changed preferences, configured model, physical photo or captured
microphone input. Keeps only content-free counters and exact setting hashes.
"""
import argparse,hashlib,json,re,shlex,subprocess,time
from pathlib import Path
import xml.etree.ElementTree as ET
PACKAGE='org.pipcompanion.android.test';COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
 checks=[];metrics={'scope':'direct-phone-internet','query':'Saturn rings composition','physical_media':False};error=None;original=None
 def adb(*args,data=None,optional=False):
  r=subprocess.run(['adb','-s',a.serial,*args],input=data,capture_output=True,timeout=35)
  if r.returncode and not optional:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
  return r.stdout
 def shell(*args,**kw):return adb('shell',shlex.join(args),**kw)
 def read(path):
  for attempt in range(8):
   try:return json.loads(shell('run-as',PACKAGE,'cat',path))
   except json.JSONDecodeError:
    if attempt==7:raise
    time.sleep(.01)
 def state():return read('files/body-status.json')
 def record(label):checks.append(label);print('PASS',label,flush=True)
 def wait(fn,label,seconds=30):
  end=time.monotonic()+seconds
  while time.monotonic()<end:
   try:
    v=fn()
    if v:record(label);return v
   except (RuntimeError,ValueError,KeyError):pass
   time.sleep(.1)
  raise AssertionError(label+': timed out')
 def permissions():return [l.strip() for l in shell('dumpsys','package',PACKAGE).decode().splitlines() if any(k in l for k in ['android.permission.CAMERA: granted=','android.permission.RECORD_AUDIO: granted='])]
 def start():
  old=state()['body_generation'];shell('am','force-stop',PACKAGE);shell('am','start','-W','-n',COMPONENT)
  return wait(lambda:s if (s:=state())['body_generation']!=old and s['foreground'] and s['director']['ready'] else None,'fresh native foreground body')
 def search():shell('am','broadcast','-a',PACKAGE+'.WEB_PUBLIC_SEARCH','-p',PACKAGE)
 def dismiss():
  shell('uiautomator','dump','/data/local/tmp/pip-web-ui.xml');root=ET.fromstring(shell('cat','/data/local/tmp/pip-web-ui.xml'))
  node=next((n for n in root.iter('node') if n.get('text','').casefold()=='dismiss search' or n.get('content-desc')=='Dismiss search'),None);assert node is not None
  x,y,x2,y2=map(int,re.findall(r'\d+',node.get('bounds')));shell('input','tap',str((x+x2)//2),str((y+y2)//2))
 try:
  apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk';metrics['apk_sha256']=hashlib.sha256(apk.read_bytes()).hexdigest()
  installed=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:');assert shell('sha256sum',installed).decode().split()[0]==metrics['apk_sha256'];record('installed build fingerprint verified')
  original=shell('run-as',PACKAGE,'cat','files/preferences.json');permission=permissions();routes=adb('reverse','--list')
  connections={n:shell('run-as',PACKAGE,'cat','files/'+n,optional=True) for n in ['model-connection.json','model-connection.json.bak']}
  assert not any(connections.values()) and not routes.strip(),'Normal connection must be off and no ADB reverse routes may exist'
  shell('input','keyevent','224');shell('wm','dismiss-keyguard');s=start();identity=s['character']['context']['identity'];pid=s['speech']['main_pid'];frames=s['frames']
  voice=s['conversation']['completed'];search()
  searching=wait(lambda:s if (s:=state())['conversation']['state']=='searching' and s['web_presentation']['visible'] and s['director']['web']['busy'] else None,'explicit public lookup enters native searching presentation')
  assert not searching['camera_conversation']['active'] and not searching['audio']['acoustic'].get('voice_active') and not searching['speech']['stream_open'];record('search uses no explicit camera or speech recorder')
  reading=False;phases=set();end=time.monotonic()+50;finished=None
  while time.monotonic()<end:
   s=state();phases.add(s['conversation']['state']);reading|=s['conversation']['state']=='reading'
   if s['conversation']['completed']>voice and s['conversation']['state']=='idle':finished=s;break
   time.sleep(.12)
  assert finished is not None,'Search and local spoken reply did not complete'
  metrics['web']=finished['director']['web'];metrics['presentation']=finished['web_presentation'];metrics['phases']=sorted(phases)
  assert finished['director']['web']['completed']==1 and not finished['director']['web']['busy'] and finished['director']['web']['sockets']==0;record('bounded web worker completes and releases every socket')
  assert finished['director']['web']['last_results'] in range(1,5),'No live provider results available'
  assert finished['director']['web']['last_pages'] in range(1,3),'No live public page could be read'
  record('direct phone Internet yields labelled snippets and readable public pages')
  assert finished['web_presentation']['visible'] and finished['web_presentation']['completed'] and finished['web_presentation']['sources']==finished['director']['web']['last_results'];record('native source list survives local spoken reply with completion status')
  assert finished['director']['transport']['requests']==0 and finished['director']['transport']['image_requests']==0;record('offline model setting makes no external model or image request')
  assert finished['speech']['main_pid']==pid and finished['frames']>frames+100;record('native face stays live in the same process throughout lookup')
  dismiss();wait(lambda:not state()['web_presentation']['visible'],'native dismiss clears source presentation')
  before=state()['conversation']['completed'];search();wait(lambda:state()['director']['web']['busy'],'second public lookup starts before cancellation')
  shell('input','keyevent','3')
  wait(lambda:s if not (s:=state())['foreground'] and s['director']['web']['sockets']==0 else None,'Home revokes foreground web sockets')
  shell('am','start','-W','-n',COMPONENT)
  wait(lambda:s if (s:=state())['foreground'] and s['conversation']['state']=='idle' and not s['director']['web']['busy'] and not s['web_presentation']['visible'] else None,'return to Pip rejects cancelled search callbacks')
  time.sleep(2);assert state()['conversation']['completed']==before;record('cancelled lookup cannot synthesize or play a late reply')
  assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and permissions()==permission and state()['character']['context']['identity']==identity
  assert adb('reverse','--list')==routes and {n:shell('run-as',PACKAGE,'cat','files/'+n,optional=True) for n in connections}==connections;record('original identity preferences permissions connections and routes remain exact')
 except Exception as e:
  error=type(e).__name__+': '+str(e)
  try:
   s=state();metrics['failure']={k:s.get(k) for k in ['conversation','web_presentation']};metrics['failure']['web']=s['director'].get('web')
  except Exception:pass
 finally:
  try:
   shell('am','force-stop',PACKAGE);shell('am','start','-W','-n',COMPONENT);shell('rm','-f','/data/local/tmp/pip-web-ui.xml')
   wait(lambda:state()['foreground'] and state()['conversation']['state']=='idle','cleanup restores normal foreground idle Pip')
   if original is not None:assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and permissions()==permission
  except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(dict(passed=error is None,error=error,checks=checks,metrics=metrics),indent=2)+'\n')
 if error:raise SystemExit(error)
if __name__=='__main__':main()
