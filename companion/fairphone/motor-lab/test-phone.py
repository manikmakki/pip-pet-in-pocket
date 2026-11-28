#!/usr/bin/env python3
"""Real motor lab controls, pointer routing, bounds, persistence, and handover."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--motor-trace',type=Path,help='Optional externally captured, narrowly filtered system-bus trace');args=parser.parse_args()
    runtime=Path('/run/user')/str(os.getuid());production=Path.home()/'.local/state/pip-phone/character/state.json'
    report={'isolated_settings':True,'checks':{},'errors':[]};app=None;serial=0;remembered=json.loads(production.read_text())
    with tempfile.TemporaryDirectory(prefix='pip-motor-lab-test-') as directory:
        state=Path(directory)
        monitor_log=open(state/'motor-dbus.log','w+')
        monitor=subprocess.Popen(['dbus-monitor','--system',"type='method_call',interface='com.lomiri.hfd.Vibrator'"],stdout=monitor_log,stderr=subprocess.DEVNULL)
        time.sleep(.2)
        def request(command,**values):
            nonlocal serial
            serial+=1;client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);local=runtime/('motor-test-'+str(os.getpid())+'-'+str(serial)+'.sock')
            client.bind(str(local));client.settimeout(2)
            try:
                client.sendto(json.dumps(dict(command=command,**values)).encode(),str(runtime/'pip-motor-lab.sock'));return json.loads(client.recv(65536))
            finally:client.close();local.unlink(missing_ok=True)
        def wait(predicate,seconds=15):
            deadline=time.monotonic()+seconds
            while time.monotonic()<deadline:
                try:
                    value=predicate()
                    if value:return value
                except (OSError,ValueError,KeyError):pass
                if app and app.poll() is not None:raise RuntimeError('Lab exited: '+str(app.returncode))
                time.sleep(.05)
            raise TimeoutError('Lab condition timed out')
        def launch():
            nonlocal app
            app=subprocess.Popen(['python3',str(args.root/'motor-lab.py'),'--state-dir',str(state)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            return wait(lambda:request('status') if (state/'runtime.json').exists() and request('status')['foreground'] else None)
        def quit_lab():
            request('quit');app.wait(timeout=8)
        def click(target):request('pointer',phase='press',target=target);request('pointer',phase='release',target=target)
        try:
            first=launch();request('tab',tab='manual');before=production.read_bytes();remembered=json.loads(before)
            report['capabilities']=first
            request('pointer',phase='press',target='hold-pad');time.sleep(.35)
            pressed=request('status');report['checks']['hold_pad_routes_to_real_effect']=pressed['holding'] and pressed['api_starts']>0
            begin=time.monotonic();request('pointer',phase='release',target='hold-pad')
            wait(lambda:not request('status')['running'],.1)
            released=request('status');report['release_ms']=(time.monotonic()-begin)*1000
            report['checks']['release_stops_under_100ms']=not released['holding'] and not released['running'] and report['release_ms']<100
            value=released['settings']['on_ms'];click('pulse-on-plus')
            report['checks']['on_time_plus_control']=request('status')['settings']['on_ms']==value+1
            click('advanced-toggle');report['checks']['advanced_controls_expand']=request('status')['advanced']
            request('view',advanced=True,scroll_y=900)
            capture=request('capture');args.output.with_name('motor-lab-advanced.png').write_bytes(Path(capture['path']).read_bytes())
            request('view',advanced=False,scroll_y=0)
            capture=request('capture');args.output.with_name('motor-lab.png').write_bytes(Path(capture['path']).read_bytes())
            request('set',settings={'mode':'continuous','intensity':.15,'max_hold_ms':1000})
            request('pointer',phase='press',target='hold-pad');time.sleep(1.15)
            report['checks']['missed_release_has_hard_limit']=not request('status')['holding'] and not request('status')['running']
            request('pointer',phase='release',target='hold-pad')
            request('set',settings={'mode':'continuous','intensity':0})
            count=request('status')['api_starts'];request('press');time.sleep(.15);request('release')
            report['checks']['zero_intensity_is_silent']=request('status')['api_starts']==count
            request('local_enabled',enabled=False);request('press')
            report['checks']['disabled_actuator_no_effect']=not request('status')['holding']
            request('local_enabled',enabled=True)
            request('set',settings={'mode':'continuous','intensity':.2,'max_hold_ms':5000})
            request('pointer',phase='press',target='hold-pad');request('pointer',phase='move',x=1,y=1)
            report['checks']['dragging_off_pad_stops']=not request('status')['holding']
            request('pointer',phase='release',x=1,y=1)
            request('press');click('stop-pad')
            report['checks']['stop_control_releases_effect']=not request('status')['holding']
            wait(lambda:not request('status')['running'],.1)
            report['checks']['stop_control_bounds_motor_tail']=not request('status')['running']
            invalid=request('set',settings={'on_ms':99999});report['checks']['invalid_settings_rejected']=not invalid['ok']
            request('set',settings={'mode':'pulses','on_ms':5,'off_ms':75,'group_count':3,'group_pause_ms':120,'intensity':.12,'max_hold_ms':1000})
            request('press');time.sleep(.6);trial=request('status');request('release')
            report['grouped_trial']=trial;report['checks']['grouped_pulses_execute']=trial['pulses']>=3 and trial['mean_interval_ms']>=75
            request('save');saved=json.loads((state/'settings.json').read_text());report['checks']['values_saved']=saved==request('status')['settings']
            report['checks']['production_checkpoint_untouched_while_lab_open']=production.read_bytes()==before
            report['preserved_character']={'id':remembered['id'],'counts':remembered['counts'],'sha256':hashlib.sha256(before).hexdigest()}
            quit_lab();launch()
            report['checks']['saved_values_reload']=request('status')['settings']==saved
            # Real foreground loss, without changing OS haptic preferences.
            request('set',settings={'mode':'continuous','intensity':.2,'max_hold_ms':5000});request('press')
            env=dict(os.environ,XDG_RUNTIME_DIR=str(runtime),DBUS_SESSION_BUS_ADDRESS='unix:path='+str(runtime/'bus'))
            started=time.monotonic();launcher=subprocess.Popen(['lomiri-app-launch','lomiri-system-settings'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                wait(lambda:not request('status')['foreground'],2)
                wait(lambda:not request('status')['running'],.6)
                status=request('status');report['foreground_stop_ms']=(time.monotonic()-started)*1000
                report['checks']['background_stops_motor']=not status['holding'] and not status['running'] and report['foreground_stop_ms']<1000
            finally:
                if launcher.poll() is None:launcher.terminate()
                try:launcher.wait(timeout=1)
                except subprocess.TimeoutExpired:launcher.kill();launcher.wait()
            quit_lab()
        except Exception as error:
            report['errors'].append(str(error))
            try:report['failure_status']=request('status')
            except Exception:pass
        finally:
            if app and app.poll() is None:
                try:request('quit');app.wait(timeout=5)
                except Exception:app.terminate();app.wait(timeout=5)
            monitor.terminate();monitor.wait(timeout=3);monitor_log.seek(0);calls=monitor_log.read();monitor_log.close()
            if args.motor_trace:calls=args.motor_trace.read_text()
            durations=[int(value) for value in re.findall(r'^\s+int32 (\d+)$',calls,re.M)]
            report['observed_motor_calls_ms']=durations
            report['checks']['actual_motor_service_calls']=len(durations)>=10 and 40 in durations and any(0<value<10 for value in durations)
            report['checks']['no_long_continuous_motor_calls']=bool(durations) and max(durations)<=40
        # Normal restoration can update timestamps, but never replace learning.
        until=time.monotonic()+10
        while time.monotonic()<until:
            file=Path.home()/'.local/state/pip-phone/runtime.json'
            if file.exists():break
            time.sleep(.1)
        after=json.loads(production.read_text())
        report['checks']['normal_identity_and_learning_restored']=after['id']==remembered['id'] and after['counts']==remembered['counts'] and after['preferences']==remembered['preferences']
    report['checks']['isolated_lab_settings_removed']=not state.exists();report['passed']=not report['errors'] and all(report['checks'].values())
    args.output.write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)


if __name__=='__main__':main()
