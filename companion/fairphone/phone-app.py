#!/usr/bin/env python3
"""Supervise Pip's foreground body, asynchronous mind, and local push-to-talk."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import time


def acquire_instance_lock(runtime_dir, state_dir, root):
    """One foreground Pip per user, including isolated demonstrations.

    Keep the file: unlinking a flock file lets another process lock a different
    inode. Stale metadata is harmless; only a held lock denotes a live owner.
    """
    runtime_dir=Path(runtime_dir)
    descriptor=os.open(runtime_dir/'pip-companion.lock',os.O_CREAT|os.O_RDWR|os.O_CLOEXEC,0o600)
    lock=os.fdopen(descriptor,'r+')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        return None
    lock.seek(0);lock.truncate()
    json.dump({'pid':os.getpid(),'root':str(root),'state_dir':str(state_dir),'started_at':time.time()},lock)
    lock.flush()
    return lock


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parent)
    parser.add_argument('--config',type=Path)
    parser.add_argument('--state-dir',type=Path,default=Path.home()/'.local/state/pip-phone')
    parser.add_argument('--duration',type=float,default=0)
    args=parser.parse_args();root=args.root.resolve()
    config=json.loads((args.config or root/'config.json').read_text())
    director=config.get('director','llm')
    if director not in ('llm','scripted','none'):raise ValueError('Invalid director setting')
    instance_lock=acquire_instance_lock(Path(f'/run/user/{os.getuid()}'),args.state_dir.resolve(),root)
    if instance_lock is None:
        print('Pip is already running. Close the existing Pip before starting another session.',flush=True)
        return
    args.state_dir.mkdir(parents=True,exist_ok=True);os.chmod(args.state_dir,0o700)
    lock=open(args.state_dir/'app.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    environment=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',
        XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}',
        DBUS_SESSION_BUS_ADDRESS=f'unix:path=/run/user/{os.getuid()}/bus',
        QT_QPA_PLATFORM='ubuntumirclient',MIR_SOCKET=f'/run/user/{os.getuid()}/mir_socket')
    running=True
    def stop(*_):
        nonlocal running
        running=False
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    processes={}
    desktop=Path.home()/'.local/share/applications/pip-companion.desktop'
    if not desktop.exists():raise RuntimeError('Install the user launcher before starting Pip')
    with tempfile.TemporaryDirectory(prefix='pip-live-',dir=environment['XDG_RUNTIME_DIR']) as directory:
        session=Path(directory)
        # A small runtime discovery file supports local inspection, not recorded audio.
        discovery=args.state_dir/'runtime.json'
        discovery.write_text(json.dumps({'runtime':directory,'pid':os.getpid(),'started_at':time.time()}))
        os.chmod(discovery,0o600)
        logs={name:bytearray() for name in ('mind','face','voice','vision')}
        client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
        client.bind(str(session/'supervisor.sock'));client.settimeout(.4)
        def command(peer,value):
            payload=value.encode() if isinstance(value,str) else json.dumps(value).encode()
            try:
                client.sendto(payload,str(session/(peer+'.sock')))
                return json.loads(client.recv(65536))
            except (OSError,ValueError):return {'ok':False}
        def launch(name,arguments):
            processes[name]=subprocess.Popen([str(root/'pip-guard'),*arguments],env=environment,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            os.set_blocking(processes[name].stdout.fileno(),False)
        def drain_logs():
            for name,process in processes.items():
                while True:
                    try:block=os.read(process.stdout.fileno(),4096)
                    except BlockingIOError:break
                    if not block:break
                    logs[name].extend(block)
                    if len(logs[name])>24000:del logs[name][:-24000]
        try:
            launch('mind',['python3',str(root/'mind.py'),'--profile',str(root/'personality.json'),
                '--state-dir',str(args.state_dir/'character'),'--socket',str(session/'mind.sock'),
                '--body-socket',str(session/'face.sock'),'--director',director,'--conversation',
                '--llm-base-url',config['llm_base_url'],'--llm-model',config['llm_model'],
                '--llm-timeout',str(config.get('llm_timeout',20)),
                '--environment-state',str(args.state_dir/'calibration.json'),
                '--environment-policy',str(root/'environment-policy.json')])
            launch('face',[str(root/'phone-face'),'--runtime='+directory,'--duration=0','--voice',
                           '--settings='+str(args.state_dir/'feedback.json'),'--desktop_file_hint='+str(desktop)])
            deadline=time.monotonic()+10
            while time.monotonic()<deadline and running:
                if processes['face'].poll() is not None:raise RuntimeError('Face did not start')
                if (session/'face.sock').exists() and (session/'mind.sock').exists() and command('face','status').get('ok'):break
                time.sleep(.05)
            else:raise RuntimeError('Face or mind did not become ready')
            launch('voice',['python3',str(root/'voice.py'),'--runtime',directory,'--assets',str(root/'assets')])
            launch('vision',['python3',str(root/'vision.py'),'--runtime',directory,'--assets',str(root/'assets')])
            command('face','sensors on')
            started=time.monotonic();next_status=0;last_children=None;voice_failed=False;vision_failed=False
            while running and (not args.duration or time.monotonic()-started<args.duration):
                drain_logs()
                if processes['face'].poll() is not None:break
                if processes['voice'].poll() is not None and not voice_failed:
                    voice_failed=True
                    command('face','camera '+json.dumps({'operation':'stop'}))
                    command('mind',{'command':'session_close'})
                    command('face','voice_state '+json.dumps({'state':'disabled','message':'Tap and pet still work'}))
                    command('face','acoustic_state '+json.dumps({'active':False,'available':False,'reason':'Sound awareness is unavailable'}))
                if processes['vision'].poll() is not None and not vision_failed:
                    vision_failed=True
                    command('face','vision_state '+json.dumps({'available':False,'reason':'Local vision worker stopped'}))
                    command('face','visual_attention '+json.dumps({'active':False,'at':time.monotonic()}))
                if time.monotonic()>=next_status:
                    next_status=time.monotonic()+5
                    metadata={'pid':os.getpid(),'runtime':directory,
                        'children':{name:process.poll() for name,process in processes.items()},
                        'updated_at':time.time()}
                    if metadata['children']!=last_children:
                        discovery.write_text(json.dumps(metadata));last_children=metadata['children']
                time.sleep(.1)
        finally:
            command('voice',{'command':'stop'})
            command('vision',{'command':'stop'})
            command('mind',{'command':'stop'})
            command('face','stop')
            for process in processes.values():
                try:process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    try:process.wait(timeout=3)
                    except subprocess.TimeoutExpired:process.kill();process.wait()
            # Retain bounded diagnostic tails. Voice transcripts/audio are not logged.
            drain_logs()
            diagnostic={name:{'returncode':process.poll(),'log_tail':logs[name].decode(errors='replace')[-8000:]}
                        for name,process in processes.items()}
            (args.state_dir/'last-session.json').write_text(json.dumps(diagnostic,indent=2))
            os.chmod(args.state_dir/'last-session.json',0o600)
            for process in processes.values():process.stdout.close()
            client.close();discovery.unlink(missing_ok=True)
    lock.close()
    instance_lock.close()


if __name__=='__main__':main()
