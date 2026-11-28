#!/usr/bin/env python3
"""Isolated profile compatibility and two-minute physical petting review."""
import argparse,hashlib,json,os,socket,subprocess,tempfile,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
profile={'version':1,'rate_hz':25,'peak_ms':9,'breath_ms':4000,'depth':.67,'pauses':True,'pause_ms':120,'variation':.05}
prod=Path.home()/'.local/state/pip-phone/character/state.json';before=prod.read_bytes();app=None;runtime=None;seq=0
report={'isolated':True,'checks':{},'samples':[],'errors':[]}
def request(peer,message):
 global seq
 seq+=1;c=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);path=runtime/('purr-review-'+str(seq));c.bind(str(path));c.settimeout(2)
 try:c.sendto((message.encode() if isinstance(message,str) else json.dumps(message).encode()),str(runtime/(peer+'.sock')));return json.loads(c.recv(65536))
 finally:c.close();path.unlink(missing_ok=True)
def wait(fn,seconds=15):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  try:
   value=fn()
   if value:return value
  except (OSError,ValueError,KeyError):pass
  if app and app.poll() is not None:raise RuntimeError('Pip exited')
  time.sleep(.05)
 raise TimeoutError('Phone condition timed out')
with tempfile.TemporaryDirectory(prefix='pip-breathing-app-') as directory:
 base=Path(directory)
 def start(case,record,enabled):
  global app,runtime
  state=base/case;state.mkdir();(state/'purr-profile.json').write_text(json.dumps(record));(state/'feedback.json').write_text(json.dumps({'version':1,'enabled':enabled,'strength':.32}))
  app=subprocess.Popen(['python3',str(a.root/'phone-app.py'),'--root',str(a.root),'--state-dir',str(state)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  def ready():
   global runtime
   runtime=Path(json.loads((state/'runtime.json').read_text())['runtime']);b=request('face','status');return b if b.get('active') and b.get('visible') else None
  body=wait(ready);return state,body
 def close():
  app.terminate();app.wait(timeout=12)
 try:
  state,body=start('invalid',{'version':99},False);h=body['haptics'];report['checks']['bad_profile_falls_back_without_enabling']=h['mode']=='legacy' and bool(h['profileError']) and not h['feedbackEnabled'];close()
  state,body=start('valid',{'version':1,'mode':'breathing','profile':profile},False);h=body['haptics'];report['checks']['valid_profile_exact_and_disabled']=h['mode']=='breathing' and h['profile']==profile and not h['feedbackEnabled']
  request('face','haptics '+json.dumps({'operation':'preview'}));time.sleep(.1);report['checks']['synthetic_preview_cannot_start_breathing']=request('face','status')['haptics']['bursts']==0
  original=request('face','haptics '+json.dumps({'operation':'original'}));report['checks']['revert_preserves_disabled_and_strength']=original['mode']=='legacy' and not original['feedbackEnabled'] and original['strength']==.32;close()
  state,body=start('review',{'version':1,'mode':'breathing','profile':profile},True)
  request('face','metrics reset');started=time.monotonic();phase='face';print('BREATHING_REVIEW face 60 seconds',flush=True)
  for generation,facing in [(0,None),(1,'rear'),(2,'front')]:
   until=60 if generation==0 else 90 if generation==1 else 120
   if facing:
    request('face','camera '+json.dumps({'operation':'start','session_id':'breathing-review','camera_generation':generation,'facing':facing}))
    wait(lambda:request('face','status')['camera']['ready'],8);phase=facing;print('BREATHING_REVIEW '+facing+' 30 seconds',flush=True)
   while time.monotonic()-started<until:
    body=request('face','status');report['samples'].append({'at':round(time.monotonic()-started,2),'phase':phase,'body':body});time.sleep(1)
  request('face','camera '+json.dumps({'operation':'stop'}));report['final']=request('face','status');report['duration_seconds']=time.monotonic()-started
  report['checks']['camera_released']=not wait(lambda:request('face','status') if not request('face','status')['camera']['open'] else None,3)['camera']['open']
  report['checks']['face_fps_near60']=report['final']['metrics']['fps']>=58
  report['checks']['frame_p95_below25']=report['final']['metrics']['frame_ms_p95']<25
  report['physical_touch_samples']=report['final']['metrics']['physical_latency_samples'];report['physical_touch_p95_ms']=report['final']['metrics']['qt_input_to_swap_ms_p95'] if report['physical_touch_samples'] else None
  report['purr_bursts_by_phase']={phase:max((x['body']['haptics']['bursts'] for x in report['samples'] if x['phase']==phase),default=0) for phase in ['face','rear','front']}
  close();report['checks']['production_character_byte_identical']=prod.read_bytes()==before
 except Exception as e:report['errors'].append(str(e))
 finally:
  if app and app.poll() is None:app.terminate();app.wait(timeout=12)
  report['production_sha256']=hashlib.sha256(before).hexdigest()
  with open('/tmp/pip-phone-app.log','ab') as log:subprocess.Popen(['python3',str(a.root/'phone-app.py'),'--root',str(a.root)],stdout=log,stderr=log,stdin=subprocess.DEVNULL,start_new_session=True)
report['passed']=not report['errors'] and all(report['checks'].values());a.output.write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='samples'}),flush=True)
