#!/usr/bin/env python3
"""Bounded public synthetic JPEGs through the app's actual model HTTP owner.

No camera or room audio is used. A temporary ADB test route is removed; no
physical image or arbitrary file is read. Settings and permissions are retained.
"""
import argparse,base64,copy,hashlib,io,json,shlex,subprocess,sys,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from llm import DIRECTOR_PROMPT,DECISION_SCHEMA
PACKAGE='org.pipcompanion.android.test';COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 checks=[];events=[];errors=[];proof=None;error=None;server=None;route=None;original=None;connection=None;lock=threading.Lock();apk_hash=None
 def adb(*parts,data=None,allow_failure=False):
  r=subprocess.run(['adb','-s',a.serial,*parts],input=data,capture_output=True,timeout=35)
  if r.returncode and not allow_failure:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
  return r.stdout
 def shell(*parts,**kwargs):return adb('shell',shlex.join(parts),**kwargs)
 def read(path):return json.loads(shell('run-as',PACKAGE,'cat',path))
 def state():return read('files/body-status.json')
 def permissions():return [l.strip() for l in shell('dumpsys','package',PACKAGE).decode().splitlines() if any(n in l for n in ['android.permission.CAMERA: granted=','android.permission.RECORD_AUDIO: granted='])]
 def record(label):checks.append(label);print('PASS',label,flush=True)
 def wait(fn,label,seconds=35):
  end=time.monotonic()+seconds
  while time.monotonic()<end:
   try:
    v=fn()
    if v:record(label);return v
   except (RuntimeError,ValueError,KeyError):pass
   time.sleep(.15)
  raise AssertionError(label+': timed out')
 class Handler(BaseHTTPRequestHandler):
  protocol_version='HTTP/1.1'
  def log_message(self,*args):pass
  def do_POST(self):
   name=self.path.split('/')[1]
   try:
    assert name in ['fresh','cached','large','slow','cancel','lease'],'Invalid image authority reached the wire'
    size=int(self.headers['Content-Length']);assert 0<size<=1024*1024
    payload=json.loads(self.rfile.read(size));assert payload['model']=='fixture-model'
    assert payload['messages'][0]==dict(role='system',content=DIRECTOR_PROMPT)
    parts=payload['messages'][1]['content'];assert len(parts)==2 and parts[0]['type']=='text' and parts[1]['type']=='image_url'
    request=json.loads(parts[0]['text']);conv=request['conversation'];current=conv['current'];turn='public-image-'+name
    assert current['turn_id']==turn and current['text']=='What is in this public test image?' and conv['session_id']=='public-image-session'
    assert current['visual']==dict(session_id='public-image-session',camera_generation=1,frame_id='public-frame',facing='rear',captured_at=123.0,fresh=name!='cached')
    url=parts[1]['image_url']['url'];assert url.startswith('data:image/jpeg;base64,')
    raw=base64.b64decode(url.split(',',1)[1],validate=True);assert 0<len(raw)<=512*1024 and raw.startswith(b'\xff\xd8\xff')
    with Image.open(io.BytesIO(raw)) as image:
     assert image.format=='JPEG' and max(image.size)<=1024
     if name=='large':assert size>48000 and min(image.size)>=500
     else:
      assert image.size==(64,48);gray=image.convert('L');assert gray.getpixel((32,8))<70 and gray.getpixel((32,40))>180
    schema=copy.deepcopy(DECISION_SCHEMA);schema['properties']['operation']['enum']=['finish','rest','start']
    schema['properties']['reply']=schema['properties']['reply']['anyOf'][1];schema['properties']['reply']['properties']['turn_id']={'const':turn}
    assert payload['response_format']==dict(type='json_schema',json_schema=dict(name='pip_decision',strict=True,schema=schema))
    assert payload['temperature']==.45 and payload['max_tokens']==768 and payload['chat_template_kwargs']==dict(enable_thinking=False)
    with lock:events.append(dict(case=name,request_bytes=size,jpeg_bytes=len(raw),valid=True))
    if name in ['cancel','lease']:time.sleep(1.5)
    if name=='slow':time.sleep(1.2)
    decision=dict(operation='rest',activity=None,wake_on=['touch'],review_after=None,summary='Describe the public fixture.',actions=[],reply=dict(turn_id=turn,text='Public image accepted.'),camera=None,web=None,ambient_reply=None)
    encoded=json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(decision)))])).encode()
    try:
     self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(encoded)));self.send_header('Connection','close');self.end_headers();self.wfile.write(encoded)
    except (BrokenPipeError,ConnectionResetError):pass
   except Exception as e:
    with lock:errors.append(dict(case=name,error=type(e).__name__))
    try:self.send_error(400)
    except OSError:pass
 try:
  apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk';apk_hash=hashlib.sha256(apk.read_bytes()).hexdigest()
  installed=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:');assert shell('sha256sum',installed).decode().split()[0]==apk_hash;record('installed build fingerprint verified')
  original=shell('run-as',PACKAGE,'cat','files/preferences.json');connection=shell('run-as',PACKAGE,'cat','files/model-connection.json',allow_failure=True);before=state();identity=before['character']['context']['identity'];perms=permissions()
  assert not before['director']['configured'];assert not before['vision']['requested'];assert not before['audio']['acoustic'].get('active')
  server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.daemon_threads=True;port=server.server_address[1];route='tcp:'+str(port)
  assert route not in adb('reverse','--list').decode();adb('reverse',route,route);threading.Thread(target=server.serve_forever,daemon=True).start()
  shell('run-as',PACKAGE,'mkdir','-p','cache/model-fixtures')
  adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > cache/model-fixtures/connection.json'),data=json.dumps(dict(base=f'http://127.0.0.1:{port}')).encode())
  shell('run-as',PACKAGE,'rm','-f','files/model-image-report.json');shell('input','keyevent','224');shell('wm','dismiss-keyguard')
  shell('am','force-stop',PACKAGE);shell('am','start','-W','-n',COMPONENT,'--ez','pip_test_model_image','true')
  start=wait(lambda:s if (s:=state())['body_generation']!=before['body_generation'] and s['foreground'] else None,'fresh native face remains foreground')
  wait(lambda:s if (s:=state())['director']['transport']['active'] and s['director']['transport']['image_requests']>0 and s['frames']>start['frames']+10 else None,'native face advances while a live image request is pending')
  proof=wait(lambda:read('files/model-image-report.json'),'bounded model image matrix completes',50)
  assert proof['passed'],proof['error'];assert len(proof['tests'])==15 and all(t['passed'] for t in proof['tests']);record('15 fresh cached stale invalid size and cancellation cases pass')
  assert not errors,errors;assert {'fresh','cached','large'}<={v['case'] for v in events};record('wire contains only authorized public JPEGs with exact metadata prompt schema and parameters')
  assert any(v['request_bytes']>48000 for v in events);record('large visual request uses reference one-megabyte bound')
  after=state();assert after['speech']['main_pid']==start['speech']['main_pid'],'Face process changed'
  record('same native face continues drawing during image requests')
  assert not after['vision']['requested'] and not after['speech']['bound'] and not after['audio']['speech_playing'] and after['conversation']['state']=='idle'
  assert not after['audio']['acoustic'].get('active') and not after['audio']['acoustic'].get('voice_active');record('image fixture has no physical camera microphone speaker or speech authority')
  assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and after['character']['context']['identity']==identity and permissions()==perms
  record('identity body preferences and original permissions unchanged')
 except Exception as e:error=type(e).__name__+': '+str(e)
 finally:
  try:
   shell('run-as',PACKAGE,'rm','-f','cache/model-fixtures/connection.json','files/model-image-report.json')
   if route:adb('reverse','--remove',route)
   if server:server.shutdown();server.server_close()
   if original is not None:assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original
   if connection is not None:assert shell('run-as',PACKAGE,'cat','files/model-connection.json',allow_failure=True)==connection
   record('test route removed and original model settings retained')
  except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(dict(passed=error is None,error=error,checks=checks,proof=proof,events=events,server_errors=errors,apk_sha256=apk_hash),indent=2)+'\n')
 if error:raise SystemExit(error)
if __name__=='__main__':main()
