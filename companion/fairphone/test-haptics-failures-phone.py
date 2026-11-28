#!/usr/bin/env python3
"""Isolated missing-backend/disabled-actuator/foreground-stop fault injection.

Only private copies of QML are altered; actual system feedback preferences are
never changed. Stop normal Pip first. The installed idle app is restored finally.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    production=Path.home()/'.local/state/pip-phone/character/state.json';before=production.read_bytes()
    report={'isolated':True,'injected_failures':True,'checks':{},'errors':[]}
    app=None;serial=0
    try:
        with tempfile.TemporaryDirectory(prefix='pip-feedback-failures-') as directory:
            root=Path(directory)/'app';root.mkdir()
            for source in args.root.iterdir():
                if source.is_file():shutil.copy2(source,root/source.name)
            (root/'assets').symlink_to(args.root/'assets',target_is_directory=True)
            original=(root/'haptics.qml').read_text()
            for case in ('missing_component','disabled_actuator','foreground_loss'):
                state=Path(directory)/case;runtime=None
                if case=='missing_component':(root/'haptics.qml').unlink(missing_ok=True)
                else:(root/'haptics.qml').write_text(original.replace(
                    'property bool systemEnabled: available && rumble.availableActuators[0].enabled',
                    'property bool systemEnabled: false') if case=='disabled_actuator' else original)
                app=subprocess.Popen(['python3',str(root/'phone-app.py'),'--root',str(root),'--state-dir',str(state)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                def request(message):
                    nonlocal serial
                    serial+=1;client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);local=runtime/('feedback-probe-'+str(serial)+'.sock')
                    client.bind(str(local));client.settimeout(2)
                    try:
                        client.sendto(message.encode(),str(runtime/'face.sock'));return json.loads(client.recv(65536))
                    finally:client.close();local.unlink(missing_ok=True)
                try:
                    deadline=time.monotonic()+15
                    while time.monotonic()<deadline:
                        if app.poll() is not None:raise RuntimeError('Supervisor exited during '+case)
                        try:
                            runtime=Path(json.loads((state/'runtime.json').read_text())['runtime']);body=request('status')
                            if body.get('active') and body.get('visible'):break
                        except (OSError,ValueError,KeyError):pass
                        time.sleep(.1)
                    else:raise TimeoutError('Face not ready during '+case)
                    if case!='foreground_loss':
                        result=request('haptics '+json.dumps({'operation':'preview'}))
                        report['checks'][case+'_no_playback']=not result.get('active',False)
                        report['checks'][case+'_reported']=not result.get('available') if case=='missing_component' else result.get('systemEnabled') is False
                        frames=body['metrics']['frames'];time.sleep(.3)
                        report['checks'][case+'_face_survives']=request('status')['metrics']['frames']>frames
                    else:
                        result=request('haptics '+json.dumps({'operation':'preview','pulse_ms':6,'interval_ms':65,'duration_ms':1500}))
                        if not result.get('active'):raise RuntimeError('Foreground haptic preview did not start')
                        environment=dict(os.environ,XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}',DBUS_SESSION_BUS_ADDRESS=f'unix:path=/run/user/{os.getuid()}/bus')
                        started=time.monotonic();launcher=subprocess.Popen(['lomiri-app-launch','lomiri-system-settings'],env=environment,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                        try:
                            while time.monotonic()-started<1:
                                body=request('status')
                                if not body['active'] and not body['haptics']['active']:break
                                time.sleep(.02)
                        finally:
                            if launcher.poll() is None:launcher.terminate()
                            try:launcher.wait(timeout=1)
                            except subprocess.TimeoutExpired:launcher.kill();launcher.wait()
                        report['foreground_stop_seconds']=time.monotonic()-started
                        report['checks']['foreground_loss_stops_haptic']=not body['active'] and not body['haptics']['active'] and report['foreground_stop_seconds']<1
                finally:
                    app.terminate()
                    try:app.wait(timeout=12)
                    except subprocess.TimeoutExpired:app.kill();app.wait()
                    app=None
            report['checks']['production_character_byte_identical']=production.read_bytes()==before
            report['production_sha256']=hashlib.sha256(before).hexdigest()
        report['checks']['isolated_state_removed']=not Path(directory).exists()
    except Exception as error:report['errors'].append(str(error))
    finally:
        if app and app.poll() is None:app.terminate();app.wait(timeout=12)
        with open('/tmp/pip-phone-app.log','ab') as log:
            restored=subprocess.Popen(['python3',str(args.root/'phone-app.py'),'--root',str(args.root)],stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        time.sleep(1);report['checks']['normal_supervisor_restored']=restored.poll() is None
    report['passed']=not report['errors'] and all(report['checks'].values());args.output.write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)


if __name__=='__main__':main()
