#!/usr/bin/env python3
"""Phone-side real-model, real-audio integration proof in isolated state."""
import argparse
import json
import os
from pathlib import Path
import select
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
    args=parser.parse_args();root=args.root
    config=json.loads((root/'config.json').read_text())
    report={'isolated':True,'production_state_access':False,'checks':{},'phases':{}}
    processes={};launcher_created=False
    desktop=Path.home()/'.local/share/applications/pip-foundation-test.desktop'
    environment=dict(os.environ,XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}',
        DBUS_SESSION_BUS_ADDRESS=f'unix:path=/run/user/{os.getuid()}/bus',
        QT_QPA_PLATFORM='ubuntumirclient',MIR_SOCKET=f'/run/user/{os.getuid()}/mir_socket',
        PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1')
    with tempfile.TemporaryDirectory(prefix='pip-foundation-test-') as directory:
        session=Path(directory);client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
        client.bind(str(session/'test.sock'));client.settimeout(2)
        logs={name:open(session/(name+'.log'),'w') for name in ('face','mind','voice')}
        def request(peer,message):
            data=message.encode() if isinstance(message,str) else json.dumps(message).encode()
            client.sendto(data,str(session/(peer+'.sock')))
            result=json.loads(client.recv(65536))
            if not result.get('ok'):raise RuntimeError(f'{peer}: {result}')
            return result
        def launch(name,arguments):
            processes[name]=subprocess.Popen([str(root/'pip-guard'),*arguments],env=environment,
                stdout=logs[name],stderr=subprocess.STDOUT)
        def stop(name):
            p=processes.get(name)
            if p and p.poll() is None:
                p.terminate()
                try:p.wait(timeout=4)
                except subprocess.TimeoutExpired:p.kill();p.wait()
        def wait(condition,seconds=45):
            deadline=time.monotonic()+seconds
            while time.monotonic()<deadline:
                if condition():return
                if processes['face'].poll() is not None:raise RuntimeError('Face exited')
                time.sleep(.1)
            raise TimeoutError('Integration condition did not arrive')
        def mind_arguments(base_url):
            return ['python3',str(root/'mind.py'),'--profile',str(root/'personality.json'),
                '--state-dir',str(session/'character'),'--socket',str(session/'mind.sock'),
                '--body-socket',str(session/'face.sock'),'--director','llm','--conversation',
                '--llm-base-url',base_url,'--llm-model',config['llm_model'],'--llm-timeout','20']
        def turn(name,command):
            previous=request('voice',{'command':'status'})['turns_completed']
            request('face','metrics reset');started=time.monotonic()
            request('voice',command)
            wait(lambda:request('voice',{'command':'status'})['turns_completed']>previous,65)
            report['phases'][name]={'seconds':time.monotonic()-started,
                'voice':request('voice',{'command':'status'}),'face':request('face','status'),
                'mind':request('mind',{'command':'status'})}
            print(json.dumps({'phase':name,'seconds':report['phases'][name]['seconds'],
                             'voice':report['phases'][name]['voice']}),flush=True)
        try:
            with desktop.open('x') as launcher:
                launcher_created=True
                launcher.write('[Desktop Entry]\nName=Pip foundation test\nType=Application\n'
                    f'Exec={root}/phone-face\nIcon=face-smile\nX-Ubuntu-Touch=true\nTerminal=false\n')
            launch('mind',mind_arguments(config['llm_base_url']))
            launch('face',[str(root/'phone-face'),'--runtime='+directory,'--duration=240','--voice',
                          '--desktop_file_hint='+str(desktop)])
            wait(lambda:(session/'face.sock').exists() and (session/'mind.sock').exists(),12)
            request('face','sensors on')
            launch('voice',['python3',str(root/'voice.py'),'--runtime',directory,'--assets',str(root/'assets')])
            wait(lambda:(session/'voice.sock').exists(),10)
            wait(lambda:request('voice',{'command':'status'})['recognizer_ready'],30)
            report['voice_ready']=request('voice',{'command':'status'})
            report['checks']['natural_voice_loaded']=report['voice_ready'].get('voice_engine')=='piper-amy-low'
            report['checks']['idle_microphone_closed']=not report['voice_ready']['capturing']
            # Warm the real director before the first explicit turn.
            wait(lambda:request('mind',{'command':'status'})['director']['requests']>=1,5)
            wait(lambda:not request('mind',{'command':'status'})['attention']['busy'],30)
            report['startup']=request('mind',{'command':'status'})
            shutil.copyfile(root/'fixture.wav',session/'fixture.wav')
            turn('fixture_to_model_to_voice',{'command':'fixture','path':str(session/'fixture.wav')})
            actual=report['phases']['fixture_to_model_to_voice']
            report['checks']['fixture_stt_nonempty']=bool(actual['voice']['last_transcript'])
            report['checks']['real_model_replied']=actual['mind']['director']['successes']>0 and actual['mind']['director']['fallbacks']==0
            report['checks']['neural_speech_completed']=actual['voice']['tts']['engine']=='piper-amy-low'
            # Deliberate microphone loopback: controlled phrase only; no raw recording saved.
            voice=Voice(root/'assets');file=session/'controlled.wav'
            phrase='Hello Pip. Can you hear me?'
            generated=voice.synthesize(phrase,file)
            previous=request('voice',{'command':'status'})['turns_completed']
            request('face','metrics reset')
            request('voice',{'command':'begin'});time.sleep(.5)
            playback=subprocess.run([str(root/'pip-guard'),'paplay','--volume=49152',str(file)],
                env=environment,capture_output=True,text=True,timeout=15)
            time.sleep(.4);request('voice',{'command':'end'});file.unlink()
            wait(lambda:request('voice',{'command':'status'})['turns_completed']>previous,65)
            report['phases']['microphone_loopback']={'fixture_phrase':phrase,'fixture_voice':generated,
                'playback_returncode':playback.returncode,'voice':request('voice',{'command':'status'}),
                'face':request('face','status'),'mind':request('mind',{'command':'status'})}
            loop=report['phases']['microphone_loopback']
            report['checks']['live_microphone_stt_nonempty']=bool(loop['voice']['last_transcript'])
            report['checks']['microphone_closed_after_turn']=not loop['voice']['capturing']
            print(json.dumps({'phase':'microphone_loopback','voice':loop['voice']}),flush=True)
            request('mind',{'command':'stop'});processes['mind'].wait(timeout=5)
            launch('mind',mind_arguments('http://127.0.0.1:9/v1'))
            wait(lambda:(session/'mind.sock').exists(),5)
            time.sleep(.3)
            turn('unavailable_model_fallback',{'command':'text','text':'Are you still here, Pip?'})
            fallback=report['phases']['unavailable_model_fallback']
            report['checks']['offline_fallback_spoken']=fallback['mind']['director']['fallbacks']>0 and bool(fallback['voice']['last_reply'])
            # Kill the voice worker during an explicit capture. Parent-death guard
            # must terminate parecord while the independent face keeps animating.
            request('voice',{'command':'begin'});time.sleep(.3)
            children=Path(f'/proc/{processes["voice"].pid}/task/{processes["voice"].pid}/children').read_text().split()
            before=request('face','status')['metrics']['frames']
            processes['voice'].kill();processes['voice'].wait();time.sleep(.5)
            states={}
            for pid in children:
                path=Path('/proc')/pid/'stat'
                if path.exists():states[pid]=path.read_text().split(') ',1)[1].split()[0]
            report['guard_child_states']=states
            report['checks']['recorder_stops_after_worker_death']=bool(children) and all(state=='Z' for state in states.values())
            report['checks']['face_survives_voice_failure']=request('face','status')['metrics']['frames']>before+15
            report['checks']['no_generated_audio_retained']=not list(session.glob('voice-*.wav'))
        except Exception as error:
            report['error']=str(error)
        finally:
            for name in ('voice','mind','face'):stop(name)
            for name,log in logs.items():
                log.close();report[name+'_log']=(session/(name+'.log')).read_text()[-16000:]
            client.close()
            if launcher_created:desktop.unlink(missing_ok=True)
    report['temporary_state_removed']=not session.exists()
    report['passed']=not report.get('error') and all(report['checks'].values())
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'finished':True,'passed':report['passed'],'checks':report['checks'],'error':report.get('error')}),flush=True)
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
