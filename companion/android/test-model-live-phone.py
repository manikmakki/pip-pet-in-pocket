#!/usr/bin/env python3
"""Public two-turn LAN model conversation through the real Android UI and voice.

Uses the owner's existing model config; no ADB network route is created. Only
fixed public utterances are submitted. Replies remain ephemeral and are not
printed or saved. Original connection files/preferences/permissions are restored.
"""
import argparse,hashlib,json,re,shlex,subprocess,time
from pathlib import Path
import xml.etree.ElementTree as ET
PACKAGE='org.pipcompanion.android.test';COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--config',required=True,type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--scope',choices=['lan','fixture'],default='lan');p.add_argument('--lease-check',action='store_true');a=p.parse_args()
 assert not a.lease_check or a.scope=='fixture','Main-thread stall requires a controlled delayed public fixture'
 checks=[];metrics={'scope':a.scope};error=None;original=None;connections={};permissions=None;identity=None
 config=json.loads(a.config.read_text())
 def adb(*args,data=None,allow_failure=False):
  r=subprocess.run(['adb','-s',a.serial,*args],input=data,capture_output=True,timeout=35)
  if r.returncode and not allow_failure:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
  return r.stdout
 def shell(*args,**kwargs):return adb('shell',shlex.join(args),**kwargs)
 def read(path):return json.loads(shell('run-as',PACKAGE,'cat',path))
 def state():return read('files/body-status.json')
 def record(label):checks.append(label);print('PASS',label,flush=True)
 def wait(fn,label,seconds=30):
  end=time.monotonic()+seconds
  while time.monotonic()<end:
   try:
    value=fn()
    if value:record(label);return value
   except (RuntimeError,ValueError,KeyError):pass
   time.sleep(.15)
  raise AssertionError(label+': timed out')
 def permission_state():return [l.strip() for l in shell('dumpsys','package',PACKAGE).decode().splitlines() if any(k in l for k in ['android.permission.CAMERA: granted=','android.permission.RECORD_AUDIO: granted='])]
 def hierarchy():
  shell('uiautomator','dump','/data/local/tmp/pip-model-ui.xml');return ET.fromstring(shell('cat','/data/local/tmp/pip-model-ui.xml'))
 def node(text=None,desc=None):
  n=next((n for n in hierarchy().iter('node') if (text and n.get('text','').casefold()==text.casefold()) or (desc and n.get('content-desc')==desc)),None)
  assert n is not None,'Missing '+str(text or desc);return n
 def tap(n):
  x,y,x2,y2=map(int,re.findall(r'\d+',n.get('bounds')));shell('input','tap',str((x+x2)//2),str((y+y2)//2))
 def click(text=None,desc=None):tap(node(text,desc))
 def enter(desc,value):
  n=node(desc=desc);tap(n);shell('input','keyevent','123')
  shell('input','keyevent',*(['67']*(len(n.get('text',''))+8)))
  if value:shell('input','text',str(value))
 def start():
  old=state()['body_generation'];shell('am','force-stop',PACKAGE);shell('am','start','-W','-n',COMPONENT)
  def ready():
   s=state();return s if s['body_generation']!=old and s['foreground'] and s.get('director',{}).get('ready') else None
  return wait(ready,'fresh foreground director ready')
 try:
  apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk';metrics['apk_sha256']=hashlib.sha256(apk.read_bytes()).hexdigest()
  installed=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:');assert shell('sha256sum',installed).decode().split()[0]==metrics['apk_sha256'];record('installed build fingerprint verified')
  original=shell('run-as',PACKAGE,'cat','files/preferences.json');permissions=permission_state();routes=adb('reverse','--list')
  for name in ['model-connection.json','model-connection.json.bak']:
   connections[name]=shell('run-as',PACKAGE,'cat','files/'+name,allow_failure=True)
  shell('input','keyevent','224');shell('wm','dismiss-keyguard');s=start();identity=s['character']['context']['identity']
  v=list(map(float,s['viewport'].split(',')));o=list(map(float,s['view_origin'].split(',')))
  shell('input','tap',str(round(o[0]+(v[0]+v[2])/2)),str(round(o[1]+(v[1]+v[3])/2)))
  click(desc='Settings');wait(lambda:state()['settings']['open'],'native Settings open');click(text='Model connection')
  enter('Model base URL',config['llm_base_url']);enter('Model ID',config['llm_model']);enter('Timeout (seconds)',format(config.get('llm_timeout',15),'g'))
  shell('input','keyevent','4');click(text='Apply')
  wait(lambda:(v:=read('files/model-connection.json')).get('base_url')==config['llm_base_url'] and v.get('model')==config['llm_model'] and v.get('timeout')==config.get('llm_timeout',15),'model connection saved through ordinary app controls')
  click(text='Done');wait(lambda:not state()['settings']['open'] and state()['director']['foreground'],'director resumes after Settings')
  wait(lambda:state()['director']['transport']['successes']>0,'OnePlus validates a configured model decision ('+a.scope+')',35)
  if a.lease_check:
   before=state();cancelled=before['conversation']['cancelled'];completed=before['conversation']['completed']
   shell('am','start','-W','-n',COMPONENT,'--ez','pip_test_model_turn','true')
   wait(lambda:state()['conversation']['state']=='thinking' and state()['director']['transport']['turn_active'],'delayed public turn reaches the shared HTTP owner')
   shell('am','broadcast','-a',PACKAGE+'.STALL_MAIN','-p',PACKAGE,'--ei','milliseconds','1200')
   wait(lambda:state()['conversation']['state']=='idle' and state()['conversation']['cancelled']>cancelled and not state()['director']['turn_pending'],'missing main-thread lease cancels the turn and releases thinking state')
   time.sleep(2)
   after=state();assert after['conversation']['completed']==completed and not after['audio']['speech_playing']
   record('late model completion cannot speak or replay after a main-thread stall')
  before=state();pid=before['speech']['main_pid'];successes=before['director']['transport']['turn_successes'];frames=before['frames']
  shell('am','start','-W','-n',COMPONENT,'--ez','pip_test_model_turn','true')
  wait(lambda:state()['conversation']['completed']>=1,'first fixed public model reply completes real local speech playback',85)
  after=state();assert after['conversation']['failures']==0 and after['director']['transport']['turn_successes']>successes
  assert after['director']['transport']['turn_history_messages']==0
  record('first explicit turn uses the model with an empty temporary history')
  assert after['speech']['main_pid']==pid and after['frames']>frames+50;record('same native face keeps drawing during model inference and speech ('+a.scope+')')
  shell('input','keyevent','3');wait(lambda:not state()['director']['foreground'] and not state()['director']['transport']['active'],'Home revokes model authority and speech')
  shell('am','start','-W','-n',COMPONENT);wait(lambda:state()['director']['foreground'] and state()['conversation']['state']=='idle','returning foreground does not replay the completed reply')
  assert state()['speech']['main_pid']==pid;record('ordinary temporary dialogue survives a body foreground change in the same app process')
  completed_before_followup=state()['conversation']['completed']
  successes_before_followup=state()['director']['transport']['turn_successes']
  shell('am','start','-W','-n',COMPONENT,'--ez','pip_test_model_followup','true')
  wait(lambda:state()['conversation']['completed']>completed_before_followup,'public follow-up completes model reply and local speech',85)
  after=state();assert after['conversation']['failures']==0 and after['director']['transport']['turn_history_messages']==2 and after['director']['transport']['turn_successes']>successes_before_followup
  record('follow-up request includes exactly the prior public user and assistant messages')
  snapshot=shell('run-as',PACKAGE,'cat','files/character/state.json')
  saved=json.loads(snapshot);assert saved['id']==identity and 'attention' in saved
  assert not any(k in saved['attention'] for k in ['conversation','history','visual','web'])
  for value in [b'Hello Pip. Please greet me in one short sentence.',b'What did I just ask you to do?']:
   assert value not in snapshot and value not in shell('run-as',PACKAGE,'cat','files/body-status.json')
  record('compact attention checkpoints exclude dialogue image and web state')
  assert adb('reverse','--list')==routes
  record('direct LAN model traffic uses no added ADB route' if a.scope=='lan' else 'controlled fixture route verifies software integration only; no direct LAN claim')
  assert permission_state()==permissions and shell('run-as',PACKAGE,'cat','files/preferences.json')==original
  record('identity body preferences and sensing permissions remain unchanged')
  metrics['model_successes']=after['director']['transport']['successes'];metrics['completed_public_turns']=after['conversation']['completed'];metrics['followup_history_messages']=2
  metrics['model_turn_successes']=after['director']['transport']['turn_successes'];metrics['model_turn_fallbacks']=after['director']['transport']['turn_fallbacks']
 except Exception as e:
  error=type(e).__name__+': '+str(e)
  try:
   failed=state();metrics['failure_transport']=failed['director']['transport'];metrics['failure_conversation']=failed['conversation']
   metrics['failure_foreground']=failed['foreground'];metrics['failure_main_pid']=failed['speech']['main_pid']
  except Exception:pass
 finally:
  try:
   shell('am','force-stop',PACKAGE)
   for name,value in connections.items():
    shell('run-as',PACKAGE,'rm','-f','files/'+name)
    if value:
     adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > files/'+name),data=value);shell('run-as',PACKAGE,'chmod','600','files/'+name)
   shell('am','start','-W','-n',COMPONENT)
   wait(lambda:state()['foreground'] and state()['director']['ready'] and state()['conversation']['state']=='idle','original connection restored and Pip foreground idle')
   if original is not None:assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and permission_state()==permissions
   record('test restores the exact original model connection files')
  except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(dict(passed=error is None,error=error,checks=checks,metrics=metrics),indent=2)+'\n')
 if error:raise SystemExit(error)
if __name__=='__main__':main()
