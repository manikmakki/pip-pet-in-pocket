#!/usr/bin/env python3
"""Real sensor registration/calibration/lifecycle and isolated body-store faults.

Uses only the Pip development package and ordinary controls. No simulated sensor
reading is fed to production, and no character checkpoint is edited. The recovery
stage restores the original body calibration; all stages restore preferences.
Physical room/handling stimuli and subjective output are separate owner checks.
"""
import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE='org.pipcompanion.android.test'
COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
SENSOR_TAG='org.pipcompanion.android.AndroidSensors'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial',required=True);parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--stage',required=True,choices=('live','lifecycle','recovery'))
    args=parser.parse_args();checks=[];original=None;calibration=None;original_policy=None
    def adb(*parts,data=None):
        p=subprocess.run(['adb','-s',args.serial,*parts],input=data,capture_output=True,timeout=25)
        if p.returncode:raise RuntimeError(p.stderr.decode(errors='replace') or p.stdout.decode(errors='replace'))
        return p.stdout
    def shell(*parts):return adb('shell',shlex.join(parts))
    def text(path):return shell('run-as',PACKAGE,'cat','files/'+path).decode()
    def read(path):return json.loads(text(path))
    def state():return read('body-status.json')
    def write(path,value):adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > files/'+path),data=value.encode())
    def record(label):
        checks.append(label);print('PASS',label,flush=True)
        args.output.with_suffix('.progress.json').write_text(json.dumps(dict(passed=False,stage=args.stage,checks=checks),indent=2)+'\n')
    def wait(fn,label,seconds=20):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            try:
                value=fn()
                if value:record(label);return value
            except (KeyError,ValueError,RuntimeError):pass
            time.sleep(.2)
        raise AssertionError(label+': timed out')
    def start():
        old=state().get('body_generation')
        shell('am','force-stop',PACKAGE);shell('am','start','-W','-n',COMPONENT)
        return wait(lambda:state() if state().get('body_generation')!=old and state().get('foreground') and state()['character'].get('preferences_ready') and state()['environment'].get('recovery') not in ('loading','failed_preserved') else None,'foreground character and independent environmental store ready')
    def center():
        s=state();v=list(map(float,s['viewport'].split(',')));o=list(map(float,s['view_origin'].split(',')))
        return round(o[0]+(v[0]+v[2])/2),round(o[1]+(v[1]+v[3])/2)
    def click(text=None,desc=None):
        shell('uiautomator','dump','/data/local/tmp/pip-sensors-ui.xml')
        root=ET.fromstring(shell('cat','/data/local/tmp/pip-sensors-ui.xml'))
        node=next((n for n in root.iter('node') if text is not None and n.attrib.get('text','').casefold()==text.casefold() or desc is not None and n.attrib.get('content-desc')==desc),None)
        if node is None:raise AssertionError('Missing control '+str(text or desc))
        x1,y1,x2,y2=map(int,re.findall(r'\d+',node.attrib['bounds']))
        shell('input','tap',str((x1+x2)//2),str((y1+y2)//2))
    def settings():
        if state()['settings']['open']:return
        x,y=center();shell('input','tap',str(x),str(y));click(desc='Settings')
        wait(lambda:state()['settings']['open'],'native Settings opens')
    def choose(key,label,enabled,default=False):
        if read('preferences.json').get(key,default)!=enabled:
            settings();click(text=label);click(text='Done')
            wait(lambda:read('preferences.json').get(key)==enabled,label+' choice saved')
    def service_active():
        value=shell('dumpsys','sensorservice').decode(errors='replace')
        args.output.with_suffix('.sensorservice.txt').write_text(value)
        return SENSOR_TAG in value.split('Previous Registrations:',1)[0]
    def registered():
        s=state();v=s['sensors']
        return s if v.get('light_registered') and v.get('accelerometer_registered') and v.get('requested') and v.get('observations_submitted',0)>5 else None
    def calibrated():
        s=state();b=s['environment']['context']['baselines']
        return s if set(b)=={'light','motion','tilt_x','tilt_y'} and all(v['ready'] for v in b.values()) else None
    result=None
    try:
        initial=start();original=read('preferences.json');identity=initial['character']['context']['identity']
        calibration=text('body/calibration.json')
        if 'environment-policy.json' in shell('run-as',PACKAGE,'ls','files/body').decode().splitlines():original_policy=text('body/environment-policy.json')
        choose('keep_screen_awake','Keep screen awake',True)
        choose('environment_enabled','Light and motion',True,default=True)
        s=wait(registered,'ordinary Android light and accelerometer register and deliver real samples')
        assert not s['environment']['simulated'] and s['environment']['rejected']==0
        assert set(s['environment']['observations'])=={'android.light','android.accelerometer'}
        record('physical source attribution uses Android bindings and rejects no valid data')
        if args.stage=='live':
            s=wait(calibrated,'steady physical observations calibrate all four body-local baselines',seconds=50)
            assert service_active();record('OS sensor service independently attributes active registrations to Pip')
            before=s['sensors'];time.sleep(2.5);after=state()['sensors']
            elapsed=after['elapsed_seconds']-before['elapsed_seconds'];rate=(after['accelerometer_samples']-before['accelerometer_samples'])/elapsed
            assert 5<=rate<=80,rate
            record('observed physical motion sample rate is bounded: '+str(round(rate,2))+' Hz')
            observation=s['environment']['observations']['android.accelerometer']
            assert observation['known'] and not observation['simulated']
            assert -1<=observation['value']['x']<=1 and -1<=observation['value']['y']<=1 and 0<=observation['value']['strength']<=1
            record('calibrated physical acceleration exposes normalized factual units')
            wrapper=wait(lambda:read('body/calibration.json') if len(read('body/calibration.json')['calibration']['baselines'])==4 else None,'separate atomic calibration snapshot contains four baselines',seconds=35)
            assert set(wrapper['calibration'])=={'version','counter','baselines'} and wrapper['hardware_signature']==s['environment']['hardware_signature']
            character=read('character/state.json');assert 'baselines' not in character and 'environment' not in character
            record('device calibration is excluded from the character checkpoint')
            settings();click(text='Sensor status')
            shell('uiautomator','dump','/data/local/tmp/pip-sensors-ui.xml')
            shown=ET.fromstring(shell('cat','/data/local/tmp/pip-sensors-ui.xml'))
            labels={n.attrib.get('text') for n in shown.iter('node')}
            assert {'Light: Ready','Motion: Ready'}<=labels
            args.output.with_suffix('.status.png').write_bytes(adb('exec-out','screencap','-p'))
            record('native Sensor status shows physical calibration readiness')
            click(text='Done');click(text='Done');wait(lambda:not state()['settings']['open'],'sensor status returns to ordinary Pip')
            choose('haptics_enabled','Touch purr',True,default=True)
            haptics=state()['sensors']['haptic_windows'];x,y=center()
            shell('input','swipe',str(x-250),str(y),str(x+250),str(y),'2200')
            wait(lambda:state()['sensors']['haptic_windows']>haptics,'real purr requests reach the independent self-vibration motion mask')
            assert state()['character']['context']['identity']==identity
            record('sensor and haptic processing retain the character identity')
        elif args.stage=='lifecycle':
            choose('environment_enabled','Light and motion',False,default=True)
            wait(lambda:not state()['sensors'].get('requested') and not state()['sensors'].get('light_registered') and not state()['sensors'].get('accelerometer_registered'),'disable unregisters both sensor listeners')
            assert not service_active();record('OS service has no Pip sensor connection after disable')
            assert all(not v['known'] and v['value'] is None for v in state()['environment']['observations'].values())
            record('disabled sources become unknown rather than observed zero or absence')
            start();assert not state()['character']['environment_enabled'];record('sensor disable survives process restart')
            choose('environment_enabled','Light and motion',True,default=True);wait(registered,'ordinary re-enable registers new physical sources')
            shell('input','keyevent','3')
            wait(lambda:not state()['foreground'] and not state()['sensors'].get('requested'),'Home revokes foreground sensor generation')
            wait(lambda:not service_active(),'OS service confirms both sensor listeners removed on Home')
            stopped=state()['environment']['observations'];assert all(not v['known'] for v in stopped.values())
            record('background discards factual source ownership')
            start();wait(registered,'new body resumes fresh physical samples')
            wait(calibrated,'retained calibration revalidates without inferred offline episodes',seconds=50)
            assert state()['character']['context']['identity']==identity
            record('body lifecycle keeps the same Pip character')
        else:
            shell('am','force-stop',PACKAGE)
            modified=json.loads(calibration);modified['hardware_signature']='different-test-body'
            write('body/calibration.json',json.dumps(modified));s=start()
            assert s['environment']['recovery']=='new_hardware'
            assert text('body/calibration.previous-body.json')==json.dumps(modified)
            assert s['character']['context']['identity']==identity
            record('different body signature preserves prior calibration and starts fresh without replacing Pip')
            shell('am','force-stop',PACKAGE);write('body/calibration.json','{broken-calibration')
            s=start();assert s['environment']['recovery']=='recovered_new'
            assert text('body/calibration.corrupt.json')=='{broken-calibration'
            assert s['environment'].get('storage_error') and s['character']['context']['identity']==identity
            record('corrupt optional calibration preserves evidence and leaves character recovery healthy')
            policy='{"version":1,"motion_peak_g":0}'
            shell('am','force-stop',PACKAGE);write('body/environment-policy.json',policy)
            s=start();assert s['environment'].get('storage_error')
            assert s['environment']['context']['policy']['motion_peak_g']==.22
            assert text('body/environment-policy.json.corrupt')==policy
            assert s['character']['context']['identity']==identity
            record('invalid body policy is preserved and falls back to bounded defaults')
            shell('am','force-stop',PACKAGE);shell('run-as',PACKAGE,'rm','-f','files/body/environment-policy.json')
        installed=shell('pm','path',PACKAGE).decode().strip().split(':',1)[1]
        result=dict(passed=True,stage=args.stage,checks=checks,apk_sha256=shell('sha256sum',installed).decode().split()[0],
            scope='Real sensor delivery/calibration and tested lifecycle/storage transitions; physical scene changes and resource/comfort review remain open')
    except Exception:
        try:args.output.with_suffix('.failure.json').write_text(json.dumps(state(),indent=2)+'\n')
        except Exception:pass
        raise
    finally:
        if original is not None:
            shell('am','force-stop',PACKAGE);write('preferences.json',json.dumps(original))
            if args.stage=='recovery' and calibration is not None:
                write('body/calibration.json',calibration)
                if original_policy is None:shell('run-as',PACKAGE,'rm','-f','files/body/environment-policy.json')
                else:write('body/environment-policy.json',original_policy)
            shell('am','start','-W','-n',COMPONENT)
        shell('rm','-f','/data/local/tmp/pip-sensors-ui.xml')
    args.output.write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':main()
