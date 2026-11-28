#!/usr/bin/env python3
"""Isolated cadence envelope proof using real native controls and HFD trace."""
import argparse,hashlib,json,os,re,socket,subprocess,tempfile,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--trace',type=Path,required=True);a=p.parse_args()
root=Path.home()/'.local/share/pip-motor-lab';prod=Path.home()/'.local/state/pip-phone';runtime=Path('/run/user')/str(os.getuid());seq=0;app=None
report={'isolated':True,'checks':{},'errors':[]}
def request(command,**values):
 global seq
 seq+=1;c=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);path=runtime/('cadence-proof-'+str(seq));c.bind(str(path));c.settimeout(2)
 try:c.sendto(json.dumps(dict(command=command,**values)).encode(),str(runtime/'pip-motor-lab.sock'));return json.loads(c.recv(65536))
 finally:c.close();path.unlink(missing_ok=True)
def wait(fn,seconds=12):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  try:
   value=fn()
   if value:return value
  except (OSError,ValueError,KeyError):pass
  if app and app.poll() is not None:raise RuntimeError('Lab exited')
  time.sleep(.02)
 raise TimeoutError('Cadence proof timed out')
def preserved():
 char=json.loads((prod/'character/state.json').read_text());return {k:char[k] for k in ['id','counts','preferences']}
remembered=preserved();prefs={str(f):hashlib.sha256(f.read_bytes()).hexdigest() if f.exists() else None for f in [prod/'purr-profile.json',prod/'feedback.json']}
with tempfile.TemporaryDirectory(prefix='pip-cadence-proof-') as directory:
 state=Path(directory);target=state/'private/profile.json'
 # Old lab values migrate in the isolated lab without altering production.
 old={'version':1,'rate_hz':16.5,'peak_ms':3,'depth':.77,'breath_ms':3600,'pauses':True,'pause_ms':120,'variation':.05}
 (state/'purr-profile.json').write_text(json.dumps({'version':1,'tab':'breathing','profile':old}))
 try:
  app=subprocess.Popen(['python3',str(root/'motor-lab.py'),'--state-dir',str(state),'--profile-target',str(target)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  first=wait(lambda:request('status') if (state/'runtime.json').exists() and request('status')['foreground'] else None)
  report['checks']['old_lab_profile_migrates_without_losing_values']=first['profile']==dict(old,version=2)
  report['checks']['silent_on_launch']=first['api_starts']==0
  request('profile',profile={'rate_hz':25,'peak_ms':9,'depth':1,'breath_ms':4000,'variation':0,'pauses':False})
  start=time.time();request('press');time.sleep(.04);early=request('status');report['checks']['full_depth_starts_promptly']=early['api_starts']>0
  time.sleep(8.05);end=time.time();report['envelope_trial']={'start':start,'end':end,'status':request('status')};request('stop')
  # Same hold and independent second-finger tuning, followed by release.
  request('touch',phase='press',id=1,target='hold-pad');time.sleep(.2)
  request('touch',phase='press',id=2,target='purr-rate-slider',fraction=.3);request('touch',phase='move',id=2,target='purr-rate-slider',fraction=.5)
  report['checks']['two_finger_adjustment']=request('status')['holding'];request('touch',phase='release',id=1,target='hold-pad')
  wait(lambda:not request('status')['purr']['engaged'] and not request('status')['running'],.4)
  report['checks']['independent_release']=not request('status')['holding'];request('touch',phase='release',id=2,target='purr-rate-slider')
  request('profile',profile={'rate_hz':15,'depth':.67,'pauses':True});request('save_profile')
  saved=json.loads((state/'purr-profile.json').read_text());report['checks']['saves_version_two_profile']=saved['profile']['version']==2
  capture=request('capture');Path('/tmp/pip-cadence-lab.png').write_bytes(Path(capture['path']).read_bytes())
  request('apply_profile');app.wait(timeout=8);report['checks']['private_apply_exact']=json.loads(target.read_text())['profile']==saved['profile']
  calls=[]
  for block in a.trace.read_text().split('method call '):
   stamp=re.search(r'time=(\d+\.\d+)',block);duration=re.search(r'\n\s+int32 (\d+)',block)
   if stamp and duration:calls.append((float(stamp[1]),int(duration[1])))
  actual=[(t-start,d) for t,d in calls if start<t<end];report['actual_calls']=actual
  report['checks']['fixed_nine_ms_real_calls']=bool(actual) and all(d==9 for _,d in actual)
  report['first_service_call_ms']=actual[0][0]*1000 if actual else None
  report['checks']['no_high_depth_start_delay']=bool(actual) and report['first_service_call_ms']<60
  def intervals(lo,hi):
   times=[t for t,d in actual if lo<t<hi];return [1000*(y-x) for x,y in zip(times,times[1:])]
  low=intervals(.2,.9);high=intervals(1.2,2.0);report['trough_intervals_ms']=low;report['peak_intervals_ms']=high
  report['checks']['cadence_tracks_breath_curve']=bool(low) and bool(high) and sum(low)/len(low)>1.6*sum(high)/len(high)
 except Exception as error:report['errors'].append(str(error))
 finally:
  if app and app.poll() is None:
   try:request('quit');app.wait(timeout=8)
   except Exception:app.terminate();app.wait(timeout=8)
report['checks']['character_preserved']=preserved()==remembered
report['checks']['production_profile_and_feedback_untouched']=all((hashlib.sha256(Path(f).read_bytes()).hexdigest() if Path(f).exists() else None)==value for f,value in prefs.items())
report['passed']=not report['errors'] and all(report['checks'].values());a.output.write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
