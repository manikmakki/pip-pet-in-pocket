#!/usr/bin/env python3
"""Install, launch, inspect, talk to, or stop the user-owned Pip phone app via ADB."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import tarfile
import tempfile


APP='/home/phablet/.local/share/pip-companion'
STATE='/home/phablet/.local/state/pip-phone'
DESKTOP='/home/phablet/.local/share/applications/pip-companion.desktop'


def stop_code():
    """Stop the verified foreground owner, even when it uses isolated state."""
    return '''import json,os,signal,time
from pathlib import Path
owners=[]
for file,default_root in [(Path('/run/user')/str(os.getuid())/'pip-companion.lock',None),
                          (Path(%r)/'runtime.json',%r)]:
 try:
  data=json.loads(file.read_text());root=data.get('root',default_root)
  if root is not None:owners.append((int(data['pid']),Path(root).resolve()))
 except (OSError,ValueError,KeyError,TypeError):pass
for pid,root in dict(owners).items():
 proc=Path('/proc')/str(pid)
 try:
  arguments=(proc/'cmdline').read_bytes().split(b'\\0')
  if proc.stat().st_uid!=os.getuid() or os.fsencode(root/'phone-app.py') not in arguments:continue
  identity=(proc/'stat').read_text().split(') ',1)[1].split()[19]
  os.kill(pid,signal.SIGTERM)
 except (FileNotFoundError,ProcessLookupError):continue
 for _ in range(120):
  try:fields=(proc/'stat').read_text().split(') ',1)[1].split()
  except FileNotFoundError:break
  if fields[0]=='Z' or fields[19]!=identity:break
  time.sleep(.1)
 else:raise RuntimeError('Existing Pip has not stopped; runtime left unchanged')
print(json.dumps({'stopped':True}))
''' % (STATE,APP)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial')
    sub=parser.add_subparsers(dest='command',required=True)
    install=sub.add_parser('install');install.add_argument('--runtime',type=Path,default=Path('/tmp/pip-foundation-app'))
    sub.add_parser('start');sub.add_parser('stop');sub.add_parser('status')
    text=sub.add_parser('text');text.add_argument('text')
    args=parser.parse_args();adb=['adb']+(['-s',args.serial] if args.serial else [])
    def shell(command,**kwargs):return subprocess.run([*adb,'shell','-T',command],check=True,**kwargs)
    if args.command=='install':
        if not (args.runtime/'phone-app.py').exists():raise SystemExit('Prepare the runtime first')
        shell(shlex.join(['python3','-c',stop_code()]))
        # Application data lives elsewhere and survives replacement of runtime files.
        with tempfile.TemporaryDirectory(prefix='pip-install-') as directory:
            archive=Path(directory)/'runtime.tar'
            with tarfile.open(archive,'w') as output:
                for entry in args.runtime.iterdir():
                    if entry.name!='fixture.wav':output.add(entry,arcname=entry.name)
            shell('mkdir -p /home/phablet/.local/share/applications')
            stage=shell('mktemp -d /home/phablet/.local/share/pip-companion-stage-XXXXXX',capture_output=True,text=True).stdout.strip()
            if not stage.startswith('/home/phablet/.local/share/pip-companion-stage-') or any(c.isspace() for c in stage):
                raise RuntimeError('Unexpected application staging path')
            try:
                subprocess.run([*adb,'push',str(archive),stage+'/runtime.tar'],check=True)
                shell(f'tar -xf {stage}/runtime.tar -C {stage} && rm {stage}/runtime.tar && chmod 700 {stage}/phone-face {stage}/pip-guard')
                # Keep one runtime backup; saved character data is outside both directories.
                shell(f'rm -rf {APP}.previous; if test -d {APP}; then mv {APP} {APP}.previous; fi; mv {stage} {APP}')
            finally:shell('if test -d '+shlex.quote(stage)+'; then rm -rf '+shlex.quote(stage)+'; fi')
            launcher=Path(directory)/'pip-companion.desktop'
            launcher.write_text('[Desktop Entry]\nName=Pip\nComment=A quiet expressive companion\nType=Application\n'
                f'Exec=python3 {APP}/phone-app.py --root {APP}\nIcon={APP}/pip.svg\nTerminal=false\n'
                'X-Ubuntu-Touch=true\nX-Ubuntu-Supported-Orientations=portrait\n')
            subprocess.run([*adb,'push',str(launcher),DESKTOP],check=True)
        print('Pip runtime installed in the user directory; character data preserved.')
        return
    if args.command=='stop':
        shell(shlex.join(['python3','-c',stop_code()]));return
    if args.command=='start':
        command=f'nohup python3 {APP}/phone-app.py --root {APP} > /tmp/pip-phone-app.log 2>&1 < /dev/null &'
        shell(command);return
    # A small script runs on the device. No model output is interpreted as code.
    code='''import json,os,socket,sys,time
from pathlib import Path
state=Path(%r)
file=state/'runtime.json'
if not file.exists():
 print(json.dumps({'running':False}));raise SystemExit(0)
meta=json.loads(file.read_text());runtime=Path(meta['runtime'])
proc=Path('/proc')/str(meta['pid'])
try:arguments=(proc/'cmdline').read_bytes()
except OSError:arguments=b''
if b'/.local/share/pip-companion/phone-app.py' not in arguments:
 print(json.dumps({'running':False,'stale_discovery':True}));raise SystemExit(0)
command=%r
if command=='stop':
 import signal
 os.kill(meta['pid'],signal.SIGTERM);print(json.dumps({'stopping':True}));raise SystemExit(0)
def request(peer,value):
 client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
 local=runtime/('inspect-'+str(os.getpid())+'-'+peer+'.sock');client.bind(str(local));client.settimeout(2)
 try:
  client.sendto((value.encode() if isinstance(value,str) else json.dumps(value).encode()),str(runtime/(peer+'.sock')))
  return json.loads(client.recv(65536))
 except (OSError,ValueError):return {'ok':False,'error':'Service unavailable'}
 finally:client.close();local.unlink(missing_ok=True)
if command=='text':print(json.dumps(request('voice',{'command':'text','text':%r})))
else:print(json.dumps({'running':True,'body':request('face','status'),'mind':request('mind',{'command':'status'}),'voice':request('voice',{'command':'status'})},indent=2))
'''%(STATE,args.command,getattr(args,'text',''))
    shell(shlex.join(['python3','-c',code]))


if __name__=='__main__':main()
