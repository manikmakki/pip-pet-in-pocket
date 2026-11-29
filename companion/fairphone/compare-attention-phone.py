#!/usr/bin/env python3
"""Run the five ADR visual conditions in isolated phone profiles.

Stop normal Pip first. Stage this script beside visual_replay.py and
visual_attention.py, or run from the repository. Each condition uses a fresh
character, the saved purr configuration, sound awareness off and an unreachable
model endpoint. Only derived metadata is reported, never camera frames/audio.
--smoke checks acquisition and lifecycle without claiming a human evaluation.
--restore-installed starts normal Pip after cleanup, including on test failure.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import tempfile
import time


CONDITIONS=('baseline','reactive','tracking','social','anticipatory')


def worker_source(mode):
    if mode not in CONDITIONS:raise ValueError('Unknown evaluation condition')
    return '''import argparse,signal
from vision_worker import VisionService
from visual_attention import VisualAttention
from visual_replay import ReferenceAttention
MODE=MODE_VALUE
parser=argparse.ArgumentParser()
parser.add_argument('--runtime',required=True)
parser.add_argument('--assets',required=True)
args=parser.parse_args()
factory=VisualAttention if MODE=='anticipatory' else lambda:ReferenceAttention(MODE)
service=VisionService(args.runtime,args.assets,attention_factory=factory)
service.state['evaluation_condition']=MODE
def stop(*_):service.running=False
signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
try:service.run()
finally:service.close()
'''.replace('MODE_VALUE',repr(mode))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--seconds',type=float,default=60,help='Observation seconds per condition, after startup')
    parser.add_argument('--conditions',nargs='+',choices=CONDITIONS,default=list(CONDITIONS))
    parser.add_argument('--smoke',action='store_true',help='Use three seconds per condition and test foreground/opt-out cleanup')
    parser.add_argument('--restore-installed',action='store_true')
    args=parser.parse_args();args.root=args.root.resolve()
    if not math.isfinite(args.seconds) or not 2<=args.seconds<=600:parser.error('seconds must be 2–600')
    seconds=3 if args.smoke else args.seconds
    if len(args.conditions)>10 or len(args.conditions)*seconds>3600:parser.error('comparison must fit ten conditions and one hour')
    production=Path.home()/'.local/state/pip-phone'
    installed=Path.home()/'.local/share/pip-companion'
    protected=['character/state.json','preferences.json','feedback.json','purr-profile.json','calibration.json']
    def fingerprints():
        return {name:hashlib.sha256((production/name).read_bytes()).hexdigest()
                if (production/name).is_file() else None for name in protected}
    before=fingerprints()
    report={'isolated':True,'smoke':args.smoke,'model_unreachable':True,'sensor_content_recorded':False,
            'human_review':None,'conditions':[],'checks':{},'errors':[],
            'scope':'Live acquisition/readiness and derived observations only; participant judgments must be supplied separately.'}
    app=None;runtime=None;sequence=0
    def interrupted(signum,_):raise InterruptedError('Interrupted by signal '+str(signum))
    for signum in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(signum,interrupted)
    def request(peer,message):
        nonlocal sequence
        sequence+=1;client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
        local=runtime/('condition-'+str(sequence));client.bind(str(local));client.settimeout(2)
        try:
            client.sendto(message.encode() if isinstance(message,str) else json.dumps(message).encode(),
                          str(runtime/(peer+'.sock')))
            response=json.loads(client.recv(65536))
            if not response.get('ok'):raise RuntimeError('Service request failed: '+peer)
            return response
        finally:client.close();local.unlink(missing_ok=True)
    def body():return request('face','status')
    def check(name,value):
        report['checks'][name]=bool(value)
        if not value:raise AssertionError(name)
    def wait(fn,timeout=15):
        until=time.monotonic()+timeout
        while time.monotonic()<until:
            try:
                value=fn()
                if value:return value
            except (OSError,ValueError,KeyError):pass
            if app and app.poll() is not None:raise RuntimeError('Isolated app exited')
            time.sleep(.05)
        raise TimeoutError('Condition readiness timed out')
    def stop():
        if app and app.poll() is None:
            app.terminate()
            try:app.wait(timeout=15)
            except subprocess.TimeoutExpired:app.kill();app.wait()
    try:
        helpers=next((p for p in (Path(__file__).resolve().parent,Path(__file__).resolve().parent.parent)
                      if (p/'visual_replay.py').is_file()),None)
        if helpers is None:raise RuntimeError('Stage visual_replay.py and visual_attention.py beside the runner')
        for name in ('visual_replay.py','visual_attention.py'):
            if not (helpers/name).is_file():raise RuntimeError('Missing evaluation helper: '+name)
        if (helpers/'visual_attention.py').read_bytes()!=(args.root/'visual_attention.py').read_bytes():
            raise RuntimeError('Stage the installed version of visual_attention.py for reproducible comparisons')
        with tempfile.TemporaryDirectory(prefix='pip-visual-conditions-') as directory:
            base=Path(directory);root=base/'app';root.mkdir();config=base/'offline.json'
            config.write_text(json.dumps({'llm_base_url':'http://127.0.0.1:9/v1','llm_model':'offline-evaluation','llm_timeout':.2}))
            for source in args.root.iterdir():(root/source.name).symlink_to(source)
            def private_copy(source,name):
                target=root/name
                if target.is_symlink():target.unlink()
                shutil.copy2(source,target)
            private_copy(args.root/'vision.py','vision_worker.py')
            private_copy(helpers/'visual_replay.py','visual_replay.py')
            (root/'vision.py').unlink()  # Replace only this temporary symlink.
            for index,mode in enumerate(args.conditions):
                state=base/('state-'+str(index)+'-'+mode);state.mkdir()
                (state/'preferences.json').write_text(json.dumps({'version':1,'passive_vision':mode!='baseline','passive_acoustic':False}))
                for name in ('feedback.json','purr-profile.json'):
                    if (production/name).is_file():shutil.copy2(production/name,state/name)
                (root/'vision.py').write_text(worker_source(mode))
                phase={'condition':mode,'samples':[],'human_review':None}
                report['conditions'].append(phase)
                print(json.dumps({'starting_condition':mode,'index':index+1,'total':len(args.conditions)}),flush=True)
                try:
                    with (base/('app-'+str(index)+'.log')).open('ab') as log:
                        app=subprocess.Popen(['python3',str(root/'phone-app.py'),'--root',str(root),
                            '--state-dir',str(state),'--config',str(config)],stdout=log,stderr=log)
                    def ready():
                        nonlocal runtime
                        runtime=Path(json.loads((state/'runtime.json').read_text())['runtime'])
                        b=body();return b if b['active'] and b['visible'] else None
                    wait(ready,30);request('face','sensors off')
                    wait(lambda:request('voice',{'command':'status'})['recognizer_ready'],30)
                    wait(lambda:request('vision',{'command':'status'})['available'],30)
                    worker=request('vision',{'command':'status'})
                    check(mode+'_'+str(index)+'_factory',worker.get('evaluation_condition')==mode)
                    if mode=='baseline':
                        check('baseline_'+str(index)+'_camera_off',not body()['perception']['active'] and not body()['visual_active'])
                    else:
                        wait(lambda:body()['perception']['ready'])
                        wait(lambda:request('vision',{'command':'status'})['frames']>=2)
                        check(mode+'_'+str(index)+'_fresh_camera_input',body()['passive_visual']['available'])
                    check(mode+'_'+str(index)+'_sound_off',not body()['settings']['passive_acoustic'] and
                          not request('voice',{'command':'status'})['acoustic']['active'])
                    started=time.monotonic()
                    notice={'observing_condition':mode,'seconds':seconds,'smoke':args.smoke}
                    if not args.smoke:
                        notice['instruction']='Keep face/hands out of view for three seconds, then enter, look away, move a hand, pet, and ignore Pip.'
                    print(json.dumps(notice),flush=True)
                    while time.monotonic()-started<seconds:
                        b=body();visual=b['passive_visual'];m=b['metrics']
                        phase['samples'].append({'t':round(time.monotonic()-started,3),
                            'active':b['active'],'visible':b['visible'],'camera_active':b['perception']['active'],
                            'visual_available':visual['available'],'faces':visual.get('faces'),'hands':visual.get('hands'),
                            'attention':visual.get('attention'),'visual_active':b['visual_active'],'following_hand':b['following_hand'],
                            'gaze':b['gaze'],'expression':b['expression'],'touching':b['touching'],'voice_state':b['voice_state'],
                            'fps_cumulative':m['fps'],'rolling_frame_p95_ms':m['frame_ms_p95'],
                            'physical_input_events':m['physical_input_events']})
                        time.sleep(.25)
                    phase['observation_seconds']=round(time.monotonic()-started,3)
                    if args.smoke and mode!='baseline':
                        generation=body()['perception']['generation']
                        request('face','visibility off');wait(lambda:not body()['perception']['active'])
                        check(mode+'_'+str(index)+'_background_releases_capture',not body()['visual_active'])
                        request('face','visibility on');wait(lambda:body()['perception']['ready'])
                        wait(lambda:body()['passive_visual']['available'])
                        check(mode+'_'+str(index)+'_resumes_new_generation',body()['perception']['generation']!=generation)
                        check(mode+'_'+str(index)+'_factory_survives_generation',request('vision',{'command':'status'})['evaluation_condition']==mode)
                    request('face','settings '+json.dumps({'operation':'configure','passive_vision':False}))
                    wait(lambda:not body()['perception']['active'])
                    check(mode+'_'+str(index)+'_opt_out',not body()['visual_active'] and not body()['passive_visual']['available'])
                    check(mode+'_'+str(index)+'_no_passive_files',not any(runtime.glob('*.jpg')) and not any(runtime.glob('*.pcm')))
                    phase['readiness_passed']=True
                finally:stop()
    except Exception as error:
        report['errors'].append(type(error).__name__+': '+str(error))
    finally:
        stop()
        report['checks']['production_character_and_preferences_unchanged']=fingerprints()==before
        if args.restore_installed:
            with Path('/tmp/pip-phone-app.log').open('ab') as log:
                restored=subprocess.Popen(['python3',str(installed/'phone-app.py'),'--root',str(installed)],
                    stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
            report['restored_pid']=restored.pid
    report['readiness_passed']=not report['errors'] and all(report['checks'].values())
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'readiness_passed':report['readiness_passed'],'conditions':len(report['conditions']),
                      'checks':len(report['checks']),'errors':report['errors'],'human_review':None}),flush=True)
    return int(not report['readiness_passed'])


if __name__=='__main__':raise SystemExit(main())
