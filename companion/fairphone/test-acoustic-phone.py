#!/usr/bin/env python3
"""Isolated phone checks of real microphone ownership and local sound responses.

Stop normal Pip first. Captured PCM stays in memory: every push-to-talk trial is
cancelled before transcription. One short, locally synthesized utterance tests
self-speech exclusion. No model is reachable and no sensor content is retained.
Synthetic onset metadata checks the rendered response, not sound recognition.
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


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--restore-installed',action='store_true')
    args=parser.parse_args();args.root=args.root.resolve()
    installed=Path.home()/'.local/share/pip-companion'
    production=Path.home()/'.local/state/pip-phone'
    protected=['character/state.json','preferences.json','feedback.json','purr-profile.json','calibration.json']
    def fingerprints():
        return {name:hashlib.sha256((production/name).read_bytes()).hexdigest()
                if (production/name).is_file() else None for name in protected}
    before=fingerprints()
    report={'isolated':True,'model_unreachable':True,'sensor_content_recorded':False,
            'synthetic_speech_used':True,'synthetic_onset_metadata_used':True,
            'checks':{},'handoffs':[],'errors':[]}
    app=None;runtime=None;sequence=0
    def interrupted(signum,_):raise InterruptedError('Interrupted by signal '+str(signum))
    for signum in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(signum,interrupted)
    def check(name,passed):
        report['checks'][name]=bool(passed)
        print(json.dumps({'check':name,'passed':bool(passed)}),flush=True)
        if not passed:raise AssertionError(name)
    def request(peer,message,require_ok=True):
        nonlocal sequence
        sequence+=1;client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
        local=runtime/('sound-proof-'+str(sequence));client.bind(str(local));client.settimeout(2)
        try:
            client.sendto(message.encode() if isinstance(message,str) else json.dumps(message).encode(),
                          str(runtime/(peer+'.sock')))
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
    def children(pid):
        return [int(child) for child in Path(f'/proc/{pid}/task/{pid}/children').read_text().split()]
    def command_name(pid):
        try:return Path(Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')[0].decode()).name
        except (OSError,ValueError):return ''
    def voice_pid():
        return next(pid for pid in children(app.pid)
                    if b'/voice.py\0' in Path(f'/proc/{pid}/cmdline').read_bytes())
    def recorders():
        # Inspect only the isolated voice owner's process tree.
        pending=children(voice_pid());found=[]
        for _ in range(16):
            if not pending:break
            pid=pending.pop()
            if command_name(pid)=='parecord':found.append(pid)
            try:pending.extend(children(pid))
            except FileNotFoundError:pass
        return found
    def released(pid):
        try:return Path(f'/proc/{pid}/stat').read_text().split(') ',1)[1].split()[0]=='Z'
        except FileNotFoundError:return True
    def passive_ready():return voice()['acoustic']['active'] and len(recorders())==1
    def passive_stopped():return not voice()['acoustic']['active'] and not recorders()
    def no_sensor_files():
        return not any(runtime.glob('*.pcm')) and not any(runtime.glob('*.wav'))
    def stop():
        if app and app.poll() is None:
            app.terminate()
            try:app.wait(timeout=15)
            except subprocess.TimeoutExpired:app.kill();app.wait()
    try:
        with tempfile.TemporaryDirectory(prefix='pip-acoustic-proof-') as directory:
            base=Path(directory);state=base/'state';config=base/'config.json';log_path=base/'app.log'
            config.write_text(json.dumps({'llm_base_url':'http://127.0.0.1:9/v1',
                                         'llm_model':'offline-proof','llm_timeout':.2}))
            def start():
                nonlocal app,runtime
                with log_path.open('ab') as log:
                    app=subprocess.Popen(['python3',str(args.root/'phone-app.py'),'--root',str(args.root),
                        '--state-dir',str(state),'--config',str(config)],stdout=log,stderr=log)
                def ready():
                    nonlocal runtime
                    runtime=Path(json.loads((state/'runtime.json').read_text())['runtime'])
                    b=body();return b if b.get('active') and b.get('visible') else None
                wait(ready,30)
                request('face','sensors off')
                request('face','haptics '+json.dumps({'operation':'configure','enabled':False,'strength':.2}))
                wait(lambda:voice()['recognizer_ready'],30)
            try:
                start()
                check('default_sound_capture_off',not body()['settings']['passive_acoustic'] and passive_stopped())
                settings(passive_acoustic=True)
                wait(passive_ready)
                wait(lambda:body()['acoustic'].get('active'))
                check('real_passive_microphone_acquired',body()['acoustic']['available'])
                check('sound_opt_in_does_not_enable_camera',not body()['settings']['passive_vision'] and not body()['perception']['active'])
                time.sleep(1)
                check('idle_sound_stays_local',voice()['state']=='idle' and not voice()['capturing']
                      and voice()['last_transcript']=='' and voice()['turns_completed']==0 and no_sensor_files())
                for trial in range(3):
                    wait(passive_ready);old=recorders()[0];started=time.monotonic()
                    request('voice',{'command':'begin'})
                    elapsed=(time.monotonic()-started)*1000
                    wait(lambda:len(recorders())==1,2)
                    time.sleep(.15)
                    explicit=recorders();current=voice()
                    check('ptt_handoff_'+str(trial+1),released(old) and len(explicit)==1 and explicit[0]!=old
                          and current['capturing'] and not current['acoustic']['active'])
                    # Cancel rather than release: real captured PCM is discarded before STT.
                    request('voice',{'command':'cancel'});resumed=time.monotonic()
                    wait(passive_ready)
                    report['handoffs'].append({'begin_command_response_ms':round(elapsed,2),
                                              'cancel_to_passive_ready_ms':round((time.monotonic()-resumed)*1000,2)})
                    check('cancel_discards_untranscribed_audio_'+str(trial+1),voice()['last_transcript']=='' and no_sensor_files())
                old=recorders()[0]
                reply=request('voice',{'command':'ambient','episode_id':'synthetic-self-speech',
                    'expires_at':time.time()+8,'text':'Hmm.'})
                check('synthetic_local_speech_started',reply.get('accepted'))
                check('self_speech_releases_passive_microphone',released(old) and passive_stopped())
                wait(lambda:voice()['state']=='speaking',15)
                check('no_passive_recorder_during_real_playback',passive_stopped())
                wait(passive_ready,15)
                check('self_speech_cleanup_and_resume',voice()['last_transcript']=='' and no_sensor_files())
                old=recorders()[0];started=time.monotonic();request('face','visibility off')
                wait(passive_stopped)
                report['background_release_ms']=round((time.monotonic()-started)*1000,2)
                check('background_releases_real_recorder',released(old))
                request('face','visibility on');wait(lambda:body()['active'] and body()['visible']);wait(passive_ready)
                check('foreground_resumes_opted_in_sound',body()['settings']['passive_acoustic'])
                stop();start();wait(passive_ready)
                check('sound_opt_in_survives_relaunch',body()['settings']['passive_acoustic'])
                # Exercise the actual rendered response with explicitly synthetic onset metadata.
                request('face','idle')
                def onset():
                    return request('face','acoustic_event '+json.dumps({'at':time.monotonic(),'strength':.7}))['accepted']
                wait(onset,8)
                wait(lambda:abs(body()['head_tilt'])>.01,2)
                check('synthetic_onset_reaches_procedural_tilt',abs(body()['head_tilt'])<=.18)
                check('synthetic_repeated_onset_is_rate_limited',not onset())
                stale=request('face','acoustic_event '+json.dumps({'at':time.monotonic()-2,'strength':.7}),False)
                check('stale_acoustic_event_rejected',not stale['ok'])
                time.sleep(3.2)
                request('face','idle')
                request('face','settings '+json.dumps({'operation':'open'}))
                check('settings_overlay_suppresses_acoustic_response',not onset())
                request('face','settings '+json.dumps({'operation':'close'}))
                wait(onset,.5)
                check('acoustic_response_available_after_overlay_closes',True)
                old=recorders()[0];deadline=time.monotonic()+.7
                request('voice',{'command':'acoustic_suppress','until':deadline})
                check('own_sound_suppression_releases_real_recorder',released(old) and passive_stopped())
                time.sleep(.3)
                check('suppression_holds_recorder_closed',passive_stopped())
                wait(passive_ready)
                old=recorders()[0];started=time.monotonic();settings(passive_acoustic=False)
                wait(passive_stopped)
                report['opt_out_release_ms']=round((time.monotonic()-started)*1000,2)
                check('opt_out_releases_real_recorder',released(old))
                stop();start()
                check('sound_opt_out_survives_relaunch',not body()['settings']['passive_acoustic'] and passive_stopped())
                settings(passive_acoustic=True);wait(passive_ready)
                preference=state/'preferences.json';preference.unlink();preference.mkdir()
                failed=request('face','settings '+json.dumps({'operation':'configure','passive_acoustic':False}),False)
                wait(passive_stopped)
                check('failed_preference_save_still_stops_real_capture',not failed['ok'] and not body()['settings']['passive_acoustic'])
                preference.rmdir();settings(passive_acoustic=False)
                check('no_sensor_audio_or_transcript_retained',no_sensor_files() and voice()['last_transcript']=='')
                report['presentation']={key:body()['metrics'][key] for key in ('fps','frame_ms_p95')}
                settings(passive_acoustic=True);wait(passive_ready)
                owner=voice_pid();old=recorders()[0]
                try:
                    os.kill(owner,signal.SIGSTOP)
                    started=time.monotonic()
                    settings(passive_acoustic=False)
                    try:wait(lambda:released(old),1.5);closed=True
                    except TimeoutError:closed=False
                    report['stalled_owner_opt_out_release_ms']=round((time.monotonic()-started)*1000,2)
                    check('opt_out_releases_capture_even_with_stalled_voice_owner',closed)
                    wait(lambda:not body()['acoustic']['active'] and not body()['acoustic']['available'],3)
                    check('stale_sound_status_does_not_claim_active_capture',True)
                finally:os.kill(owner,signal.SIGCONT)
                settings(passive_acoustic=True);wait(passive_ready)
                owner=voice_pid();old=recorders()[0];os.kill(owner,signal.SIGKILL)
                wait(lambda:released(old),2)
                check('voice_crash_cannot_orphan_passive_recorder',True)
                wait(lambda:not body()['acoustic']['active'] and not body()['acoustic']['available'],3)
                check('voice_failure_keeps_face_available_with_sound_off',body()['ok'] and body()['active'])
            finally:
                stop()
    except Exception as error:
        report['errors'].append(type(error).__name__+': '+str(error))
    finally:
        stop()
        report['checks']['production_character_and_settings_unchanged']=fingerprints()==before
        if args.restore_installed:
            with Path('/tmp/pip-phone-app.log').open('ab') as log:
                restored=subprocess.Popen(['python3',str(installed/'phone-app.py'),'--root',str(installed)],
                    stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
            report['restored_pid']=restored.pid
    report['passed']=not report['errors'] and all(report['checks'].values())
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'passed':report['passed'],'checks':len(report['checks']),'errors':report['errors']}),flush=True)
    return int(not report['passed'])


if __name__=='__main__':raise SystemExit(main())
