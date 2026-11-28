#!/usr/bin/env python3
"""Exercise the real supervisor's camera cancellation and offline recovery."""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import time


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();report={'isolated':True,'checks':{},'errors':[]};app=None
    with tempfile.TemporaryDirectory(prefix='pip-camera-recovery-') as directory:
        state=Path(directory);config=state/'config.json';configuration=json.loads((args.root/'config.json').read_text())
        serial=0
        def launch():
            nonlocal app
            config.write_text(json.dumps(configuration))
            app=subprocess.Popen(['python3',str(args.root/'phone-app.py'),'--root',str(args.root),
                '--state-dir',directory,'--config',str(config)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def stop():
            if app and app.poll() is None:
                app.terminate()
                try:app.wait(timeout=10)
                except subprocess.TimeoutExpired:app.kill();app.wait()
        def request(peer,message):
            nonlocal serial
            meta=json.loads((state/'runtime.json').read_text());runtime=Path(meta['runtime']);serial+=1
            client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);local=runtime/('recovery-'+str(serial)+'.sock');client.bind(str(local));client.settimeout(1)
            try:
                client.sendto((message.encode() if isinstance(message,str) else json.dumps(message).encode()),str(runtime/(peer+'.sock')))
                result=json.loads(client.recv(65536))
                if not result.get('ok'):raise RuntimeError(str(result))
                return result
            finally:client.close();local.unlink(missing_ok=True)
        def wait(predicate,seconds=45):
            deadline=time.monotonic()+seconds
            while time.monotonic()<deadline:
                try:
                    if predicate():return
                except (OSError,ValueError,KeyError):pass
                if app.poll() is not None:raise RuntimeError('Supervisor exited')
                time.sleep(.1)
            raise TimeoutError('Recovery condition timed out')
        def ready():
            wait(lambda:(state/'runtime.json').exists(),10)
            wait(lambda:request('voice',{'command':'status'})['recognizer_ready'],30)
            wait(lambda:request('face','status')['active'],10)
        try:
            launch();ready()
            identity=request('mind',{'command':'status'})['continuity']['identity']
            request('voice',{'command':'session_start'})
            wait(lambda:request('voice',{'command':'status'})['capturing'],12)
            request('voice',{'command':'text','text':'Look at this.'})
            request('voice',{'command':'text','text':'Look again. What is this?'})
            wait(lambda:request('voice',{'command':'status'})['session_metrics']['frames']>=1,8)
            report['checks']['new_utterance_replaces_pending_capture']=request('face','status')['camera']['open']
            request('voice',{'command':'microphone'})
            wait(lambda:request('voice',{'command':'status'})['capturing'],3)
            begin=time.monotonic();request('voice',{'command':'microphone'})
            report['pause_seconds']=time.monotonic()-begin
            report['checks']['pause_closes_capture']=not request('voice',{'command':'status'})['capturing'] and report['pause_seconds']<1
            request('voice',{'command':'microphone'});wait(lambda:request('voice',{'command':'status'})['capturing'],3)
            request('voice',{'command':'text','text':'Describe what is visible.'})
            wait(lambda:request('voice',{'command':'status'})['state']=='thinking',8)
            before=request('voice',{'command':'status'})['turns_completed']
            request('voice',{'command':'microphone'});wait(lambda:request('voice',{'command':'status'})['capturing'],3)
            request('voice',{'command':'microphone'})
            wait(lambda:not request('mind',{'command':'status'})['attention']['busy'],32)
            report['checks']['interrupted_reply_never_spoken']=request('voice',{'command':'status'})['turns_completed']==before
            request('voice',{'command':'text','text':'What colors are visible?'})
            wait(lambda:request('voice',{'command':'status'})['state']=='thinking',8)
            request('voice',{'command':'camera_switch'})
            wait(lambda:request('voice',{'command':'status'})['turns_completed']>before,70)
            report['checks']['switch_retries_on_front_camera']=request('face','status')['camera']['facing']=='front'
            request('voice',{'command':'text','text':'Describe the scene again.'})
            wait(lambda:request('voice',{'command':'status'})['state']=='thinking',8)
            begin=time.monotonic();request('voice',{'command':'session_close'})
            report['close_seconds']=time.monotonic()-begin
            report['checks']['close_cancels_camera_and_audio']=not request('face','status')['camera']['open'] and not request('voice',{'command':'status'})['capturing'] and report['close_seconds']<1
            stop();configuration['llm_base_url']='http://127.0.0.1:9/v1';launch();ready()
            report['checks']['restart_preserves_identity']=request('mind',{'command':'status'})['continuity']['identity']==identity
            request('voice',{'command':'session_start','text':'What is this?'})
            wait(lambda:request('voice',{'command':'status'})['turns_completed']>=1,30)
            voice=request('voice',{'command':'status'});mind=request('mind',{'command':'status'})
            report['checks']['unavailable_vision_has_factual_fallback']=mind['director']['fallbacks']>0 and 'connection' in voice['last_reply']
            wait(lambda:request('voice',{'command':'status'})['capturing'],3)
            environment=dict(os.environ,XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}',
                DBUS_SESSION_BUS_ADDRESS=f'unix:path=/run/user/{os.getuid()}/bus')
            subprocess.run(['lomiri-app-launch','lomiri-system-settings'],env=environment,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5,check=True)
            wait(lambda:request('voice',{'command':'status'})['session'] is None,3)
            report['checks']['foreground_loss_closes_camera_and_microphone']=not request('voice',{'command':'status'})['capturing'] and not request('face','status')['camera']['open']
            stop();launch();ready()
            request('voice',{'command':'session_start'})
            wait(lambda:request('voice',{'command':'status'})['capturing'],12)
            children=Path(f'/proc/{app.pid}/task/{app.pid}/children').read_text().split();voice_pid=None
            for pid in children:
                if b'/voice.py' in Path(f'/proc/{pid}/cmdline').read_bytes():voice_pid=int(pid)
            if voice_pid is None:raise RuntimeError('No owned voice worker found')
            recorders=Path(f'/proc/{voice_pid}/task/{voice_pid}/children').read_text().split()
            os.kill(voice_pid,signal.SIGKILL)
            wait(lambda:request('face','status')['voice_state']=='disabled',5)
            report['checks']['supervisor_closes_camera_after_voice_death']=not request('face','status')['camera']['open']
            report['checks']['supervisor_releases_session_after_voice_death']=request('mind',{'command':'status'})['attention']['session'] is None
            report['checks']['guard_stops_recorder']=all(not Path('/proc',pid).exists() or Path('/proc',pid,'stat').read_text().split(') ',1)[1].startswith('Z') for pid in recorders)
            report['checks']['face_survives_voice_death']=request('face','status')['ok']
        except Exception as error:
            report['errors'].append(str(error));report['failure_state']={}
            for peer in ('voice','face','mind'):
                try:report['failure_state'][peer]=request(peer,'status' if peer=='face' else {'command':'status'})
                except Exception:pass
        finally:
            stop()
            diagnostic=state/'last-session.json'
            if report['errors'] and diagnostic.exists():report['diagnostic']=json.loads(diagnostic.read_text())
    report['temporary_state_removed']=not state.exists();report['passed']=not report['errors'] and all(report['checks'].values())
    args.output.write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)


if __name__=='__main__':main()
