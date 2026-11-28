#!/usr/bin/env python3
"""Isolated native controls and real HFD trace. No production profile writes."""
import argparse,json,os,re,socket,subprocess,tempfile,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--trace',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
runtime=Path('/run/user')/str(os.getuid());serial=0;app=None
report={'checks':{},'trials':[],'errors':[]};production=Path.home()/'.local/state/pip-phone/character/state.json'
def request(command,**kw):
 global serial
 serial+=1;s=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);path=runtime/('breath-test-'+str(os.getpid())+'-'+str(serial));s.bind(str(path));s.settimeout(2)
 try:s.sendto(json.dumps(dict(command=command,**kw)).encode(),str(runtime/'pip-motor-lab.sock'));return json.loads(s.recv(65536))
 finally:s.close();path.unlink(missing_ok=True)
def wait(fn,seconds=12):
 until=time.monotonic()+seconds
 while time.monotonic()<until:
  try:
   v=fn()
   if v:return v
  except (OSError,ValueError,KeyError):pass
  if app and app.poll() is not None:raise RuntimeError('Lab exited')
  time.sleep(.03)
 raise TimeoutError('Lab condition timed out')
with tempfile.TemporaryDirectory(prefix='pip-breathing-check-') as directory:
 state=Path(directory);target=state/'pip/purr-profile.json'
 def launch(target_path):
  global app
  app=subprocess.Popen(['python3',str(a.root/'motor-lab.py'),'--state-dir',str(state),'--profile-target',str(target_path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  return wait(lambda:request('status') if (state/'runtime.json').exists() and request('status')['foreground'] else None)
 try:
  first=launch(target);before=production.read_bytes();report['checks']['starter_is_silent']=first['tab']=='breathing' and first['api_starts']==0
  request('touch',phase='press',id=1,target='hold-pad');time.sleep(.2)
  request('touch',phase='press',id=2,target='purr-rate-slider',fraction=.2)
  request('touch',phase='move',id=2,target='purr-rate-slider',fraction=.8);time.sleep(.3)
  moved=request('status');report['checks']['two_finger_live_rate']=moved['holding'] and moved['profile']['rate_hz']>=24 and moved['purr']['cycle']==0
  start=time.monotonic();request('touch',phase='release',id=1,target='hold-pad')
  wait(lambda:not request('status')['holding'] and not request('status')['purr']['engaged'] and not request('status')['running'],.3)
  report['release_ms']=(time.monotonic()-start)*1000;report['checks']['pad_release_with_other_finger_down']=report['release_ms']<230
  request('touch',phase='release',id=2,target='purr-rate-slider')
  for rate in [10,15,20,25,30]:
   request('profile',profile={'rate_hz':rate,'peak_ms':6,'depth':0,'variation':0,'pauses':False})
   start=time.time();request('press');time.sleep(3.2);status=request('status');end=time.time();request('stop')
   report['trials'].append({'requested_hz':rate,'start':start,'end':end,'status':status})
  request('profile',profile={'rate_hz':25,'peak_ms':9,'depth':.67,'variation':.05,'pauses':True})
  request('press');time.sleep(8.05);pause=request('status');report['checks']['breathing_reaches_second_cycle']=pause['purr']['cycle']>=1
  time.sleep(12.2);limited=request('status');report['checks']['twenty_second_cap_latches']=not limited['holding'] and limited['purr']['phase']=='limit'
  request('press');report['checks']['limit_requires_release']=not request('status')['holding'];request('release');request('stop');request('local_enabled',enabled=False);n=request('status')['api_starts'];request('press');time.sleep(.1)
  report['checks']['disabled_no_output']=request('status')['api_starts']==n;request('local_enabled',enabled=True)
  old=request('status')['profile'];bad=request('profile',profile={'rate_hz':24,'peak_ms':99});report['checks']['invalid_update_atomic']=not bad['ok'] and request('status')['profile']==old
  request('save_profile');saved=json.loads((state/'purr-profile.json').read_text());report['checks']['saved_profile_matches']=saved['profile']==old
  request('apply_profile');app.wait(timeout=8);report['checks']['apply_to_isolated_target']=json.loads(target.read_text())['profile']==old
  launch(target);report['checks']['saved_profile_reloads']=request('status')['profile']==old
  request('restore_original');app.wait(timeout=8);report['checks']['restore_original_isolated']=json.loads(target.read_text())['mode']=='legacy'
  launch('/proc/pip-no-write/profile.json');request('apply_profile');failed=request('status');report['checks']['failed_apply_leaves_lab_usable']=app.poll() is None and failed['ok'] and 'Could not apply' in failed['note']
  request('quit');app.wait(timeout=8)
  # Normal app can save timestamps after restoration; identity and learning must match.
  b=json.loads(before);after=json.loads(production.read_text());report['checks']['character_preserved']=all(after[k]==b[k] for k in ['id','counts','preferences'])
  report['character']={k:after[k] for k in ['id','counts','preferences']}
  trace=a.trace.read_text();calls=[]
  for block in trace.split('method call '):
   stamp=re.search(r'time=(\d+\.\d+)',block);duration=re.search(r'\n\s+int32 (\d+)',block)
   if stamp and duration:calls.append((float(stamp[1]),int(duration[1])))
  report['motor_calls']=len(calls);report['checks']['bounded_real_motor_calls']=bool(calls) and max(d for _,d in calls)<=15
  for trial in report['trials']:
   times=[t for t,_ in calls if trial['start']+.35<t<trial['end']-.05]
   intervals=[(y-x)*1000 for x,y in zip(times,times[1:])]
   trial['observed_hz']=1000/ (sum(intervals)/len(intervals)) if intervals else 0
   trial['jitter_ms_p95']=sorted(abs(v-1000/trial['requested_hz']) for v in intervals)[int(.95*(len(intervals)-1))] if intervals else None
   report['checks']['actual_rate_'+str(trial['requested_hz'])]=abs(trial['observed_hz']/trial['requested_hz']-1)<.05
 except Exception as e:report['errors'].append(str(e))
 finally:
  if app and app.poll() is None:
   try:request('quit');app.wait(timeout=8)
   except Exception:app.terminate();app.wait(timeout=8)
report['passed']=not report['errors'] and all(report['checks'].values());a.output.write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
