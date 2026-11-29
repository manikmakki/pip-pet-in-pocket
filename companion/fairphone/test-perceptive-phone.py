#!/usr/bin/env python3
"""Isolated device proof of settings, passive capture and camera arbitration.

Runs the model endpoint deliberately unreachable. Does not open a microphone,
retain passive frames, fabricate physical input, or train the production pet.
Physical recognition/naturalness still need a person in front of the camera.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import signal
import subprocess
import tempfile
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--duration',type=float,default=120)
    args=parser.parse_args()
    production=Path.home()/'.local/state/pip-phone/character/state.json'
    before=hashlib.sha256(production.read_bytes()).hexdigest() if production.exists() else None
    report={'isolated':True,'model_unreachable':True,'checks':{},'samples':[],'errors':[]}
    app=None;runtime=None;counter=0
    def check(name,value):
        report['checks'][name]=bool(value)
        if not value:raise AssertionError(name)
    def request(peer,value,require_ok=True):
        nonlocal counter
        counter+=1;client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
        path=runtime/('proof-'+str(counter));client.bind(str(path));client.settimeout(2)
        try:
            client.sendto(value.encode() if isinstance(value,str) else json.dumps(value).encode(),str(runtime/(peer+'.sock')))
            reply=json.loads(client.recv(65536))
            if require_ok and not reply.get('ok'):raise RuntimeError(str(reply))
            return reply
        finally:client.close();path.unlink(missing_ok=True)
    def body():return request('face','status')
    def settings(operation,**fields):return request('face','settings '+json.dumps(dict(operation=operation,**fields)))
    def wait(fn,seconds=15):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            try:
                result=fn()
                if result:return result
            except (OSError,ValueError,KeyError):pass
            if app and app.poll() is not None:raise RuntimeError('App exited: '+log_path.read_text()[-4000:])
            time.sleep(.1)
        raise TimeoutError('Device condition timed out')
    def resource_sample():
        children={}
        for pid in Path(f'/proc/{app.pid}/task/{app.pid}/children').read_text().split():
            try:
                status=Path(f'/proc/{pid}/status').read_text().splitlines()
                stat=Path(f'/proc/{pid}/stat').read_text().split(') ',1)[1].split()
                children[pid]={'rss_kib':int(next(s.split()[1] for s in status if s.startswith('VmRSS:'))),
                               'cpu_ticks':int(stat[11])+int(stat[12]),
                               'command':Path(f'/proc/{pid}/cmdline').read_bytes().replace(b'\0',b' ').decode()}
            except (OSError,StopIteration):pass
        battery={}
        for field in ('capacity','temp','current_now','voltage_now','status'):
            try:battery[field]=(Path('/sys/class/power_supply/battery')/field).read_text().strip()
            except OSError:pass
        return {'at':time.monotonic(),'children':children,'battery':battery,'body':body(),
                'vision':request('vision',{'command':'status'})}
    with tempfile.TemporaryDirectory(prefix='pip-perceptive-proof-') as directory:
        base=Path(directory);state=base/'state';config=base/'config.json';log_path=base/'app.log'
        config.write_text(json.dumps({'llm_base_url':'http://127.0.0.1:9/v1','llm_model':'offline-proof','llm_timeout':.2}))
        def start():
            nonlocal app,runtime
            log=open(log_path,'ab')
            app=subprocess.Popen(['python3',str(args.root/'phone-app.py'),'--root',str(args.root),
                                  '--state-dir',str(state),'--config',str(config)],stdout=log,stderr=log)
            log.close()
            def ready():
                nonlocal runtime
                runtime=Path(json.loads((state/'runtime.json').read_text())['runtime'])
                b=body();return b if b['active'] and b['visible'] else None
            result=wait(ready,30)
            request('face','sensors off')
            wait(lambda:request('vision',{'command':'status'})['available'],30)
            return result
        def stop():
            if app and app.poll() is None:app.terminate();app.wait(timeout=15)
        try:
            initial=start()
            check('initial_opt_in_off',not initial['settings']['passive_vision'] and not initial['perception']['active'])
            check('gear_initially_hidden',not initial['settings']['gear_visible'])
            image=request('face','capture')['path']
            args.output.with_name(args.output.stem+'-face.png').write_bytes(Path(image).read_bytes());Path(image).unlink()
            settings('press',x=10,y=200)
            check('touch_reveals_gear',settings('status')['gear_visible'])
            x,y,w,h=settings('status')['gear_bounds'];settings('press',x=x+w/2,y=y+h/2)
            check('gear_opens_overlay',settings('status')['open'])
            time.sleep(.4)
            image=request('face','capture')['path']
            args.output.with_suffix('.png').write_bytes(Path(image).read_bytes());Path(image).unlink()
            settings('close');request('face','metrics reset');time.sleep(10)
            report['baseline']=resource_sample()
            check('gear_hides_after_inactivity',not settings('status')['gear_visible'])
            settings('configure',passive_vision=True)
            wait(lambda:body()['perception']['ready'],15)
            wait(lambda:request('vision',{'command':'status'})['frames']>=3,15)
            active=body();report['initial_active']=active
            check('camera_samples_reach_local_detector',active['perception']['frames_sent']>=3)
            check('no_conversation_or_microphone_from_vision',request('voice',{'command':'status'})['capturing'] is False)
            check('anonymous_context_available',active['passive_visual']['available'])
            # Synthetic gaze/timestamp contract, explicitly separate from real
            # detection latency. It never teaches touch or records camera data.
            child_pids=Path(f'/proc/{app.pid}/task/{app.pid}/children').read_text().split()
            vision_pid=next(int(pid) for pid in child_pids if b'/vision.py\0' in Path(f'/proc/{pid}/cmdline').read_bytes())
            try:
                os.kill(vision_pid,signal.SIGSTOP)
                request('face','tracking reset');time.sleep(.3)
                b=body();now=time.monotonic()
                command={'active':True,'at':now-.1,'detected_at':now-.01,'state':'attend','kind':'hand',
                    'gaze':[.6,-.2],'expression':'curious','tilt':0,'hold_seconds':.65,
                    'generation':b['perception']['generation'],'interaction_revision':b['interaction_revision']}
                reply=request('face','visual_attention '+json.dumps(command))
                check('synthetic_hand_claims_attention',reply['accepted'])
                measured=wait(lambda:request('face','tracking status') if request('face','tracking status')['samples'] else None,1)
                check('synthetic_latency_stage_sum_consistent',abs(measured['last']['capture_to_detect_ms']+
                    measured['last']['detect_to_frame_swapped_ms']-measured['last']['capture_to_frame_swapped_ms'])<.01)
                check('synthetic_capture_detection_interval',abs(measured['last']['capture_to_detect_ms']-90)<.1)
                report['synthetic_timing_probe']=measured
                settings('press',x=10,y=200)
                check('short_ui_touch_ends_follow',not body()['following_hand'])
                old=request('face','visual_attention '+json.dumps(command))
                check('pre_touch_result_cannot_reactivate_follow',not old['accepted'])
            finally:os.kill(vision_pid,signal.SIGCONT)
            wait(lambda:body()['passive_visual']['available'],5)
            sensing_started=time.time()
            request('face','metrics reset');start_at=time.monotonic()
            while time.monotonic()-start_at<args.duration:
                report['samples'].append(resource_sample())
                args.output.write_text(json.dumps(report,indent=2))
                time.sleep(5)
            report['active_metrics']=body()['metrics']
            check('presentation_above_55fps',report['active_metrics']['fps']>55)
            trace=request('mind',{'command':'trace'})['trace']
            model_requests=[e['request'] for e in trace if e['kind']=='request' and e['request']['at']>=sensing_started]
            # The existing independent activity may reach its scheduled review.
            # Passive frames must not create a wake or enter that ambient request.
            report['ambient_requests_during_vision']=[{'reason':r['wake_reason'],'changes':r['changes']} for r in model_requests]
            check('vision_does_not_wake_director',all(r['wake_reason']=='review' and not r['changes'] and 'passive_visual' not in r for r in model_requests))
            check('frame_p95_close_to_fresh_baseline',report['active_metrics']['frame_ms_p95']<report['baseline']['body']['metrics']['frame_ms_p95']+5)
            check('no_passive_image_files',not list(runtime.glob('*.jpg')))
            check('no_vision_voice_sessions',request('voice',{'command':'status'})['session'] is None)
            # A living but stalled detector must release the camera too.
            child_pids=Path(f'/proc/{app.pid}/task/{app.pid}/children').read_text().split()
            vision_pid=next(int(pid) for pid in child_pids if b'/vision.py\0' in Path(f'/proc/{pid}/cmdline').read_bytes())
            try:
                os.kill(vision_pid,signal.SIGSTOP)
                wait(lambda:not body()['perception']['active'],6)
                check('hung_detector_releases_camera',not body()['perception']['active'])
            finally:os.kill(vision_pid,signal.SIGCONT)
            wait(lambda:body()['perception']['ready'],15)
            check('detector_recovery_resumes_capture',body()['settings']['passive_vision'])
            gen=body()['perception']['generation']
            request('face','camera '+json.dumps({'operation':'start','session_id':'ownership-proof','camera_generation':1,'facing':'rear'}))
            wait(lambda:body()['camera']['ready'],12)
            check('explicit_camera_preempts_passive',not body()['perception']['active'])
            flashes=body()['camera']['capture_flashes']
            request('face','camera '+json.dumps({'operation':'capture','frame_id':'ownership-proof'}))
            wait(lambda:body()['camera']['capture_flashes']>flashes,8)
            check('explicit_still_capture_preserved',body()['camera']['capture_flashes']>flashes)
            request('face','camera '+json.dumps({'operation':'stop'}));wait(lambda:body()['perception']['ready'],12)
            check('passive_resumes_with_new_generation',body()['perception']['generation']!=gen)
            request('face','visibility off');wait(lambda:not body()['perception']['active'],5)
            check('background_releases_camera',not body()['perception']['active'])
            request('face','visibility on');wait(lambda:body()['perception']['ready'],15)
            check('foreground_resumes_opt_in',body()['settings']['passive_vision'])
            stop();start();wait(lambda:body()['perception']['ready'],15)
            check('opt_in_survives_relaunch',body()['settings']['passive_vision'])
            # A full/readonly settings volume must not prevent the opt-out.
            preference=state/'preferences.json';preference.unlink();preference.mkdir()
            failed=request('face','settings '+json.dumps({'operation':'configure','passive_vision':False}),False)
            check('failed_settings_save_still_disables_capture',not failed['ok'] and not body()['perception']['active'] and not body()['settings']['passive_vision'])
            preference.rmdir()
            settings('configure',passive_vision=False)
            check('disable_immediately_releases_camera',not body()['perception']['active'] and not body()['visual_active'])
            check('disable_invalidates_context',not body()['passive_visual']['available'])
            stop();start()
            check('opt_out_survives_relaunch',not body()['settings']['passive_vision'] and not body()['perception']['active'])
            report['final']=resource_sample()
        except Exception as error:
            report['errors'].append(type(error).__name__+': '+str(error))
            try:report['failure_body']=body()
            except Exception:pass
        finally:
            stop()
            report['log_tail']=log_path.read_text()[-4000:] if log_path.exists() else ''
    report['checks']['production_character_unchanged']=before==(hashlib.sha256(production.read_bytes()).hexdigest() if production.exists() else None)
    report['passed']=not report['errors'] and all(report['checks'].values())
    args.output.write_text(json.dumps(report,indent=2))
    print(json.dumps({'passed':report['passed'],'checks':report['checks'],'errors':report['errors']}),flush=True)
    return int(not report['passed'])


if __name__=='__main__':raise SystemExit(main())
