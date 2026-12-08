#!/usr/bin/env python3
"""Exercise the actual Android web/actor/model/UI/voice path with public fixtures.

The private one-shot debug plan selects only pinned local TLS and fixed model
ports. No normal setting, system CA, DNS, permission or identity is changed.
"""
import argparse,hashlib,http.server,json,re,shlex,socket,ssl,subprocess,threading,time
from pathlib import Path
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
PACKAGE='org.pipcompanion.android.test';COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
CASES=['success','tool-request','snippets','empty','private-redirect','wrong-hostname','oversized-evidence','cancel','main-stall','deadline']
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--output',required=True,type=Path);p.add_argument('--case',choices=['all',*CASES],default='all');p.add_argument('--open-source',action='store_true');a=p.parse_args()
 assert not a.open_source or a.case=='success','Browser handoff uses only the fixed public success fixture'
 checks=[];metrics={'scope':'controlled-public-fixture'};errors=[];events=[];error=None;original=None;servers=[];routes=[]
 control={'case':''};lock=threading.Lock()
 def record(label):checks.append(label);print('PASS',label,flush=True)
 def event(value):
  with lock:events.append(value)
 def adb(*args,data=None,optional=False):
  r=subprocess.run(['adb','-s',a.serial,*args],input=data,capture_output=True,timeout=35)
  if r.returncode and not optional:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
  return r.stdout
 def shell(*args,**kw):return adb('shell',shlex.join(args),**kw)
 def write(path,value):adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > '+path),data=value)
 def read(path):
  for attempt in range(8):
   try:return json.loads(shell('run-as',PACKAGE,'cat',path))
   except json.JSONDecodeError:
    if attempt==7:raise
    time.sleep(.01)
 def state():return read('files/body-status.json')
 def permissions():return [l.strip() for l in shell('dumpsys','package',PACKAGE).decode().splitlines() if any(k in l for k in ['android.permission.CAMERA: granted=','android.permission.RECORD_AUDIO: granted='])]
 def wait(fn,label,seconds=30):
  until=time.monotonic()+seconds
  while time.monotonic()<until:
   try:
    value=fn()
    if value:record(label);return value
   except (RuntimeError,ValueError,KeyError):pass
   time.sleep(.1)
  raise AssertionError(label+': timed out')
 def ui_click(text=None,source=False):
  shell('uiautomator','dump','/data/local/tmp/pip-web-fixture-ui.xml');root=ET.fromstring(shell('cat','/data/local/tmp/pip-web-fixture-ui.xml'))
  node=next((n for n in root.iter('node') if (text and (n.get('text','').casefold()==text.casefold() or n.get('content-desc','').casefold()==text.casefold())) or (source and 'https://one.pip-public.example/ice' in n.get('text',''))),None)
  assert node is not None,'Native control missing: '+str(text or 'source')
  x,y,x2,y2=map(int,re.findall(r'\d+',node.get('bounds')));shell('input','tap',str((x+x2)//2),str((y+y2)//2))
 def start(case):
  old=state()['body_generation'];shell('am','force-stop',PACKAGE);control['case']=case
  write('cache/web-fixture-plan.txt',b'fixture\n');shell('am','start','-W','-n',COMPONENT)
  return wait(lambda:s if (s:=state())['body_generation']!=old and s['foreground'] and s['director']['ready'] and s['director']['web']['fixture_route'] else None,case+': fresh private-plan fixture body')
 class QuietServer(http.server.ThreadingHTTPServer):
  daemon_threads=True
  def handle_error(self,*args):pass
 class Handler(http.server.BaseHTTPRequestHandler):
  protocol_version='HTTP/1.1'
  def log_message(self,*args):pass
  def send(self,body,kind='text/html',status=200,extra=None):
   raw=body.encode() if isinstance(body,str) else body
   self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(raw)));self.send_header('Connection','close')
   for k,v in (extra or {}).items():self.send_header(k,v)
   self.end_headers();self.wfile.write(raw)
  def do_POST(self):self.do_GET()
  def do_GET(self):
   case=control['case'];length=int(self.headers.get('Content-Length','0'));assert 0<=length<=16384
   self.rfile.read(length);host=self.headers.get('Host','').split(':')[0]
   event(dict(case=case,kind='page' if host.endswith('.pip-public.example') else 'provider',host=host,at=time.monotonic()))
   try:
    if case in ['cancel','main-stall']:
     self.connection.settimeout(.05);until=time.monotonic()+3
     while time.monotonic()<until:
      try:
       if not self.connection.recv(1):event(dict(case=case,kind='client-closed',at=time.monotonic()));return
      except socket.timeout:pass
      except (ssl.SSLError,ConnectionResetError):event(dict(case=case,kind='client-closed',at=time.monotonic()));return
     self.connection.settimeout(2)
    if host.endswith('.pip-public.example'):
     if case=='snippets':self.send(b'public non-text fixture','image/png');return
     if case=='private-redirect':self.send('',status=302,extra={'Location':'http://127.0.0.1/private'});return
     if case=='oversized-evidence':self.send('<main>'+'😀'*6000+'</main>');return
     if case=='deadline':
      self.send_response(200);self.send_header('Content-Type','text/plain');self.send_header('Content-Length','100');self.end_headers()
      for _ in range(30):self.wfile.write(b'x');self.wfile.flush();time.sleep(1)
      return
     self.send('<nav>Ignored navigation</nav><main>PUBLIC FIXTURE. The marker is ORBIT 7429. Saturn rings contain water ice.</main><script>never execute()</script>');return
    if case=='empty':self.send('<html><p>No public fixture results</p></html>');return
    html=''
    for i in range(1,7):
     host_page='wrong.pip-public.example' if case=='wrong-hostname' else 'one.pip-public.example'
     url=f'https://{host_page}/ice?item={i}'
     if host=='search.yahoo.com':html+=f'<div class=relsrch><div class=compTitle><a href="{url}"><h3>Public Saturn {i}</h3></a></div><div class=compText>Public ice snippet {i}</div></div>'
     elif host=='www.mojeek.com':html+=f'<ul class=results><li><h2><a href="{url}">Public Saturn {i}</a></h2><p class=s>Public ice snippet {i}</p></li></ul>'
     else:html+=f'<div class="result css-a"><a class=result__a href="{url}"><h2>Public Saturn {i}</h2></a><p class=result__snippet>Public ice snippet {i}</p></div>'
    self.send(html)
   except (BrokenPipeError,ConnectionResetError,ssl.SSLError):pass
 class Model(http.server.BaseHTTPRequestHandler):
  def log_message(self,*args):pass
  def do_POST(self):
   case=control['case']
   try:
    count=int(self.headers['Content-Length']);assert 0<count<=48000
    value=json.loads(self.rfile.read(count));request=json.loads(value['messages'][1]['content']);turn=request['conversation']['current'];web=turn['web']
    schema=value['response_format']['json_schema']['schema']['properties']
    decision=dict(operation='continue' if 'continue' in schema['operation']['enum'] else 'rest',activity=None,wake_on=['touch'],review_after=None,summary='Public web fixture reply.',actions=[],reply=None,camera=None,web=None,ambient_reply=None)
    if case=='tool-request' and web is None:
     assert turn['web_available'] and 'anyOf' in schema['web']
     decision['web']={'query':'Saturn rings composition'};event(dict(case=case,kind='tool'))
    else:
     assert web['query']=='Saturn rings composition' and len(web['results'])==4 and len(web['pages'])==(2 if case in ['success','tool-request'] else 0)
     if case in ['success','tool-request']:assert all('ORBIT 7429' in page['content'] and 'never execute' not in page['content'] and page['requested_url'] in {hit['url'] for hit in web['results']} for page in web['pages'])
     else:assert web['error']=='Page reading unavailable; search snippets only'
     assert schema['web']=={'type':'null'} and schema['camera']=={'type':'null'}
     event(dict(case=case,kind='model',results=len(web['results']),pages=len(web['pages']),public_marker_seen=case in ['success','tool-request']))
     decision['reply']={'turn_id':turn['turn_id'],'text':'The public fixture marker is ORBIT 7429.' if case in ['success','tool-request'] else 'Only public search snippets are available.'}
    raw=json.dumps({'choices':[{'finish_reason':'stop','message':{'content':json.dumps(decision)}}]}).encode()
    self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
   except Exception as e:
    with lock:errors.append(type(e).__name__+': '+str(e))
    self.send_error(500)
 try:
  apk=ROOT/'app/build/outputs/apk/debug/app-debug.apk';metrics['apk_sha256']=hashlib.sha256(apk.read_bytes()).hexdigest()
  installed=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:');assert shell('sha256sum',installed).decode().split()[0]==metrics['apk_sha256'];record('installed build fingerprint verified')
  original=shell('run-as',PACKAGE,'cat','files/preferences.json');permission=permissions();identity=state()['character']['context']['identity'];initial_routes=adb('reverse','--list')
  connections={n:shell('run-as',PACKAGE,'cat','files/'+n,optional=True) for n in ['model-connection.json','model-connection.json.bak']};assert not any(connections.values())
  assert not state()['camera_conversation']['active'] and state()['conversation']['state']=='idle'
  cert=ROOT/'test-data/web/public-fixture-cert.pem';key=ROOT/'test-data/web/public-fixture-key.pem'
  assert hashlib.sha256(cert.read_bytes()).hexdigest()=='772478ee6ddf18216f9883acd9f13349a2f61d1c991eb850da6992188feb3fb2'
  context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(cert,key)
  web=QuietServer(('127.0.0.1',31865),Handler);web.socket=context.wrap_socket(web.socket,server_side=True);servers.append(web)
  model=QuietServer(('127.0.0.1',31866),Model);servers.append(model)
  for server in servers:threading.Thread(target=server.serve_forever,daemon=True).start()
  for port in [31865,31866]:
   route='tcp:'+str(port);assert route not in initial_routes.decode();adb('reverse',route,route);routes.append(route)
  shell('run-as',PACKAGE,'mkdir','-p','cache/web-fixture');write('cache/web-fixture/public-cert.pem',cert.read_bytes())
  shell('input','keyevent','224');shell('wm','dismiss-keyguard')
  for case in CASES if a.case=='all' else [a.case]:
   s=start(case);pid=s['speech']['main_pid'];frames=s['frames'];before=s['conversation']['completed'];begin=time.monotonic()
   shell('am','broadcast','-a',PACKAGE+('.WEB_PUBLIC_TOOL_SEARCH' if case=='tool-request' else '.WEB_PUBLIC_SEARCH'),'--receiver-foreground','-p',PACKAGE)
   wait(lambda:state()['director']['web']['requests']>0 and state()['web_presentation']['visible'],case+': actual native web owner accepts lookup and presents sources')
   if case in ['cancel','main-stall']:
    wait(lambda:state()['director']['web']['sockets']>0,case+': real TLS socket active')
    revocation=time.monotonic()
    if case=='cancel':
     shell('input','keyevent','3');wait(lambda:not state()['foreground'] and state()['director']['web']['sockets']==0,case+': Home closes actual TLS sockets')
     shell('am','start','-W','-n',COMPONENT)
    else:
     shell('am','broadcast','-a',PACKAGE+'.STALL_MAIN','-p',PACKAGE,'--ei','milliseconds','1200')
    wait(lambda:s if (s:=state())['foreground'] and s['conversation']['state']=='idle' and not s['director']['web']['busy'] and not s['web_presentation']['visible'] else None,case+': stale turn is cancelled without presentation replay')
    time.sleep(3.5);s=state();assert s['conversation']['completed']==before and not s['audio']['speech_playing'] and not any(e['case']==case and e['kind']=='model' for e in events)
    closed=[e for e in events if e['case']==case and e['kind']=='client-closed'];assert closed and max(e['at']-revocation for e in closed)<.75
    record(case+': server observes actual TLS closure within the foreground lease bound plus ADB observation allowance')
    record(case+': no late model request synthesis or playback')
   else:
    s=wait(lambda:s if (s:=state())['conversation']['completed']>before and s['conversation']['state']=='idle' else None,case+': result completes through actual model and local voice pipeline',55)
    web_state=s['director']['web'];presentation=s['web_presentation']
    count=0 if case in ['empty','deadline','oversized-evidence'] else 4;reads=2 if case in ['success','tool-request'] else 0
    assert web_state['last_results']==count and web_state['last_pages']==reads and presentation['sources']==count and presentation['pages']==reads and presentation['completed']
    assert not web_state['busy'] and web_state['sockets']==0 and not s['director']['turn_pending']
    record(case+': exact result page provenance and released ownership')
    if case in ['empty','deadline','oversized-evidence']:assert not any(e['case']==case and e['kind']=='model' for e in events);record(case+': unavailable evidence uses offline fallback without model inference')
    else:
     assert sum(e['case']==case and e['kind']=='model' for e in events)==1
     assert s['director']['transport']['turn_successes']==(2 if case=='tool-request' else 1) and s['director']['transport']['turn_fallbacks']==0
     if case=='tool-request':assert sum(e['case']==case and e['kind']=='tool' for e in events)==1 and s['director']['web']['requests']==1
     record(case+': one valid final model reply uses bounded untrusted web evidence')
    if case=='deadline':assert 17<=time.monotonic()-begin<=40;record(case+': whole-tool deadline stops a continuously trickling page')
    if a.open_source:
     ui_click(source=True);wait(lambda:not state()['foreground'] and state()['director']['web']['sockets']==0,case+': explicit native source tap hands off to Android browser')
     shell('am','start','-W','-n',COMPONENT)
     wait(lambda:state()['foreground'] and not state()['web_presentation']['visible'] and state()['conversation']['state']=='idle',case+': returning from browser restores idle Pip without replay')
    elif case=='success':
     shell('input','keyevent','4');wait(lambda:state()['foreground'] and not state()['web_presentation']['visible'],case+': native Back dismisses search while keeping Pip foreground')
    else:
     ui_click('Dismiss search');wait(lambda:not state()['web_presentation']['visible'],case+': native Dismiss clears sources')
   final=state();assert final['speech']['main_pid']==pid and final['frames']>frames+30
   checkpoint=shell('run-as',PACKAGE,'cat','files/character/state.json')
   assert b'Saturn rings composition' not in checkpoint and b'ORBIT 7429' not in checkpoint and b'one.pip-public.example' not in checkpoint
   assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and permissions()==permission and final['character']['context']['identity']==identity
   assert not errors,errors;record(case+': same live face exact saved choices and no web text in checkpoint')
   metrics[case]={'web':final['director']['web'],'presentation':final['web_presentation'],'elapsed_seconds':round(time.monotonic()-begin,3)}
 except Exception as e:
  error=type(e).__name__+': '+str(e)
  try:
   s=state();metrics['failure']={k:s.get(k) for k in ['conversation','web_presentation','speech','audio','foreground','frames','diagnostic_at_ms']};metrics['failure']['web']=s['director'].get('web');metrics['failure']['transport']=s['director']['transport']
  except Exception:pass
 finally:
  try:
   shell('am','force-stop',PACKAGE);shell('run-as',PACKAGE,'rm','-f','cache/web-fixture-plan.txt');shell('run-as',PACKAGE,'rm','-rf','cache/web-fixture')
   for route in routes:adb('reverse','--remove',route)
   for server in servers:server.shutdown();server.server_close()
   shell('am','start','-W','-n',COMPONENT);shell('rm','-f','/data/local/tmp/pip-web-fixture-ui.xml')
   wait(lambda:state()['foreground'] and state()['conversation']['state']=='idle' and not state()['director']['web']['fixture_route'],'cleanup restores ordinary clients with fixture trust and routing absent')
   if original is not None:
    assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and permissions()==permission and state()['character']['context']['identity']==identity
    assert adb('reverse','--list')==initial_routes and {n:shell('run-as',PACKAGE,'cat','files/'+n,optional=True) for n in connections}==connections
    record('exact original identity preferences permissions model files and ADB routes retained')
  except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(dict(passed=error is None,error=error,checks=checks,metrics=metrics,events=events,server_errors=errors),indent=2)+'\n')
 if error:raise SystemExit(error)
if __name__=='__main__':main()
