#!/usr/bin/env python3
"""Pause Pip, supervise its focused motor lab, and restore the normal face on exit."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import time


def main():
    root=Path(__file__).resolve().parent
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--state-dir',type=Path,default=Path.home()/'.local/state/pip-motor-lab')
    parser.add_argument('--profile-target',type=Path);args=parser.parse_args();state=args.state_dir.resolve();state.mkdir(parents=True,exist_ok=True);state.chmod(0o700)
    runtime=Path('/run/user')/str(os.getuid())
    own=open(runtime/'pip-motor-lab.lock','a')
    try:fcntl.flock(own,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:print('Motor Lab is already open.');return
    normal=Path.home()/'.local/share/pip-companion'
    global_lock=open(runtime/'pip-companion.lock','r+') if (runtime/'pip-companion.lock').exists() else open(runtime/'pip-companion.lock','w+')
    acquired=False;child=None;running=True;logs=bytearray();restore=False
    def stop(*_):
        nonlocal running
        running=False
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    try:
        discovery=Path.home()/'.local/state/pip-phone/runtime.json'
        if discovery.exists():
            data=json.loads(discovery.read_text());pid=int(data['pid']);proc=Path('/proc')/str(pid)
            try:process_args=(proc/'cmdline').read_bytes().split(b'\0')
            except FileNotFoundError:process_args=[]
            if os.fsencode(normal/'phone-app.py') in process_args and proc.stat().st_uid==os.getuid():
                os.kill(pid,signal.SIGTERM)
                for _ in range(120):
                    try:status=(proc/'stat').read_text().split(') ',1)[1].split()[0]
                    except FileNotFoundError:break
                    if status=='Z':break
                    time.sleep(.1)
                else:raise RuntimeError('Pip has not finished saving; lab not started')
        try:fcntl.flock(global_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise RuntimeError('Another Pip test is running. Close it before opening Motor Lab.')
        acquired=True;restore=(normal/'phone-app.py').exists()
        global_lock.seek(0);global_lock.truncate()
        json.dump({'pid':os.getpid(),'root':str(root),'state_dir':str(state),'kind':'motor_lab','script':str(root/'motor-lab.py')},global_lock);global_lock.flush()
        environment=dict(os.environ,XDG_RUNTIME_DIR=str(runtime),DBUS_SESSION_BUS_ADDRESS='unix:path='+str(runtime/'bus'),
            QT_QPA_PLATFORM='ubuntumirclient',MIR_SOCKET=str(runtime/'mir_socket'),PYTHONDONTWRITEBYTECODE='1')
        target=args.profile_target or (Path.home()/'.local/state/pip-phone/purr-profile.json' if state==(Path.home()/'.local/state/pip-motor-lab').resolve() else None)
        desktop=Path.home()/'.local/share/applications/pip-motor-lab.desktop'
        child=subprocess.Popen([str(root/'pip-guard'),str(root/'pip-motor-lab'),'--settings='+str(state/'settings.json'),
            '--desktop_file_hint='+str(desktop), '--profile-target='+str(target) if target else '--profile-target='],env=environment,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        os.set_blocking(child.stdout.fileno(),False)
        (state/'runtime.json').write_text(json.dumps({'pid':os.getpid(),'native_pid':child.pid,'socket':str(runtime/'pip-motor-lab.sock')}))
        def drain():
            while True:
                try:block=os.read(child.stdout.fileno(),4096)
                except BlockingIOError:break
                if not block:break
                logs.extend(block)
                if len(logs)>16000:del logs[:-16000]
        while running and child.poll() is None:drain();time.sleep(.05)
        if child.poll() is None:
            child.terminate()
            try:child.wait(timeout=3)
            except subprocess.TimeoutExpired:child.kill();child.wait()
        drain();child.stdout.close()
        (state/'last-run.json').write_text(json.dumps({'returncode':child.returncode,'log_tail':logs.decode(errors='replace')},indent=2))
    finally:
        if child and child.poll() is None:child.terminate();child.wait(timeout=3)
        (state/'runtime.json').unlink(missing_ok=True)
        if acquired:fcntl.flock(global_lock,fcntl.LOCK_UN)
        global_lock.close();own.close()
        if restore:
            with open('/tmp/pip-phone-app.log','ab') as output:
                subprocess.Popen(['python3',str(normal/'phone-app.py'),'--root',str(normal)],stdin=subprocess.DEVNULL,
                    stdout=output,stderr=subprocess.STDOUT,start_new_session=True)


if __name__=='__main__':main()
