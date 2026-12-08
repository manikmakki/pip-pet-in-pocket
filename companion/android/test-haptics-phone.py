#!/usr/bin/env python3
"""Exercise ordinary Android touch/vibrator controls on the fresh test profile.

No root, production character, microphone or camera access. Temporarily changes
the OS haptic feedback toggle and restores it and app preferences in finally.
Reports prove submissions and service attribution, not subjective motor feel.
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

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial',required=True);parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--stage',choices=('all','touch','controls','tuning'),default='all')
    args=parser.parse_args();checks=[];original=None;system=None;contact=None
    def adb(*parts):
        p=subprocess.run(['adb','-s',args.serial,*parts],capture_output=True,timeout=25)
        if p.returncode:raise RuntimeError(p.stderr.decode(errors='replace') or p.stdout.decode(errors='replace'))
        return p.stdout
    def shell(*parts):return adb('shell',shlex.join(parts))
    def read(path):return json.loads(shell('run-as',PACKAGE,'cat','files/'+path))
    def state():return read('body-status.json')
    def record(label):
        checks.append(label);print('PASS',label,flush=True)
        args.output.with_suffix('.progress.json').write_text(json.dumps(dict(passed=False,checks=checks),indent=2)+'\n')
    def wait(fn,label,seconds=15):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            try:
                result=fn()
                if result: record(label);return result
            except (KeyError,ValueError,RuntimeError):pass
            time.sleep(.2)
        raise AssertionError(label+': timed out')
    def start():
        old=state().get('body_generation')
        shell('am','force-stop',PACKAGE);shell('am','start','-W','-n',COMPONENT)
        return wait(lambda:state() if state().get('body_generation')!=old and state().get('foreground') and state()['character'].get('preferences_ready') else None,'fresh foreground runtime ready')
    def click(text=None,desc=None):
        shell('uiautomator','dump','/data/local/tmp/pip-haptics-ui.xml')
        root=ET.fromstring(shell('cat','/data/local/tmp/pip-haptics-ui.xml'))
        n=next((n for n in root.iter('node') if text is not None and n.attrib.get('text','').casefold()==text.casefold() or desc is not None and n.attrib.get('content-desc')==desc),None)
        if n is None:raise AssertionError('Missing control '+str(text or desc))
        x1,y1,x2,y2=map(int,re.findall(r'\d+',n.attrib['bounds']))
        shell('input','tap',str((x1+x2)//2),str((y1+y2)//2))
    def tuning():
        settings();click(text='Purr settings')
        shell('uiautomator','dump','/data/local/tmp/pip-haptics-ui.xml')
        root=ET.fromstring(shell('cat','/data/local/tmp/pip-haptics-ui.xml'))
        assert any(n.attrib.get('content-desc')=='Peak cadence (Hz)' for n in root.iter('node')),'Tuning dialog not ready'
    def center():
        s=state();v=list(map(float,s['viewport'].split(',')));o=list(map(float,s['view_origin'].split(',')))
        return round(o[0]+(v[0]+v[2])/2),round(o[1]+(v[1]+v[3])/2)
    def settings():
        if state()['settings']['open']:return
        x,y=center();shell('input','tap',str(x),str(y));click(desc='Settings')
        wait(lambda:state()['settings']['open'],'settings opens')
    def choose(key,label,enabled):
        if read('preferences.json').get(key,True if key=='haptics_enabled' else False)!=enabled:
            settings();click(text=label);click(text='Done')
            wait(lambda:read('preferences.json').get(key)==enabled,label+' choice durably saved')
    def stroke(seconds=2):
        nonlocal contact
        x,y=center();left=x-180;right=x+180
        command=f'input motionevent DOWN {left} {y}; '
        # All events pass through the same MotionEvent/native gesture path.
        command+=f'i=0; while [ "$i" -lt {int(seconds*9)} ]; do input motionevent MOVE {right} {y}; input motionevent MOVE {left} {y}; i=$((i+1)); done; input motionevent UP {left} {y}'
        contact=subprocess.Popen(['adb','-s',args.serial,'shell',command],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        return contact
    def finish():
        nonlocal contact
        if contact:
            _,err=contact.communicate(timeout=30)
            if contact.returncode:raise RuntimeError(err.decode(errors='replace'))
            contact=None
    def stable():
        # body-status is emitted every120 drawn frames, not on every worker tick.
        time.sleep(2.1);a=state()['haptics'].get('bursts',0);time.sleep(1.7);b=state()['haptics'].get('bursts',0)
        assert a==b,(a,b)
        return b
    def os_haptics(enabled):
        current=shell('settings','get','system','haptic_feedback_enabled').decode().strip()
        if current==str(int(enabled)):return
        previous=state().get('body_generation')
        shell('am','start','-W','-a','android.settings.SOUND_SETTINGS')
        shell('input','swipe','540','1850','540','650','400')
        click(text='Haptics and tones')
        click(text='System haptics')
        wait(lambda:shell('settings','get','system','haptic_feedback_enabled').decode().strip()==str(int(enabled)),'OS haptic choice changed through normal Settings')
        shell('am','start','-W','-n',COMPONENT)
        wait(lambda:state().get('foreground') and state().get('body_generation')!=previous and state()['character'].get('preferences_ready') and state()['haptics'].get('enabled'),'Pip foreground restored after OS setting')
    result=None
    try:
        system=shell('settings','get','system','haptic_feedback_enabled').decode().strip()
        s=start();original=read('preferences.json')
        choose('keep_screen_awake','Keep screen awake',True)
        choose('haptics_enabled','Touch purr',True)
        wait(lambda:state()['haptics'].get('available') and state()['haptics'].get('amplitude_control'),'ordinary Android vibrator and amplitude control available')
        assert state()['haptics']['system_allowed'],'Device silent/DND/haptic policy blocks test; do not bypass it'
        service_attribution=False
        if args.stage in ('all','touch'):
            before=state()['haptics'].get('bursts',0);stroke()
            wait(lambda:state()['haptics'].get('bursts',0)>before+3,'real stroke submits finite breathing pulses')
            finish();stable();record('release settles without further pulses')
            service=shell('dumpsys','vibrator_manager').decode(errors='replace')
            args.output.with_suffix('.vibrator.txt').write_text(service)
            service_attribution=PACKAGE in service
            record('Android vibrator service snapshot retained (completed history may be unavailable)')
            # Hold still after an actual stroke; lack of move renewals must expire.
            x,y=center();shell('input','motionevent','DOWN',str(x-180),str(y));shell('input','motionevent','MOVE',str(x+180),str(y))
            time.sleep(.8);stable();record('stationary contact cannot keep renewing stroke lease')
            shell('input','motionevent','UP',str(x+180),str(y))
            # Native production cap must latch while move events keep arriving.
            stroke(13)
            wait(lambda:state()['haptics'].get('phase')=='limit','continuous stroke reaches ten-second cap',seconds=18)
            a=state()['haptics']['bursts'];time.sleep(1.6);assert state()['haptics']['bursts']==a
            record('continued contact cannot rearm capped bout');finish()
            before=state()['haptics']['bursts'];stroke()
            wait(lambda:state()['haptics'].get('bursts',0)>before,'release and new contact rearm purr');finish()
        if args.stage in ('all','controls'):
            choose('haptics_enabled','Touch purr',False);before=stable();stroke();finish();assert stable()==before
            record('Touch purr off suppresses actual strokes')
            start();assert not state()['character']['haptics_enabled'];record('disabled preference survives process restart')
            choose('haptics_enabled','Touch purr',True)
            os_haptics(False)
            before=stable();stroke();finish();assert stable()==before;assert not state()['haptics']['system_allowed']
            record('OS haptic feedback off suppresses actual strokes')
            os_haptics(system=='1')
            wait(lambda:state()['haptics'].get('system_allowed'),'restored OS haptic policy reaches the current worker')
            before=state()['haptics'].get('bursts',0);stroke(4)
            wait(lambda:state()['haptics'].get('bursts',0)>before,'OS haptic policy restoration permits next contact')
            shell('input','keyevent','3');finish()
            stopped=wait(lambda:state() if not state().get('foreground') else None,'Home stops foreground body')
            time.sleep(.4)
            service=shell('dumpsys','vibrator_manager').decode(errors='replace')
            current=service.split('mCurrentVibration:',1)[-1].split('mNextVibration:',1)[0]
            assert PACKAGE not in current;record('background leaves no current Pip vibration in OS service')
        if args.stage in ('all','tuning'):
            start();tuning()
            capture=args.output.with_suffix('.settings.png');capture.write_bytes(adb('exec-out','screencap','-p'))
            record('native purr tuning controls open')
            before=state()['haptics'].get('bursts',0);click(text='Preview')
            wait(lambda:state()['haptics'].get('bursts',0)>before,'explicit tuning preview submits pulses')
            wait(lambda:not state()['haptics'].get('foreground') and 'phase' not in state()['haptics'],'preview worker teardown observed')
            stable();record('bounded tuning preview stops without further pulses')
            click(text='Apply');click(text='Done')
            wait(lambda:read('preferences.json').get('haptic_mode')=='breathing','breathing profile applies durably')
            expected=json.loads(subprocess.run(['node','-e',"console.log(JSON.stringify(require(process.argv[1]).validate({})))",str(Path(__file__).resolve().parent.parent/'fairphone/purr.js')],check=True,capture_output=True,text=True).stdout)
            assert read('preferences.json')['purr_profile']==original.get('purr_profile',expected)
            record('opening and applying controls preserves exact saved/default values')
            wait(lambda:not state()['settings']['open'],'settings closed after apply')
            tuning();shell('input','swipe','540','1600','540','750','400');click(text='Use original purr');click(text='Done')
            wait(lambda:read('preferences.json').get('haptic_mode')=='legacy','original purr mode saves')
            start();assert state()['character']['haptic_mode']=='legacy';record('original purr mode survives process restart')
        installed=shell('pm','path',PACKAGE).decode().strip().split(':',1)[1]
        digest=shell('sha256sum',installed).decode().split()[0]
        result=dict(passed=True,checks=checks,stage=args.stage,apk_sha256=digest,service_attribution=service_attribution,
                    scope='Physical MotionEvent-to-worker vibration submissions and public controls; actual motor actuation/subjective feel and sustained resource use remain unverified')
    except Exception:
        try:args.output.with_suffix('.failure.json').write_text(json.dumps(dict(state=state(),preferences=read('preferences.json')),indent=2)+'\n')
        except Exception:pass
        raise
    finally:
        if contact:
            contact.terminate();contact.wait(timeout=5)
        try:shell('input','motionevent','CANCEL','0','0')
        except RuntimeError:pass
        if original is not None:
            # Restore complete initial test settings, including tuning, only
            # while this package is stopped; never manipulate live state.
            shell('am','force-stop',PACKAGE)
            subprocess.run(['adb','-s',args.serial,'shell','run-as',PACKAGE,'sh','-c',"'cat > files/preferences.json'"],input=json.dumps(original).encode(),check=True,capture_output=True)
            shell('am','start','-W','-n',COMPONENT)
        if system in ('0','1'): os_haptics(system=='1')
        shell('rm','-f','/data/local/tmp/pip-haptics-ui.xml')
    args.output.write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__': main()
