#!/usr/bin/env python3
"""Own one isolated phone demonstration and restore the installed Pip afterward.

Stop the installed app before invoking this helper. The app's shared foreground
lock also rejects accidental concurrent launches from its desktop icon.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--warmup',type=float,default=90)
    parser.add_argument('--motor-only',action='store_true')
    args=parser.parse_args();normal=Path.home()/'.local/share/pip-companion'
    production=Path.home()/'.local/state/pip-phone/character/state.json'
    before=production.read_bytes();saved=json.loads(before)
    app=None;result={'passed':False,'checks':{},'errors':[]}
    with tempfile.TemporaryDirectory(prefix='pip-interaction-state-') as state, tempfile.TemporaryFile() as log:
        try:
            app=subprocess.Popen(['python3',str(args.root/'phone-app.py'),'--root',str(args.root),'--state-dir',state],stdout=log,stderr=subprocess.STDOUT)
            deadline=time.monotonic()+12
            while not (Path(state)/'runtime.json').exists():
                if app.poll() is not None:raise RuntimeError('Isolated supervisor failed to start')
                if time.monotonic()>deadline:raise TimeoutError('Isolated supervisor discovery timed out')
                time.sleep(.1)
            # Repeated launches, including different character folders, must not
            # create another native window or mutate the alternate character.
            alternate=Path(state)/'rejected-second-character'
            second=subprocess.run(['python3',str(args.root/'phone-app.py'),'--root',str(args.root),'--state-dir',str(alternate)],capture_output=True,text=True,timeout=5)
            singleton=second.returncode==0 and 'already running' in second.stdout and not alternate.exists()
            test=Path(__file__).with_name('test-haptics-phone.py') if args.motor_only else args.root/'test-interactions-phone.py'
            command=['python3',str(test),'--state',state,'--output',str(args.output)]
            if not args.motor_only:command+=['--warmup',str(args.warmup)]
            subprocess.run(command,check=True)
            result=json.loads(args.output.read_text());result['checks']['single_foreground_instance']=singleton
        except Exception as error:
            if args.output.exists():result=json.loads(args.output.read_text())
            result.setdefault('errors',[]).append(str(error))
        finally:
            if app and app.poll() is None:
                app.terminate()
                try:app.wait(timeout=12)
                except subprocess.TimeoutExpired:app.kill();app.wait()
            log.seek(0)
            if result.get('errors'):result['supervisor_log_tail']=log.read().decode(errors='replace')[-8000:]
            result['checks']['production_character_byte_identical']=production.read_bytes()==before
            result['preserved_character']={'id':saved['id'],'counts':saved['counts'],'sha256':hashlib.sha256(before).hexdigest()}
    result['checks']['isolated_state_removed']=not Path(state).exists()
    # No recording is requested on restoration. The installed app starts with
    # its ordinary idle face and closed microphone/camera.
    with open('/tmp/pip-phone-app.log','ab') as normal_log:
        restored=subprocess.Popen(['python3',str(normal/'phone-app.py'),'--root',str(normal)],stdin=subprocess.DEVNULL,stdout=normal_log,stderr=subprocess.STDOUT,start_new_session=True)
    time.sleep(1)
    result['checks']['normal_supervisor_restored']=restored.poll() is None
    result['passed']=not result.get('errors') and all(result['checks'].values())
    args.output.write_text(json.dumps(result,indent=2))
    print(json.dumps({'passed':result['passed'],'errors':result.get('errors'),'restored_pid':restored.pid}),flush=True)


if __name__=='__main__':main()
