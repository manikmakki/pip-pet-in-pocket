#!/usr/bin/env python3
"""Isolated on-phone camera/voice integration and endurance proof; plays audio."""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
from speech import Voice


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--duration',type=float,default=600)
    parser.add_argument('--exchanges',type=int,default=10)
    args=parser.parse_args();root=args.root
    config=json.loads((root/'config.json').read_text())
    report={'isolated':True,'checks':{},'phases':[],'errors':[]}
    environment=dict(os.environ,XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}',
        DBUS_SESSION_BUS_ADDRESS=f'unix:path=/run/user/{os.getuid()}/bus',
        QT_QPA_PLATFORM='ubuntumirclient',MIR_SOCKET=f'/run/user/{os.getuid()}/mir_socket',
        PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1')
    desktop=Path.home()/'.local/share/applications/pip-camera-test.desktop'
    processes={};logs={}
    with tempfile.TemporaryDirectory(prefix='pip-camera-test-',dir=environment['XDG_RUNTIME_DIR']) as directory:
        runtime=Path(directory);counter=0
        def request(peer,message):
            nonlocal counter
            counter+=1;client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
            local=runtime/('test-'+str(counter)+'.sock');client.bind(str(local));client.settimeout(2)
            try:
                client.sendto((message.encode() if isinstance(message,str) else json.dumps(message).encode()),str(runtime/(peer+'.sock')))
                result=json.loads(client.recv(65536))
                if not result.get('ok'):raise RuntimeError(f'{peer}: {result}')
                return result
            finally:client.close();local.unlink(missing_ok=True)
        def wait(predicate,seconds=50):
            deadline=time.monotonic()+seconds
            while time.monotonic()<deadline:
                if processes['face'].poll() is not None:raise RuntimeError('Face exited')
                if predicate():return
                time.sleep(.1)
            raise TimeoutError('Condition timed out')
        def launch(name,argv):
            logs[name]=open(runtime/(name+'.log'),'w')
            processes[name]=subprocess.Popen([str(root/'pip-guard'),*argv],env=environment,stdout=logs[name],stderr=subprocess.STDOUT)
        def phase(name):
            status=request('voice',{'command':'status'});body=request('face','status');mind=request('mind',{'command':'status'})
            value={'name':name,'at':time.monotonic(),'voice':status,'body':body,'director':mind['director']}
            report['phases'].append(value)
            print(json.dumps({'phase':name,'voice':status['state'],'camera':body['camera'],
                'fps':body['metrics']['fps'],'turns':status['turns_completed'],'reply':status['last_reply']}),flush=True)
            args.output.write_text(json.dumps(report,indent=2))
        def spoken_input(text,voice):
            wait(lambda:request('voice',{'command':'status'})['capturing'])
            old=request('voice',{'command':'status'})['turns_completed']
            file=runtime/'controlled-input.wav';voice.synthesize(text,file)
            subprocess.run([str(root/'pip-guard'),'paplay','--volume=49152',str(file)],env=environment,check=True)
            file.unlink()
            wait(lambda:request('voice',{'command':'status'})['turns_completed']>old,70)
            wait(lambda:request('voice',{'command':'status'})['capturing'])
            time.sleep(.8)
            status=request('voice',{'command':'status'})
            if status['turns_completed']!=old+1:raise AssertionError('Unexpected extra reply, possible audio feedback')
            return status
        try:
            with desktop.open('x') as file:file.write('[Desktop Entry]\nName=Pip camera test\nType=Application\nExec='+str(root/'phone-face')+'\nIcon=camera-app\nTerminal=false\nX-Ubuntu-Touch=true\n')
            launch('mind',['python3',str(root/'mind.py'),'--profile',str(root/'personality.json'),
                '--state-dir',str(runtime/'character'),'--socket',str(runtime/'mind.sock'),'--body-socket',str(runtime/'face.sock'),
                '--director','llm','--conversation','--llm-base-url',config['llm_base_url'],'--llm-model',config['llm_model']])
            launch('face',[str(root/'phone-face'),'--runtime='+directory,'--duration=0','--voice','--desktop_file_hint='+str(desktop)])
            wait(lambda:(runtime/'face.sock').exists() and (runtime/'mind.sock').exists(),12)
            launch('voice',['python3',str(root/'voice.py'),'--runtime',directory,'--assets',str(root/'assets')])
            wait(lambda:(runtime/'voice.sock').exists(),12)
            wait(lambda:request('voice',{'command':'status'})['recognizer_ready'],30)
            wait(lambda:request('face','status')['active'],10)
            request('face','sensors on')
            wait(lambda:not request('mind',{'command':'status'})['attention']['busy'],30)
            request('mind',{'command':'flush'})
            before=json.loads((runtime/'character/state.json').read_text())
            request('face','metrics reset');started=time.monotonic()
            request('voice',{'command':'text','text':"Hey Pip, what's this?"})
            wait(lambda:request('voice',{'command':'status'})['turns_completed']>=1,70)
            report['checks']['initial_visual_reply']=request('mind',{'command':'status'})['director']['fallbacks']==0
            wait(lambda:request('voice',{'command':'status'})['capturing'])
            phase('initial-camera-reply')
            # Hybris preview textures cannot be read back with grabWindow without
            # stalling this backend. Camera JPEG analysis itself does work.
            request('mind',{'command':'flush'})
            during=json.loads((runtime/'character/state.json').read_text())
            report['checks']['session_activity_not_persisted']=before['attention']==during['attention'] or all(
                before['attention'][k]==during['attention'][k] for k in ('activity','suspended','episodes','summary'))
            started=time.monotonic();request('face','metrics reset')
            if args.exchanges:
                voice=Voice(root/'assets')
                for i in range(args.exchanges):
                    spoken_input('Why do you think that?' if i%2==0 else 'Look again. What do you see now?',voice)
                    phase('hands-free-'+str(i+1))
                    frames=request('voice',{'command':'status'})['session_metrics']['frames']
                    if i==0:report['checks']['contextual_followup_reuses_photo']=frames==1
                    if i==1:report['checks']['look_again_captures_fresh_photo']=frames>1
                    if i==1:
                        request('voice',{'command':'camera_switch'})
                        wait(lambda:(lambda camera:camera['ready'] and camera['facing']=='front' and camera['generation']>=2)(request('face','status')['camera']),12)
                        report['checks']['front_camera_ready']=request('face','status')['camera']['facing']=='front'
                report['controlled_exchange_count']=args.exchanges
                if args.exchanges>=10:report['checks']['ten_exchanges_without_feedback']=True
            while time.monotonic()-started<args.duration:
                remaining=args.duration-(time.monotonic()-started)
                time.sleep(min(10,max(0,remaining)))
                if int(time.monotonic()-started)%30<10:phase('endurance')
            phase('final-active')
            body=request('face','status');report['checks']['near_60fps']=body['metrics']['fps']>=58
            report['checks']['p95_frame_under_25ms']=body['metrics']['frame_ms_p95']<25
            report['checks']['preview_frames_observed']=any(p['body']['camera']['preview_frames']>10 for p in report['phases'])
            begin=time.monotonic();request('voice',{'command':'session_close'})
            wait(lambda:not request('voice',{'command':'status'})['capturing'],1)
            report['microphone_close_seconds']=time.monotonic()-begin
            report['checks']['close_stops_microphone']=report['microphone_close_seconds']<1
            report['checks']['camera_closed']=not request('face','status')['camera']['open']
            report['checks']['temporary_context_cleared']=request('mind',{'command':'status'})['attention']['session'] is None
            report['checks']['generated_images_deleted']=not list(runtime.glob('frame-*.jpg'))
            report['elapsed_seconds']=time.monotonic()-started
        except Exception as error:
            report['errors'].append(str(error));print('ERROR',str(error),flush=True)
            report['failure_state']={}
            for peer in ('voice','face','mind'):
                try:report['failure_state'][peer]=request(peer,'status' if peer=='face' else {'command':'status'})
                except Exception as failure:report['failure_state'][peer]={'error':str(failure)}
        finally:
            for peer in ('voice','mind','face'):
                try:request(peer,{'command':'stop'} if peer!='face' else 'stop')
                except Exception:pass
            for process in processes.values():
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired:process.kill();process.wait()
            for file in logs.values():file.close()
            report['logs']={name:(runtime/(name+'.log')).read_text(errors='replace')[-6000:] for name in logs}
            desktop.unlink(missing_ok=True)
    report['temporary_state_removed']=not runtime.exists()
    report['passed']=not report['errors'] and all(report['checks'].values())
    args.output.write_text(json.dumps(report,indent=2));print(json.dumps({'passed':report['passed'],'checks':report['checks']}),flush=True)
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
