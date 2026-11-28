#!/usr/bin/env python3
"""Combined presentation/sensing/haptic/voice endurance on an isolated running app."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import time


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--state',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--duration',type=float,default=600)
    parser.add_argument('--warmup',type=float,default=60)
    args=parser.parse_args();runtime=Path(json.loads((args.state/'runtime.json').read_text())['runtime'])
    production=Path.home()/'.local/state/pip-phone/character/state.json'
    checksum=hashlib.sha256(production.read_bytes()).hexdigest()
    report={'isolated':True,'checks':{},'phases':[],'errors':[]};serial=0
    def request(peer,message):
        nonlocal serial
        serial+=1;client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);local=runtime/('endurance-'+str(serial)+'.sock')
        client.bind(str(local));client.settimeout(1)
        try:
            client.sendto(message.encode() if isinstance(message,str) else json.dumps(message).encode(),str(runtime/(peer+'.sock')))
            value=json.loads(client.recv(65536))
            if not value.get('ok'):raise RuntimeError(str(value))
            return value
        finally:client.close();local.unlink(missing_ok=True)
    def voice():return request('voice',{'command':'status'})
    def wait(predicate,seconds=65):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            try:
                value=predicate()
                if value:return value
            except (OSError,ValueError,KeyError):pass
            time.sleep(.1)
        raise TimeoutError('Timed out waiting for interaction state')
    def save():args.output.write_text(json.dumps(report,indent=2))
    def resources():
        pid=json.loads((args.state/'runtime.json').read_text())['pid'];values={}
        for child in Path(f'/proc/{pid}/task/{pid}/children').read_text().split():
            try:
                cmd=Path(f'/proc/{child}/cmdline').read_bytes().replace(b'\0',b' ').decode()
                stats=Path(f'/proc/{child}/status').read_text().splitlines()
                values[child]={'command':cmd,'rss_kib':int(next(v.split()[1] for v in stats if v.startswith('VmRSS:')))}
            except (OSError,StopIteration):pass
        return values
    def phase(name):
        body=request('face','status');v=voice()
        report['phases'].append({'name':name,'elapsed':round(time.monotonic()-started,3),
            'body':body,'voice':v,'resources':resources(),'environment':request('mind',{'command':'environment'})['environment']})
        save();print(json.dumps({'phase':name,'fps':body['metrics']['fps'],'preview_fps':body['camera']['preview_fps'],
            'voice':v['state'],'presentation':body['presentation']}),flush=True)
    def turn(text,search=False):
        before=voice()['turns_completed'];request('voice',{'command':'text','text':text})
        if search:
            wait(lambda:request('face','status')['presentation']['mode']=='search',5)
            report['checks']['search_layout_opens']=True
        wait(lambda:voice()['turns_completed']>before,85)
        if search:
            camera=request('face','status')['camera']['open']
            if not camera:
                capture=request('face','capture');args.output.with_suffix('.png').write_bytes(Path(capture['path']).read_bytes())
                wait(lambda:request('face','status')['presentation']['mode']=='face',5)
                report['checks']['bubble_collapses_after_playback']=True
        return voice()
    started=time.monotonic()
    try:
        wait(lambda:voice()['recognizer_ready'],30);wait(lambda:request('face','status')['visible'],60)
        request('face','presentation '+json.dumps({'operation':'dismiss','turn_id':'layout-proof'}))
        request('face','metrics reset');started=time.monotonic()
        # Presentation identity/priority contracts are checked without a model.
        request('face','presentation '+json.dumps({'operation':'search','turn_id':'new-turn','query':'Presentation identity check'}))
        stale=request('face','presentation '+json.dumps({'operation':'update','turn_id':'old-turn','phase':'Wrong result'}))
        report['checks']['stale_presentation_ignored']=stale.get('accepted') is False
        request('face','presentation '+json.dumps({'operation':'dismiss','turn_id':'new-turn'}))
        request('face','haptics '+json.dumps({'operation':'configure','enabled':False,'strength':.2}))
        off=request('face','haptics '+json.dumps({'operation':'preview'}))
        report['checks']['haptics_disabled_no_playback']=not off.get('active')
        request('face','haptics '+json.dumps({'operation':'configure','enabled':True,'strength':.2}))
        active=request('face','haptics '+json.dumps({'operation':'preview'}))
        report['haptic_capabilities']=active
        wait(lambda:not request('face','status')['haptics']['active'],2)
        report['checks']['haptic_preview_bounded']=True
        phase('ready')
        warmup=time.monotonic()
        while time.monotonic()-warmup<args.warmup:time.sleep(.2)
        phase('sensor-and-petting-review')
        request('face','metrics reset');started=time.monotonic()
        turn('Search the web for Fairphone 4 official repair guides.',True);phase('search-complete')
        while time.monotonic()-started<65:time.sleep(.2)
        turn("Hey Pip, what's this?");phase('camera-initial')
        wait(lambda:voice()['capturing'],3)
        report['checks']['captured_image_feedback']=request('face','status')['camera']['capture_flashes']>=1
        frames=voice()['session_metrics']['frames']
        turn('Why do you think that?');phase('context-followup')
        report['checks']['followup_reuses_image']=voice()['session_metrics']['frames']==frames
        while time.monotonic()-started<150:time.sleep(.2)
        # A bounded synthetic command changes gaze without pretending to be touch.
        request('face','gaze -0.8 0.4')
        request('voice',{'command':'camera_switch'})
        wait(lambda:voice()['session']['ready'] and request('face','status')['camera']['facing']=='front',15)
        turn('Look again. What do you see now?');phase('front-camera')
        report['checks']['front_switch_and_capture']=request('face','status')['camera']['capture_flashes']>=2
        while time.monotonic()-started<250:time.sleep(.2)
        request('voice',{'command':'session_close'})
        report['checks']['close_releases_recording']=not voice()['capturing'] and not request('face','status')['camera']['open']
        phase('face-restored')
        while time.monotonic()-started<320:time.sleep(.2)
        turn('Search the web for Ubuntu Touch Fairphone 4 support.',True);phase('second-search')
        while time.monotonic()-started<400:time.sleep(.2)
        request('voice',{'command':'session_start'})
        wait(lambda:voice()['session']['ready'],12)
        turn('Look at this. Describe it briefly.');phase('rear-camera-again')
        while time.monotonic()-started<500:time.sleep(.2)
        request('voice',{'command':'session_close'});phase('last-face-window')
        while time.monotonic()-started<args.duration:time.sleep(.2)
        elapsed=time.monotonic()-started;body=request('face','status');metrics=body['metrics']
        report['duration_seconds']=elapsed;report['metrics']=metrics
        report['measured_fps']=metrics['frames']/elapsed
        report['checks']['presentation_near_60fps']=report['measured_fps']>=57
        intervals=max(1,metrics['frames']-1)
        fraction=metrics['intervals_over_25ms']/intervals
        report['full_run_interval_check']={'intervals':intervals,'over_25ms':metrics['intervals_over_25ms'],
            'fraction_over_25ms':fraction,'p95_below_25ms_from_cumulative_counts':fraction<.05,
            'rolling_percentile_note':'Numeric frame_ms_p95 uses the latest 4096 intervals; cumulative counts establish the whole-run p95 bound.'}
        report['checks']['p95_frame_interval_below_25ms']=fraction<.05
        report['touch_comparison']={'samples':metrics['physical_latency_samples'],'p95_ms':metrics['qt_input_to_swap_ms_p95'],
            'prior_baseline_p95_ms':32.7,'measured':metrics['physical_latency_samples']>0}
        request('mind',{'command':'flush'})
        saved=(args.state/'character/state.json').read_text()
        report['checks']['explicit_transcripts_not_checkpointed']='Search the web for Fairphone' not in saved
        report['environment_final']=request('mind',{'command':'environment'})
        report['director']=request('mind',{'command':'status'})['director']
        phase('finished')
    except Exception as error:
        report['errors'].append(str(error))
        for peer in ('face','voice','mind'):
            try:report['failure_'+peer]=request(peer,'status' if peer=='face' else {'command':'status'})
            except Exception:pass
    finally:
        try:request('voice',{'command':'session_close'})
        except Exception:pass
    report['checks']['production_character_byte_identical']=checksum==hashlib.sha256(production.read_bytes()).hexdigest()
    report['passed']=not report['errors'] and all(report['checks'].values());save()
    print(json.dumps({'passed':report['passed'],'checks':report['checks'],'errors':report['errors'],'fps':report.get('measured_fps')}),flush=True)


if __name__=='__main__':main()
