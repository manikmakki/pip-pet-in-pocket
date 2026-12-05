#!/usr/bin/env python3
"""Isolated Fairphone object-play proof. Stop normal Pip before running.

The candidate personality must have quiet hours disabled. Passive sensors stay
off. Native presentation injections test ownership separately from natural play;
they are not claimed as physical touch or naturally achieved accomplishments.
No captured sensor content, transcripts or character data enter the report.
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
    parser.add_argument('--contracts-only',action='store_true',help='Debug presentation/audio without repeating the natural-start trial')
    parser.add_argument('--objects',action='store_true',help='Run each real local controller against native gaze in isolated state')
    args=parser.parse_args();root=args.root.resolve()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    production=Path.home()/'.local/state/pip-phone'
    installed=Path.home()/'.local/share/pip-companion'
    protected=('character/state.json','character/state.json.bak','preferences.json',
               'feedback.json','purr-profile.json','calibration.json')
    def fingerprints():
        return {name:hashlib.sha256((production/name).read_bytes()).hexdigest()
                if (production/name).is_file() else None for name in protected}
    before=fingerprints()
    report=dict(isolated=True,model_disabled=True,passive_sensors=False,natural_trial=not args.contracts_only,legacy_preferences=True,
                physical_touch_verified=False,audible_quality_verified=False,
                sustained_power_thermal_verified=False,checks={},errors=[])
    app=None;runtime=None;sequence=0
    def check(name,value):
        report['checks'][name]=bool(value)
        print(json.dumps({'check':name,'passed':bool(value)}),flush=True)
        if not value:raise AssertionError(name)
    def request(peer,message,require_ok=True):
        nonlocal sequence
        sequence+=1;client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
        local=runtime/f'firefly-proof-{sequence}';client.bind(str(local));client.settimeout(2)
        try:
            client.sendto(message.encode() if isinstance(message,str) else json.dumps(message).encode(),str(runtime/(peer+'.sock')))
            result=json.loads(client.recv(65536))
            if require_ok and not result.get('ok'):raise RuntimeError(str(result))
            return result
        finally:client.close();local.unlink(missing_ok=True)
    def body():return request('face','status')
    def mind():return request('mind',{'command':'independent'})['independent']
    def voice():return request('voice',{'command':'status'})
    def settings(**fields):return request('face','settings '+json.dumps(dict(operation='configure',**fields)))
    def wait(fn,seconds=10):
        until=time.monotonic()+seconds
        while time.monotonic()<until:
            try:
                result=fn()
                if result:return result
            except (OSError,ValueError,KeyError):pass
            if app and app.poll() is not None:raise RuntimeError('Isolated app exited')
            time.sleep(.04)
        try:
            s=request('mind',{'command':'status'})
            report['timeout_state']={'vocal':voice()['vocal'],'quiet_hours':s['continuity']['quiet_hours'],
                'quiet_until':s['continuity']['quiet_until'],'body_voice_state':body()['voice_state'],
                'independent':mind(),'attention_touching':s['attention'].get('touching'),
                'body':{k:v for k,v in body().items() if k in ('touching','expression','activity_active','visual_active','following_hand','settings','independent','interaction_revision','interaction_at','presentation','active','visible')},
                'mind_log_tail':log.read_text()[-3000:]}
        except Exception as error:report['timeout_diagnostic_error']=str(error)
        raise TimeoutError('Device condition timed out')
    def stop():
        if app and app.poll() is None:
            app.terminate()
            try:app.wait(timeout=12)
            except subprocess.TimeoutExpired:app.kill();app.wait()
    def resources():
        values={}
        children=Path(f'/proc/{app.pid}/task/{app.pid}/children').read_text().split()
        for pid in children:
            try:
                command=Path(f'/proc/{pid}/cmdline').read_bytes()
                role='face' if b'phone-face' in command else 'mind' if b'/mind.py\0' in command else 'voice' if b'/voice.py\0' in command else None
                if role:
                    fields=Path(f'/proc/{pid}/stat').read_text().split(') ',1)[1].split()
                    values[role]={'pid':pid,'ticks':int(fields[11])+int(fields[12]),
                                 'rss_kib':int(fields[21])*os.sysconf('SC_PAGE_SIZE')/1024}
            except FileNotFoundError:pass
        return {'at':time.monotonic(),'processes':values}
    def resource_delta(before_sample):
        after=resources();elapsed=after['at']-before_sample['at'];result={}
        for role,current in after['processes'].items():
            previous=before_sample['processes'].get(role)
            if previous and previous['pid']==current['pid']:
                result[role]={'cpu_percent_one_core':round((current['ticks']-previous['ticks'])/os.sysconf('SC_CLK_TCK')/elapsed*100,2),
                              'rss_kib':current['rss_kib']}
        return {'seconds':round(elapsed,3),'processes':result}
    def interrupted(signum,_):raise InterruptedError('Signal '+str(signum))
    for signum in (signal.SIGTERM,signal.SIGINT):signal.signal(signum,interrupted)
    temp=tempfile.TemporaryDirectory(prefix='pip-firefly-proof-');directory=temp.name
    try:
        base=Path(directory);state=base/'state';state.mkdir();config=base/'config.json';log=base/'app.log'
        # Upgrade from the existing v1 preference schema, before this toggle
        # existed. Missing must mean the owner's chosen default: on.
        (state/'preferences.json').write_text(json.dumps(dict(version=1,passive_vision=False,
            passive_acoustic=False,vocal_enabled=False,vocal_volume=.2)))
        config.write_text(json.dumps(dict(llm_base_url='http://127.0.0.1:9/v1',llm_model='offline-proof',director='none')))
        def start():
            nonlocal app,runtime
            with log.open('ab') as output:
                app=subprocess.Popen(['python3',str(root/'phone-app.py'),'--root',str(root),
                    '--state-dir',str(state),'--config',str(config)],stdout=output,stderr=output)
            def ready():
                nonlocal runtime
                runtime=Path(json.loads((state/'runtime.json').read_text())['runtime'])
                value=body();return value if value.get('active') and value.get('visible') else None
            wait(ready,20);request('face','sensors off')
            wait(lambda:voice()['state']=='idle',35)
        start();first=body()
        first_identity=request('mind',{'command':'status'})['continuity']['identity']
        check('default_on_and_sensors_off',first['settings']['independent_enabled'] and
              not first['settings']['passive_vision'] and not first['settings']['passive_acoustic'])
        check('legacy_preference_migration',not first['settings']['error'] and
              'independent_enabled' not in json.loads((state/'preferences.json').read_text()))
        request('mind',{'command':'resume'})
        settings(independent_enabled=False)
        time.sleep(.5);request('face','metrics reset');sample=resources();time.sleep(3)
        report['baseline_metrics']=body()['metrics']
        report['baseline_resources']=resource_delta(sample)
        if not args.contracts_only:
            settings(independent_enabled=True)
            wait(lambda:body()['independent']['active'],65)
            natural=body();initial=mind()
            time.sleep(.08)  # Let the first accepted scene reach the Qt render thread.
            capture=request('face','capture')
            args.output.with_suffix('.firefly.png').write_bytes(Path(capture['path']).read_bytes())
            check('natural_play_without_director',initial['counts']['starts']>=1 and natural['activity_active'] and
                  request('mind',{'command':'status'})['director']['kind']=='none')
            check('natural_play_without_capture',not natural['perception']['active'] and not voice()['capturing'] and not voice()['acoustic']['active'])
            report['natural_start']=initial
            # This controlled touch is explicitly nonphysical and cannot train Pip.
            previous_id=natural['independent']['id']
            request('face','touch down 240 160')
            check('native_touch_preempts_immediately',not body()['activity_active'] and body()['independent']['visible'])
            until=time.monotonic()+1
            while time.monotonic()<until:
                value=body()
                if not value['independent']['visible']:raise AssertionError('Object disappeared during touch')
                time.sleep(.06)
            check('touch_keeps_world_visible',body()['independent']['visible'])
            request('face','touch up 240 160')
            resumed=wait(lambda:body() if body()['activity_active'] else None,12)
            check('valid_activity_resumes',resumed['independent']['id']==previous_id and mind()['counts']['resumed']>=1)
            if (root/'development.py').exists():
                wait(lambda:sum(v['evidence'] for v in request('mind',{'command':'development'})['state']['activities'].values())>0,35)
                check('natural_acknowledged_bout_teaches',True)
            request('mind',{'command':'quiet','minutes':1})
            after_quiet=body();after_world=mind()
            report['quiet_boundary']={'activity_active':after_quiet['activity_active'],
                'independent':after_quiet['independent'],'world':after_world}
            check('quiet_clears_play_immediately',not after_quiet['activity_active'] and not after_quiet['independent']['visible'] and after_world['activity'] is None)
            time.sleep(1)
            check('quiet_does_not_restart',not body()['activity_active'] and mind()['activity'] is None)
        else:request('mind',{'command':'quiet','minutes':1})
        development_before=request('mind',{'command':'development'})['state'] if (root/'development.py').exists() else None
        settings(independent_enabled=False);stop();start()
        if development_before is not None:
            check('development_survives_restart',request('mind',{'command':'development'})['state']==development_before)
            check('learning_disable',not request('mind',{'command':'development_learning','enabled':False})['enabled'])
            check('learning_reenable',request('mind',{'command':'development_learning','enabled':True})['enabled'])
        check('off_switch_persists',body()['settings']['independent_enabled'] is False)
        check('identity_persists',json.loads((state/'character/state.json').read_text())['id']==first_identity)
        # Presentation contract: no model or sensor observation is injected.
        settings(independent_enabled=True);request('mind',{'command':'quiet','minutes':1})
        revision=body()['interaction_revision'];seq=0
        def offer(phase='track',rev=None,outcome='',**changes):
            nonlocal seq
            seq+=1
            packet=dict(active=True,at=time.monotonic(),id='isolated-native-proof',seq=seq,
                interaction_revision=revision if rev is None else rev,phase=phase,phase_age=0.,
                position=[.25,-.8],velocity=[.18,0],gaze=[.25,-.8],aim=[.25,-.8],outcome_id=outcome)
            packet.update(changes)
            return request('face','activity '+json.dumps(packet),False)
        check('fresh_presentation_accepted',offer()['accepted'])
        request('face','metrics reset');sample=resources()
        until=time.monotonic()+4
        while time.monotonic()<until:offer();time.sleep(.08)
        report['activity_metrics']=body()['metrics']
        report['activity_resources']=resource_delta(sample)
        active=report['activity_metrics'];baseline=report['baseline_metrics']
        check('frame_pacing_within_tolerance',active['fps']>=57 and active['frame_ms_p95']<=baseline['frame_ms_p95']+2)
        paused=offer(active=False,visible=True,velocity=[0,0])
        check('paused_world_has_no_attention',paused['presented'] and not paused['accepted'] and
              body()['independent']['visible'] and not body()['activity_active'] and not body()['independent']['event'])
        invalid=offer('caught',active=False,visible=True,velocity=[0,0],outcome='invalid-paused-outcome')
        check('paused_world_cannot_commit_outcome',not invalid.get('presented') and not invalid['accepted'])
        time.sleep(.45)
        check('paused_owner_lease_expires',not body()['independent']['visible'])
        check('active_owner_can_resume',offer()['accepted'])
        request('face','settings '+json.dumps({'operation':'open'}))
        check('settings_revoke_play',not body()['activity_active'] and not body()['independent']['visible'] and not offer()['accepted'])
        capture=request('face','capture')
        screenshot=args.output.with_suffix('.settings.png');screenshot.write_bytes(Path(capture['path']).read_bytes())
        request('face','settings '+json.dumps({'operation':'close'}));time.sleep(.4)
        check('old_interaction_revision_rejected',not offer()['accepted'])
        revision=body()['interaction_revision']
        check('new_revision_can_resume',offer()['accepted'])
        check('stale_packet_rejected',not offer(at=time.monotonic()-2).get('ok'))
        time.sleep(.45)
        check('stalled_owner_expires',not body()['activity_active'] and not body()['independent']['visible'])
        request('face','voice_state '+json.dumps({'state':'thinking','message':'Isolated proof'}))
        check('deliberate_voice_owns_face',not body()['activity_active'] and not body()['independent']['visible'] and not offer()['accepted'])
        request('face','voice_state '+json.dumps({'state':'idle','message':''}));request('face','idle');time.sleep(.3)
        revision=body()['interaction_revision']
        request('mind',{'command':'resume'});wait(lambda:not voice()['vocal']['quiet'])
        settings(vocal_enabled=True,vocal_volume=.2)
        check('caught_presentation_accepted',offer('caught',outcome='isolated-catch')['accepted'])
        started=time.monotonic()
        result=request('voice',dict(command='vocal',call='playfulness',source='activity',activity_id='isolated-native-proof',
            event_id='isolated-catch',triggered_at=started,expires_at=started+.35))
        report['playfulness_offer']=result
        report['playfulness_context']={'vocal':voice()['vocal'],'native':body()['independent'],
                                        'settings':body()['settings']}
        check('existing_playfulness_playback',result.get('accepted'))
        completed=voice()['vocal']['completed']
        until=time.monotonic()+1.6
        while time.monotonic()<until:offer('caught',outcome='isolated-catch');time.sleep(.08)
        last=voice()['vocal'];report['playfulness']=last
        check('real_player_completed',last['completed']>completed and last['last_exit_code']==0)
        check('no_spoken_turn_or_capture',voice()['turns_completed']==0 and not voice()['capturing'])
        before_background=body()['interaction_revision']
        request('face','visibility off')
        # The compositor delivers deactivation/exposure asynchronously to hide().
        # Wait for that event to revoke ownership before checking the result.
        wait(lambda:not body()['visible'] and body()['interaction_revision']>before_background)
        check('background_clears_play',not body()['activity_active'] and not body()['independent']['visible'])
        request('face','visibility on');wait(lambda:body()['active'])
        check('background_rejects_old_revision',not offer()['accepted'])
        settings(independent_enabled=False)
        check('disabled_rejects_presentation',not offer()['accepted'])
        if args.objects:
            import sys
            sys.path.insert(0,str(root))
            from independent import IndependentActivities
            settings(independent_enabled=True,vocal_enabled=False)
            request('mind',{'command':'session_start','session_id':'isolated-object-proof'})
            request('face','idle');time.sleep(.5)
            report['object_controllers']={};report['object_metrics']={}
            for family,seed in (('firefly',4),('pebbles',4),('ball',3)):
                request('face','metrics reset')
                started=time.monotonic();controller=IndependentActivities(seed,started,families=[family])
                controller.next_start=started  # Test driver only; ordinary selection was tested above.
                captured=False;last_packet=None;poses=set();interrupted=False;paused_frames=0;resumed=False
                interruption_id=None
                deadline=started+35
                while time.monotonic()<deadline:
                    current=body();now=time.monotonic();packet=controller.tick(now,current)
                    if packet['active'] or packet.get('visible'):
                        response=request('face','activity '+json.dumps(packet))
                        controller.presented(response,time.monotonic())
                        if packet['active']:last_packet=packet;poses.add(packet['phase'])
                        if interrupted and controller.suspended_at is not None and response.get('presented'):
                            value=body()
                            if not value['independent']['visible'] or value['activity_active'] or value['independent']['event']:
                                raise AssertionError(family+' paused world lost visibility or took attention')
                            paused_frames+=1
                            if paused_frames==2:
                                capture=request('face','capture')
                                args.output.with_suffix('.'+family+'-reaction.png').write_bytes(Path(capture['path']).read_bytes())
                        if interrupted and controller.counts['resumed'] and response.get('accepted'):
                            resumed=packet['id']==interruption_id
                        if not captured and now-started>.4 and response.get('accepted'):
                            capture=request('face','capture')
                            args.output.with_suffix('.'+family+'.png').write_bytes(Path(capture['path']).read_bytes())
                            captured=True
                        if captured and not interrupted and now-started>.9:
                            interruption_id=packet['id']
                            # A blink can briefly decline ambient offers. Keep the
                            # real controller running and retry at the next tick.
                            if request('face','offer surprised .8 0 0')['accepted']:
                                check(family+'_environmental_offer_accepted',True)
                                value=body()
                                check(family+'_object_survives_immediate_reaction',value['independent']['visible'] and not value['activity_active'])
                                interrupted=True
                        elif interrupted and controller.suspended_at is not None and not body()['independent']['visible']:
                            raise AssertionError(family+' object blinked out during reaction')
                    if controller.counts['starts'] and controller.world is None:break
                    time.sleep(.06)
                report['object_metrics'][family]=body()['metrics']
                request('face','activity '+json.dumps({'active':False,'at':time.monotonic()}))
                report['object_controllers'][family]=controller.status(trace=True)
                check(family+'_real_gaze_progression',controller.counts['starts']==1 and captured and len(poses)>=3)
                if family=='firefly':check('firefly_actual_attempt',controller.counts['catches']+controller.counts['misses']>0)
                elif family=='pebbles':check('pebbles_actual_clear',controller.counts['cleared']>0)
                else:
                    check('ball_actual_nudge',controller.counts['nudges']>0)
                    check('ball_actual_bounce',controller.counts['bounces']>0)
                check(family+'_bounded_termination',controller.world is None)
                check(family+'_visible_pause_and_same_world_resume',paused_frames>=3 and resumed)
            check('voice_survives_object_captures',voice()['state']=='idle')
            settings(independent_enabled=False)
            request('mind',{'command':'session_close'})
        request('mind',{'command':'flush'})
        saved=json.loads((state/'character/state.json').read_text())
        check('virtual_physics_not_persisted','firefly' not in json.dumps({k:v for k,v in saved.items() if k!='development'}) and sum(saved['counts'].values())==0)
        if development_before is not None:
            check('synthetic_touch_does_not_teach_social',all(v['evidence']==0 for v in saved['development']['social'].values()))
        check('no_retained_sensor_content',not any(runtime.glob('*.pcm')) and not any(runtime.glob('*.wav')) and not any(runtime.glob('frame-*.jpg')))
        report['final_independent']=mind()
        stop()
    except Exception as error:
        report['errors'].append(f'{type(error).__name__}: {error}')
    finally:
        stop()
        diagnostic=Path(directory)/'state/last-session.json'
        if diagnostic.exists():
            services=json.loads(diagnostic.read_text())
            report['service_exit']={k:v['returncode'] for k,v in services.items()}
            report['mind_log_tail']=services.get('mind',{}).get('log_tail','')[-4000:]
        temp.cleanup()
        report['checks']['protected_state_unchanged']=before==fingerprints()
        report['passed']=not report['errors'] and all(report['checks'].values())
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2)+'\n')
        if args.restore_installed:
            subprocess.Popen(['python3',str(installed/'phone-app.py'),'--root',str(installed)],
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    print(json.dumps({'passed':report['passed'],'errors':report['errors'],'checks':len(report['checks'])}),flush=True)
    return int(not report['passed'])


if __name__=='__main__':raise SystemExit(main())
