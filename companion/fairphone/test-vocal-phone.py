#!/usr/bin/env python3
"""Isolated Fairphone proof of F playback, priorities and cleanup.

Stop normal Pip first. Use a candidate root with quiet hours disabled for the
trial. Direct IPC offers exercise playback; they do not simulate physical pets.
Real microphone trials are cancelled before recognition; no PCM/images are saved.
Only an existing production sound-awareness opt-in permits the passive mic check.
--restore-installed restarts the installed profile after cleanup, even on failure.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import tempfile
import time
import wave


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--restore-installed',action='store_true')
    args=parser.parse_args();args.root=args.root.resolve()
    production=Path.home()/'.local/state/pip-phone';installed=Path.home()/'.local/share/pip-companion'
    protected=['character/state.json','preferences.json','feedback.json','purr-profile.json','calibration.json']
    def fingerprints():
        return {name:hashlib.sha256((production/name).read_bytes()).hexdigest()
                if (production/name).is_file() else None for name in protected}
    before=fingerprints()
    try:passive_opted=json.loads((production/'preferences.json').read_text()).get('passive_acoustic') is True
    except (OSError,ValueError):passive_opted=False
    try:vision_opted=json.loads((production/'preferences.json').read_text()).get('passive_vision') is True
    except (OSError,ValueError):vision_opted=False
    report={'isolated':True,'model_unreachable':True,'direct_ipc_offers':True,
            'physical_petting_verified':False,'audible_quality_verified':False,
            'acoustic_onset_latency_verified':False,'sensor_content_recorded':False,
            'passive_microphone_previously_opted_in':passive_opted,
            'checks':{},'playbacks':[],'errors':[]}
    app=None;runtime=None;sequence=0;log_path=None
    def interrupted(signum,_):raise InterruptedError('Interrupted by signal '+str(signum))
    for signum in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(signum,interrupted)
    def check(name,value):
        report['checks'][name]=bool(value);print(json.dumps({'check':name,'passed':bool(value)}),flush=True)
        if not value:raise AssertionError(name)
    def request(peer,message,require_ok=True):
        nonlocal sequence
        sequence+=1;client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
        local=runtime/('vocal-proof-'+str(sequence));client.bind(str(local));client.settimeout(2)
        try:
            client.sendto(message.encode() if isinstance(message,str) else json.dumps(message).encode(),str(runtime/(peer+'.sock')))
            value=json.loads(client.recv(65536))
            if require_ok and not value.get('ok'):raise RuntimeError(str(value))
            return value
        finally:client.close();local.unlink(missing_ok=True)
    def body():return request('face','status')
    def voice():return request('voice',{'command':'status'})
    def settings(**fields):return request('face','settings '+json.dumps(dict(operation='configure',**fields)))
    def wait(fn,seconds=10):
        until=time.monotonic()+seconds
        while time.monotonic()<until:
            try:
                value=fn()
                if value:return value
            except (OSError,ValueError,KeyError):pass
            if app and app.poll() is not None:raise RuntimeError('Isolated Pip exited')
            time.sleep(.03)
        raise TimeoutError('Device condition timed out')
    def stop():
        if app and app.poll() is None:
            app.terminate()
            try:app.wait(timeout=15)
            except subprocess.TimeoutExpired:app.kill();app.wait()
    def children(pid):
        try:return [int(v) for v in Path(f'/proc/{pid}/task/{pid}/children').read_text().split()]
        except FileNotFoundError:return []
    def processes():
        pending=children(app.pid);found=[]
        while pending and len(found)<64:
            pid=pending.pop()
            try:command=Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')[0].decode()
            except FileNotFoundError:continue
            found.append((pid,Path(command).name));pending.extend(children(pid))
        return found
    def resources():
        values={}
        for pid,name in processes():
            try:
                command=Path(f'/proc/{pid}/cmdline').read_bytes()
                role='face' if name=='phone-face' else 'voice' if b'/voice.py\0' in command else None
                if role:
                    fields=Path(f'/proc/{pid}/stat').read_text().split(') ',1)[1].split()
                    values[role]={'pid':pid,'ticks':int(fields[11])+int(fields[12]),
                                  'rss_kib':int(fields[21])*os.sysconf('SC_PAGE_SIZE')/1024}
            except FileNotFoundError:pass
        return {'at':time.monotonic(),'processes':values}
    def resource_delta(before_sample,after_sample):
        duration=after_sample['at']-before_sample['at'];values={}
        for role,current in after_sample['processes'].items():
            previous=before_sample['processes'].get(role)
            if previous and previous['pid']==current['pid']:
                values[role]={'cpu_percent_of_one_core':round((current['ticks']-previous['ticks'])/os.sysconf('SC_CLK_TCK')/duration*100,2),
                              'rss_kib':current['rss_kib']}
        return {'duration_seconds':round(duration,3),'processes':values}
    def recorders():return [pid for pid,name in processes() if name=='parecord']
    def clean_capture():return not any(runtime.glob('*.pcm')) and not any(runtime.glob('*.wav')) and not any(runtime.glob('frame-*.jpg'))
    def passive_ready():return voice()['acoustic']['active'] and len(recorders())==1
    def no_passive():return not voice()['acoustic']['active']
    def offer(call='contentment'):
        now=time.monotonic()
        return request('voice',{'command':'vocal','call':call,'source':'environment' if call in ('curiosity','surprise') else 'petting',
            'event_id':'phone-'+str(sequence+1),'triggered_at':now,'expires_at':now+.5})
    def start_call(call='contentment'):
        result=offer(call);check('offer_'+str(len(report['playbacks'])+1)+'_accepted',result.get('accepted'))
        state=voice();report['playbacks'].append({'call':call,'started_at':time.monotonic(),'gain':result.get('gain'),
                                                'vocal':state['vocal'],'metrics':body()['metrics']})
        return state
    try:
        manifest=json.loads((args.root/'assets/vocal/manifest.json').read_text())
        derived=manifest.get('derived_files',[])
        valid=len(derived)==2
        for entry in derived:
            asset=args.root/'assets/vocal'/entry['name']
            valid=valid and hashlib.sha256(asset.read_bytes()).hexdigest()==entry['sha256']
            with wave.open(str(asset)) as audio:
                valid=valid and (audio.getframerate(),audio.getnchannels(),audio.getsampwidth())==(44100,1,2)
        check('offline_surprise_variants_packaged_and_verified',valid)
        with tempfile.TemporaryDirectory(prefix='pip-vocal-proof-') as directory:
            base=Path(directory);state=base/'state';state.mkdir();config=base/'config.json';log_path=base/'app.log'
            for name in ('feedback.json','purr-profile.json'):
                if (production/name).is_file():(state/name).write_bytes((production/name).read_bytes())
            config.write_text(json.dumps({'llm_base_url':'http://127.0.0.1:9/v1','llm_model':'offline-proof','llm_timeout':.2}))
            def start():
                nonlocal app,runtime
                with log_path.open('ab') as log:
                    app=subprocess.Popen(['python3',str(args.root/'phone-app.py'),'--root',str(args.root),
                        '--state-dir',str(state),'--config',str(config)],stdout=log,stderr=log)
                def ready():
                    nonlocal runtime
                    runtime=Path(json.loads((state/'runtime.json').read_text())['runtime'])
                    value=body();return value if value.get('active') and value.get('visible') else None
                wait(ready,30);request('face','sensors off');wait(lambda:voice()['recognizer_ready'],30)
                request('mind',{'command':'resume'})
                wait(lambda:voice()['state']=='idle' and not voice()['vocal']['quiet'] and voice()['vocal']['quiet_lease_ms']>100)
            try:
                start();check('fresh_profile_voice_off',body()['settings']['vocal_enabled'] is False)
                check('disabled_offer_is_silent',offer('curiosity').get('accepted') is False and not voice()['vocal']['active'])
                check('passive_sensors_default_off',not body()['settings']['passive_acoustic'] and not body()['settings']['passive_vision'])
                settings(vocal_enabled=True,vocal_volume=.2)
                saved=json.loads((state/'preferences.json').read_text())
                check('voice_setting_and_gain_persisted',saved['vocal_enabled'] and saved['vocal_volume']==.2)
                request('face','settings '+json.dumps({'operation':'open'}));time.sleep(.3)
                capture=request('face','capture');screenshot=args.output.with_suffix('.settings.png')
                screenshot.parent.mkdir(parents=True,exist_ok=True);screenshot.write_bytes(Path(capture['path']).read_bytes())
                report['settings_screenshot']=str(screenshot)
                request('face','settings '+json.dumps({'operation':'close'}))
                if vision_opted:
                    settings(passive_vision=True)
                    wait(lambda:body()['passive_visual']['available'],15)
                    time.sleep(1.5)
                    report['arrival_startup_visual']=body()['passive_visual']
                    check('arrival_camera_startup_does_not_greet',voice()['vocal']['accepted']==0 and body()['vocal_arrival']['offered']==0)
                    settings(passive_vision=False)
                    wait(lambda:not body()['perception']['active'])
                if passive_opted:settings(passive_acoustic=True);wait(passive_ready)
                request('face','metrics reset');sampled=resources();time.sleep(3)
                report['baseline_metrics']=body()['metrics'];report['baseline_resources']=resource_delta(sampled,resources())
                previous=voice()['vocal']['completed'];requests_before=request('mind',{'command':'status'})['director']['requests']
                first_started=time.monotonic();start_call('curiosity')
                check('ambient_gain_lower_than_direct',voice()['vocal']['gain']==.1)
                check('no_passive_recorder_during_call',no_passive() and not recorders())
                completed=wait(lambda:voice() if voice()['vocal']['completed']>previous else None,5)
                report['first_completion']=completed['vocal']
                check('real_paplay_completed_successfully',completed['vocal']['reason']=='Completed' and completed['vocal'].get('last_exit_code')==0)
                check('call_does_not_transcribe_or_count_conversation',completed['last_transcript']=='' and completed['turns_completed']==0 and clean_capture())
                check('vocal_call_adds_no_model_requests',request('mind',{'command':'status'})['director']['requests']==requests_before)
                check('ordinary_repeat_is_suppressed',offer('curiosity').get('accepted') is False)
                check('legacy_ambient_english_is_rejected',not request('voice',{'command':'ambient','episode_id':'old-sender','text':'Hello','expires_at':time.time()+8}).get('accepted'))
                if passive_opted:
                    settled=time.monotonic();wait(passive_ready)
                    report['completion_to_passive_ready_ms']=round((time.monotonic()-settled)*1000,2)
                # Respect the production global cooldown between the two contexts.
                while time.monotonic()-first_started<12.3:time.sleep(.05)
                request('face','metrics reset');sampled=resources();start_call();time.sleep(1.5)
                report['active_audio_metrics']=body()['metrics'];report['active_audio_resources']=resource_delta(sampled,resources())
                active=report['active_audio_metrics'];baseline=report['baseline_metrics']
                check('short_audio_frame_pacing_within_tolerance',active['fps']>=57 and active['frame_ms_p95']<=baseline['frame_ms_p95']+2)
                started=time.monotonic();request('voice',{'command':'begin'})
                wait(lambda:voice()['capturing'],3);current=voice()
                report['ptt_preemption_ms']=round((time.monotonic()-started)*1000,2)
                report['ptt_tail_discard_bytes']=current['vocal']['capture_discard_bytes']
                check('ptt_preempts_call_with_single_real_recorder',not current['vocal']['active'] and not current['acoustic']['active'] and len(recorders())==1)
                request('voice',{'command':'cancel'})
                check('ptt_cancel_discards_audio_before_transcription',voice()['last_transcript']=='' and clean_capture())
                stop();start();check('voice_enable_survives_relaunch',body()['settings']['vocal_enabled'] and body()['settings']['vocal_volume']==.2)
                start_call();settings(vocal_enabled=False);wait(lambda:not voice()['vocal']['active'])
                check('disable_cancels_active_call',not body()['settings']['vocal_enabled'])
                settings(vocal_enabled=True);stop();start();start_call()
                request('mind',{'command':'quiet','minutes':1});wait(lambda:not voice()['vocal']['active'])
                check('mind_quiet_cancels_active_call',voice()['vocal']['reason']=='Quiet')
                stop();start();start_call('curiosity');started=time.monotonic();request('face','visibility off')
                wait(lambda:not voice()['vocal']['active']);report['background_preemption_ms']=round((time.monotonic()-started)*1000,2)
                check('background_releases_output_and_microphone',not voice()['capturing'] and no_passive() and not recorders())
                request('face','visibility on');wait(lambda:body()['active'] and body()['visible']);stop();start();start_call()
                request('voice',{'command':'session_start'})
                check('camera_session_preempts_call',not voice()['vocal']['active'] and voice()['session'] is not None)
                wait(lambda:body()['camera']['ready'],10)
                report['camera_session_metrics']=voice()['session_metrics']
                check('camera_priority_trial_has_no_transcribed_utterance',report['camera_session_metrics']['utterances']==0)
                request('voice',{'command':'session_close'})
                check('camera_close_releases_capture_without_retained_frame',voice()['session'] is None and not voice()['capturing'] and clean_capture())
                check('all_calls_remain_model_independent',voice()['turns_completed']==0 and voice()['last_transcript']=='')
                report['final_metrics']=body()['metrics'];report['last_vocal']=voice()['vocal']
                stop();start();previous=voice()['vocal']['completed'];start_call('surprise')
                completed=wait(lambda:voice() if voice()['vocal']['completed']>previous else None,5)
                report['surprise_completion']=completed['vocal']
                check('surprise_master_completes_with_bounded_first_variation',completed['vocal']['last_exit_code']==0 and
                      completed['vocal']['gain']==.1 and completed['vocal']['variation_gain']==1.)
                check('surprise_repeat_is_suppressed',offer('surprise').get('accepted') is False)
                # An explicitly injected conversation fixture verifies retained
                # English TTS with the model unreachable; no recorded words used.
                accepted_before=voice()['vocal']['accepted'];request('voice',{'command':'text','text':'Hello Pip'})
                speaking=wait(lambda:voice() if voice()['state']=='speaking' else None,30)
                report['explicit_tts']={'fixture_injected':True,'engine':speaking['tts'].get('engine'),
                                        'audio_seconds':speaking['tts'].get('audio_seconds')}
                finished=wait(lambda:voice() if voice()['turns_completed']==1 else None,30)
                check('explicit_english_fallback_completes_real_playback',bool(finished['last_reply']) and finished['vocal']['accepted']==accepted_before and clean_capture())
            finally:
                stop()
                if log_path.exists():report['diagnostic_log_tail']=log_path.read_text(errors='replace')[-5000:]
    except Exception as error:report['errors'].append(type(error).__name__+': '+str(error))
    finally:
        stop();report['checks']['production_character_and_settings_unchanged']=fingerprints()==before
        if args.restore_installed:
            with Path('/tmp/pip-phone-app.log').open('ab') as log:
                restored=subprocess.Popen(['python3',str(installed/'phone-app.py'),'--root',str(installed)],
                    stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
            report['restored_pid']=restored.pid
    report['passed']=not report['errors'] and all(report['checks'].values())
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'passed':report['passed'],'checks':len(report['checks']),'errors':report['errors']}),flush=True)
    return int(not report['passed'])


if __name__=='__main__':raise SystemExit(main())
