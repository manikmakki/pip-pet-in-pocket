#!/usr/bin/env python3
"""The real Android model owner against a local fixed public HTTP fixture server.

ADB reverse is a temporary test route only. The live app's connection settings,
character and permissions are preserved. No microphone or speaker is opened.
"""
import argparse,copy,hashlib,json,shlex,subprocess,sys,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from llm import DIRECTOR_PROMPT,DECISION_SCHEMA
PACKAGE='org.pipcompanion.android.test';COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 checks=[];events=[];errors=[];lock=threading.Lock();proof=None;error=None;reverse=None;server=None;original=None;connection=None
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
 def reply(turn,text='Hello from the public fixture.'):
  return dict(operation='rest',activity=None,wake_on=['touch'],review_after=None,summary='Acknowledge the public fixture.',actions=[],reply=dict(turn_id=turn,text=text),camera=None,web=None,ambient_reply=None)
 def envelope(value,finish='stop'):return json.dumps(dict(choices=[dict(finish_reason=finish,message=dict(content=json.dumps(value,ensure_ascii=True)))]),ensure_ascii=True).encode()
 class Handler(BaseHTTPRequestHandler):
  protocol_version='HTTP/1.1'
  def log_message(self,*args):pass
  def send(self,data,status=200,location=None):
   try:
    self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.send_header('Connection','close')
    if location:self.send_header('Location',location)
    self.end_headers();self.wfile.write(data)
   except (BrokenPipeError,ConnectionResetError):pass
  def do_POST(self):
   name=self.path.split('/')[1];length=int(self.headers.get('Content-Length','0'));raw=self.rfile.read(min(length,48001))
   try:
    assert 0<length<=48000 and len(raw)==length
    value=json.loads(raw);assert set(value)=={'model','messages','temperature','max_tokens','response_format','chat_template_kwargs'}
    assert value['model']=='fixture-model' and value['temperature']==.45 and value['max_tokens']==768 and value['chat_template_kwargs']=={'enable_thinking':False}
    assert self.headers.get('Content-Type')=='application/json' and self.headers.get('Accept-Encoding')=='identity'
    assert value['messages'][0]=={'role':'system','content':DIRECTOR_PROMPT}
    request=json.loads(value['messages'][1]['content']);turn=request['conversation']['current']['turn_id'];assert turn=='public-wire-'+name
    assert request['character']=={'name':'Public fixture Pip'} and request['conversation']['current']['text']=='Hello Pip 🌙'
    schema=copy.deepcopy(DECISION_SCHEMA);schema['properties']['operation']['enum']=['finish','rest','start']
    schema['properties']['reply']=schema['properties']['reply']['anyOf'][1];schema['properties']['reply']['properties']['turn_id']={'const':turn}
    assert value['response_format']=={'type':'json_schema','json_schema':{'name':'pip_decision','strict':True,'schema':schema}}
    with lock:events.append(dict(case=name,method='POST',bytes=len(raw),payload_valid=True))
   except Exception as e:
    with lock:errors.append(dict(case=name,error=type(e).__name__))
    self.send(b'{}',400);return
   chosen=reply(turn)
   if name=='unicode':chosen=reply(turn,'Hello 🌙')
   if name=='wrong_turn':chosen['reply']['turn_id']='obsolete-turn'
   if name=='ambient':chosen['ambient_reply']={'episode_id':'episode','text':'Disallowed English'}
   if name in ['camera','web']:
    chosen['reply']=None
    if name=='camera':chosen['camera']='open'
    else:chosen['web']={'query':'not available'}
   if name=='oversize':self.send(b' '*65537);return
   if name=='bad_utf8':self.send(b'\xff\xfe');return
   if name=='malformed':self.send(b"{'choices': []}");return
   if name=='long_content':self.send(json.dumps({'choices':[{'finish_reason':'stop','message':{'content':' '*12001}}]}).encode());return
   if name=='incomplete':self.send(envelope(chosen,'length'));return
   if name=='timeout':time.sleep(.7)
   if name in ['cancel','lease']:time.sleep(1.5)
   if name=='redirect':self.send(b'',301,'/final?turn='+turn);return
   if name=='post307':self.send(b'',307,'/must-not-repost');return
   if name=='redirect_loop':self.send(b'',302,'/loop');return
   self.send(envelope(chosen))
  def do_GET(self):
   with lock:events.append(dict(case=self.path.split('?')[0],method='GET'))
   if self.path.startswith('/final?turn='):self.send(envelope(reply(self.path.split('=',1)[1])));return
   if self.path=='/loop':self.send(b'',302,'/loop');return
   self.send(b'{}',400)
 try:
  apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk';apk_hash=hashlib.sha256(apk.read_bytes()).hexdigest()
  installed=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:');assert shell('sha256sum',installed).decode().split()[0]==apk_hash
  record('installed build fingerprint verified')
  original=shell('run-as',PACKAGE,'cat','files/preferences.json')
  connection=shell('run-as',PACKAGE,'cat','files/model-connection.json',allow_failure=True)
  if connection:assert not json.loads(connection)['base_url'],'Fixture proof requires connection off'
  server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.daemon_threads=True;port=server.server_address[1]
  assert 'tcp:'+str(port) not in adb('reverse','--list').decode();reverse='tcp:'+str(port)
  adb('reverse',reverse,reverse);threading.Thread(target=server.serve_forever,daemon=True).start()
  shell('run-as',PACKAGE,'mkdir','-p','cache/model-fixtures')
  fixture=json.dumps({'base':f'http://127.0.0.1:{port}'}).encode()
  adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > cache/model-fixtures/connection.json'),data=fixture)
  shell('input','keyevent','224');shell('wm','dismiss-keyguard');old=state();identity=old['character']['context']['identity']
  shell('am','force-stop',PACKAGE);shell('am','start','-W','-n',COMPONENT,'--ez','pip_test_model_http','true')
  def ready():
   s=state();return s if s['foreground'] and s['body_generation']!=old['body_generation'] and s.get('director',{}).get('ready') else None
  first=wait(ready,'foreground app and shared director owner ready');pid=first['speech']['main_pid']
  proof=wait(lambda:read('files/model-http-report.json'),'shared HTTP owner completes fixed response matrix',50)
  assert proof['passed'],proof['error'];assert len(proof['tests'])==17 and all(t['passed'] for t in proof['tests']);record('17 valid bounds authority timeout redirect and cancellation cases pass')
  assert not errors,errors;record('every posted payload matches unchanged Fairphone prompt schema and request parameters')
  assert sum(e.get('method')=='POST' and e.get('case')=='post307' for e in events)==1 and not any(e.get('case')=='/must-not-repost' for e in events)
  record('307 cannot replay a model POST')
  assert any(e.get('case')=='/final' and e['method']=='GET' for e in events);record('legacy 301 behavior follows as GET without resending dialogue')
  tests={v['name']:v for v in proof['tests']};assert tests['lease']['latency_ms']<1600 and tests['cancel']['latency_ms']<1600
  record('explicit cancel and missing foreground lease stop the active exchange promptly')
  after=state();assert after['speech']['main_pid']==pid and after['frames']>first['frames']+50
  record('the same native face keeps drawing during network waits and malformed responses')
  assert after['conversation']['state']=='idle' and not after['audio'].get('speech_playing') and not after['speech']['bound']
  assert not after['vision']['requested'] and not after['audio']['acoustic'].get('active') and not after['audio']['acoustic'].get('voice_active')
  record('HTTP fixture results have no microphone camera speaker or speech-worker authority')
  assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and after['character']['context']['identity']==identity
  record('identity and saved body preferences remain unchanged')
 except Exception as e:error=type(e).__name__+': '+str(e)
 finally:
  try:
   shell('run-as',PACKAGE,'rm','-f','cache/model-fixtures/connection.json','files/model-http-report.json')
   if reverse:adb('reverse','--remove',reverse)
   if server:server.shutdown();server.server_close()
   if original is not None:assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original
   if connection is not None:assert shell('run-as',PACKAGE,'cat','files/model-connection.json',allow_failure=True)==connection
   record('fixture route removed and original connection settings retained')
  except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
  report=dict(passed=error is None,error=error,checks=checks,proof=proof,server_events=events,server_errors=errors,apk_sha256=locals().get('apk_hash'))
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+'\n')
 if error:raise SystemExit(error)
if __name__=='__main__':main()
