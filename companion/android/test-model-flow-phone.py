#!/usr/bin/env python3
"""Public full director/history/UI/speech flow against a controlled HTTP server.

This proves app integration through a temporary test route, not direct LAN
reachability. The child UI test restores original settings. No room audio or
model replies are logged; only known public fixed utterances are accepted.
"""
import argparse,json,shlex,subprocess,threading,tempfile,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
PACKAGE='org.pipcompanion.android.test'
FIRST='Hello Pip. Please greet me in one short sentence.'
FOLLOWUP='What did I just ask you to do?'
GREETING="Hello. It's good to spend a quiet moment together."
ANSWER='You asked me to greet you in one short sentence.'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
 events=[];errors=[];lock=threading.Lock();route=None;server=None;error=None;child=None
 def adb(*args):return subprocess.check_output(['adb','-s',a.serial,*args],stderr=subprocess.STDOUT,timeout=35)
 class Handler(BaseHTTPRequestHandler):
  protocol_version='HTTP/1.1'
  def log_message(self,*args):pass
  def do_POST(self):
   try:
    size=int(self.headers.get('Content-Length','0'));assert 0<size<=48000
    payload=json.loads(self.rfile.read(size));assert payload['model']=='public-flow-model'
    request=json.loads(payload['messages'][1]['content']);current=(request.get('conversation') or {}).get('current')
    schema=payload['response_format']['json_schema']['schema'];allowed=schema['properties']['operation']['enum']
    value=dict(operation='continue' if 'continue' in allowed else 'rest',activity=None,wake_on=['touch'],review_after=None,
      summary='Wait quietly for the fixed public fixture.',actions=[],reply=None,camera=None,web=None,ambient_reply=None)
    kind='ambient';history=0
    if current:
     text=current['text'];recent=request['conversation']['recent'];history=len(recent)
     assert current['visual'] is None and type(current['camera_available']) is bool and current['web_available'] is True
     if text==FIRST:
      assert history==0;answer=GREETING;kind='greeting'
      value['actions']=[dict(expression='content',duration=.5,x=.1,y=0)]
     elif text==FOLLOWUP:
      assert recent==[dict(role='user',content=FIRST),dict(role='assistant',content=GREETING)];answer=ANSWER;kind='followup'
     else:raise AssertionError('Only fixed public turns are permitted')
     reply_schema=schema['properties']['reply']
     if 'anyOf' in reply_schema:
      assert (current['camera_available'] or current['web_available']) and reply_schema['anyOf'][0]=={'type':'null'}
      reply_schema=reply_schema['anyOf'][1]
     assert reply_schema['properties']['turn_id']=={'const':current['turn_id']}
     value['reply']=dict(turn_id=current['turn_id'],text=answer)
    else:assert schema['properties']['reply']=={'type':'null'}
    with lock:events.append(dict(kind=kind,history_messages=history,bytes=size,validated=True))
    if kind=='greeting' and sum(e['kind']=='greeting' for e in events)==1:time.sleep(2.5)
    response=json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(value)))])).encode()
    try:
     self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(response)));self.send_header('Connection','close');self.end_headers();self.wfile.write(response)
    except (BrokenPipeError,ConnectionResetError):pass
   except Exception as e:
    with lock:errors.append(type(e).__name__)
    try:self.send_error(400)
    except OSError:pass
 try:
  server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.daemon_threads=True;port=server.server_address[1];route='tcp:'+str(port)
  assert route not in adb('reverse','--list').decode();adb('reverse',route,route)
  threading.Thread(target=server.serve_forever,daemon=True).start()
  with tempfile.TemporaryDirectory(prefix='pip-model-flow-') as directory:
   config=Path(directory)/'config.json';config.write_text(json.dumps(dict(llm_base_url=f'http://127.0.0.1:{port}/v1',llm_model='public-flow-model',llm_timeout=2)))
   child_report=Path(directory)/'report.json'
   result=subprocess.run(['python3',str(Path(__file__).with_name('test-model-live-phone.py')),'--serial',a.serial,'--config',str(config),'--scope','fixture','--lease-check','--output',str(child_report)],capture_output=True,text=True,timeout=300)
   print(result.stdout,end='',flush=True)
   if child_report.exists():child=json.loads(child_report.read_text())
   assert result.returncode==0,(result.stderr.strip() or (child or {}).get('error'))
  assert not errors,errors
  assert sum(e['kind']=='greeting' for e in events)==2 and sum(e['kind']=='followup' for e in events)==1
  print('PASS fixed server validates actual turn history and ambient silence',flush=True)
 except Exception as e:error=type(e).__name__+': '+str(e)
 finally:
  try:
   if route:adb('reverse','--remove',route)
   if server:server.shutdown();server.server_close()
  except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(dict(passed=error is None,error=error,scope='Controlled fixture integration; direct LAN still requires separate evidence',events=events,server_errors=errors,flow=child),indent=2)+'\n')
 if error:raise SystemExit(error)
if __name__=='__main__':main()
