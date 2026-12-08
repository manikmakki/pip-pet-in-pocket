#!/usr/bin/env python3
"""Real microphone delivery, consent, ownership and independent capture lease.

No audio is saved, transferred, recognized or sent to a model. Restores original
app preferences and microphone permission through ordinary Android Settings.
"""
import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET

PACKAGE='org.pipcompanion.android.test';COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--stage',choices=('live','lifecycle','guard','ownership'),required=True);args=p.parse_args()
    original=None;initial_permission=None;checks=[];result=None;metrics={};stroke=None
    def adb(*parts,data=None):
        r=subprocess.run(['adb','-s',args.serial,*parts],input=data,capture_output=True,timeout=30)
        if r.returncode:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
        return r.stdout
    def shell(*parts):return adb('shell',shlex.join(parts))
    def read(path):return json.loads(shell('run-as',PACKAGE,'cat','files/'+path))
    def state():return read('body-status.json')
    def sound():return state()['audio']['acoustic']
    def audio():return read('audio-status.json')
    def permission():return 'android.permission.RECORD_AUDIO: granted=true' in shell('dumpsys','package',PACKAGE).decode()
    def write(path,text):adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > files/'+path),data=text.encode())
    def record(label):checks.append(label);print('PASS',label,flush=True)
    def wait(fn,label,seconds=20):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            try:
                v=fn()
                if v:record(label);return v
            except (KeyError,ValueError,RuntimeError):pass
            time.sleep(.1)
        raise AssertionError(label+': timed out')
    def start():
        old=state().get('body_generation');shell('am','force-stop',PACKAGE);shell('am','start','-W','-n',COMPONENT)
        return wait(lambda:state() if state().get('body_generation')!=old and state().get('foreground') and state()['character'].get('preferences_ready') and 'acoustic' in state()['audio'] else None,'fresh foreground body and saved preferences ready')
    def hierarchy():
        shell('uiautomator','dump','/data/local/tmp/pip-acoustic-ui.xml');return ET.fromstring(shell('cat','/data/local/tmp/pip-acoustic-ui.xml'))
    def click(text=None,desc=None,optional=False):
        def norm(t):return t.replace('\u2019',"'").casefold()
        n=next((n for n in hierarchy().iter('node') if (text and norm(n.get('text',''))==norm(text)) or (desc and n.get('content-desc')==desc)),None)
        if n is None:
            if optional:return False
            raise AssertionError('Missing '+str(text or desc))
        a,b,c,d=map(int,re.findall(r'\d+',n.get('bounds')));shell('input','tap',str((a+c)//2),str((b+d)//2));return True
    def center():
        s=state();v=list(map(float,s['viewport'].split(',')));o=list(map(float,s['view_origin'].split(',')))
        return round(o[0]+(v[0]+v[2])/2),round(o[1]+(v[1]+v[3])/2)
    def settings():
        if state()['settings']['open']:return
        x,y=center();shell('input','tap',str(x),str(y));click(desc='Settings');wait(lambda:state()['settings']['open'],'native Settings opens')
    def choose(key,label,value,default=False):
        if read('preferences.json').get(key,default)!=value:
            had=permission();settings();click(text=label)
            if key=='passive_acoustic' and value:
                click(text='Enable')
                if not had:click(text='While using the app')
            wait(lambda:read('preferences.json').get(key)==value,label+' choice saved')
            if state()['settings']['open'] and not click(text='Done',optional=True):wait(lambda:not state()['settings']['open'],'permission lifecycle closes Settings')
    def recording():
        text=shell('cmd','appops','get',PACKAGE,'RECORD_AUDIO').decode(errors='replace');metrics['last_appops']=text
        return '(running)' in text
    def ready():
        s=sound();return s if s.get('active') and s.get('blocks',0)>=25 else None
    def restore_permission():
        if initial_permission is False and permission():
            shell('am','start','-W','-a','android.settings.APPLICATION_DETAILS_SETTINGS','-d','package:'+PACKAGE)
            for _ in range(10):
                if not permission():break
                root=hierarchy();labels=[n.get('text','') for n in root.iter('node')]
                message=next((n.get('text','') for n in root.iter('node') if n.get('resource-id','').endswith('/permission_message')),'')
                if message and 'MICROPHONE' not in message.upper():shell('input','keyevent','4');continue
                if message and click(text="Don't allow",optional=True):continue
                if 'Microphone' in labels:click(text='Microphone');continue
                if click(text='Permissions',optional=True):continue
                shell('input','keyevent','4')
            wait(lambda:not permission(),'original denied microphone permission restored through Android Settings')
    try:
        s=start();original=read('preferences.json');initial_permission=permission();identity=s['character']['context']['identity']
        choose('passive_acoustic','Sound awareness',False);choose('keep_screen_awake','Keep screen awake',True)
        wait(lambda:not sound().get('active') and not sound().get('requested'),'default-off awareness does not open a recorder')
        assert not recording();record('OS reports no microphone access while awareness is disabled')
        choose('passive_acoustic','Sound awareness',True)
        live=wait(ready,'ordinary foreground microphone delivers real PCM into the local model',seconds=30)
        metrics['initial']=live
        assert live['sample_rate']==16000 and live['channels']==1 and live['blocks']>=25 and live['samples']>=20000
        assert 0<=live['level']<=1 and not live['pcm_retained'] and not live['speech_recognition']
        record('actual mono 16 kHz sample delivery uses bounded local features without transcription')
        assert recording();record('Android independently attributes active microphone access to Pip')
        if args.stage=='live':
            before=live;time.sleep(2);after=sound();metrics['steady']=after
            assert after['samples']>before['samples'] and after['blocks']>before['blocks']
            record('local sample delivery continues across warm-up with a fresh consent lease')
            root=hierarchy();assert any(n.get('content-desc')=='Sound awareness active' for n in root.iter('node'))
            args.output.with_suffix('.indicator.png').write_bytes(adb('exec-out','screencap','-p'));record('amber native sound-awareness indicator reflects actual capture')
            settings();wait(lambda:not recording(),'Settings closes microphone access at the OS')
            click(text='Done');wait(lambda:sound().get('active'),'closing Settings obtains a fresh microphone session')
        elif args.stage=='lifecycle':
            shell('am','start','-W','-f','0x18000000','-n',COMPONENT) # NEW_TASK | MULTIPLE_TASK
            wait(lambda:sound().get('active'),'reopened task obtains current foreground capture authority')
            tasks=shell('dumpsys','activity','activities').decode()
            assert len([line for line in tasks.splitlines() if 'Hist' in line and PACKAGE in line])==1
            assert sound()['owner']==state()['body_generation']
            record('reopening the launcher task keeps one foreground native body and audio owner')
            choose('passive_acoustic','Sound awareness',False)
            wait(lambda:not recording(),'saved disable releases microphone access')
            s=start();assert not s['character']['passive_acoustic'] and not sound()['requested'];record('disabled awareness survives process restart')
            choose('passive_acoustic','Sound awareness',True);wait(lambda:sound().get('active'),'ordinary enable starts fresh local capture')
            shell('input','keyevent','3');wait(lambda:not state()['foreground'] and not sound()['requested'],'Home revokes foreground microphone authority')
            wait(lambda:not recording(),'Android confirms no background microphone access')
            old=state()['body_generation'];shell('am','start','-W','-n',COMPONENT)
            wait(lambda:state()['body_generation']!=old and sound().get('active'),'new foreground body obtains fresh capture under the same Application')
        elif args.stage=='guard':
            before=live['guard_stops'];opened=live['recorders_opened']
            shell('am','broadcast','-a',PACKAGE+'.STALL_AUDIO','-p',PACKAGE,'--ei','milliseconds','2000')
            stopped=wait(lambda:state() if sound().get('guard_stops',0)>before and not sound().get('active') and state()['audio'].get('test_stall_until',0)>state()['diagnostic_at_ms'] else None,
                'independent lease guard stops capture while the audio owner is still stalled',seconds=5)
            assert not recording();record('OS confirms microphone access ends independently of the stalled audio owner')
            assert stopped['foreground'] and stopped['audio']['acoustic']['owner']==live['owner'] and stopped['audio']['acoustic']['generation']==live['generation']
            assert stopped['audio']['acoustic']['requested'] and not stopped['audio']['acoustic']['suppressed']
            record('the same foreground capture owner remains opted in during lease expiry')
            metrics['stalled']=stopped['audio']['acoustic']
            wait(lambda:sound().get('active') and sound()['recorders_opened']>opened,'recovered audio owner releases the old handle and starts fresh capture')
        else:
            if s['character']['context']['quiet_hours']:raise AssertionError('Calendar quiet blocks playback test; preserve owner policy')
            choose('independent_enabled','Independent play',False,default=True);choose('vocal_enabled','Nonverbal calls',True)
            wait(lambda:sound().get('active'),'local capture returns after output controls close')
            bursts=state()['haptics'].get('bursts',0)
            x,y=center();shell('input','swipe',str(x-250),str(y),str(x+250),str(y),'1800')
            after=state()
            if after['haptics'].get('bursts',0)>bursts:
                assert after['audio']['acoustic']['suppressed']
                record('real purr API requests publish self-noise suppression before microphone processing')
            else:metrics['haptic_scope']='OS haptic policy submitted no pulses; no physical haptic exclusion claim'
            playing=wait(lambda:audio() if audio().get('active') and not audio()['acoustic'].get('active') else None,'approved petting playback excludes the passive microphone')
            assert not recording();record('OS confirms no microphone capture during Pip playback')
            assert playing['last_plan']['call']['source']=='petting';record('real touch, rather than a synthetic sound fixture, triggers the shared audio owner')
            wait(lambda:audio().get('completed',0)>0,'approved clip completes normally with capture ownership integrated')
            wait(lambda:sound().get('active'),'capture resumes only after output settling and fresh foreground authority')
        assert state()['character']['context']['identity']==identity;record('sound awareness retains the same character identity')
        installed=shell('pm','path',PACKAGE).decode().strip().split(':',1)[1]
        result=dict(passed=True,stage=args.stage,checks=checks,metrics=metrics,apk_sha256=shell('sha256sum',installed).decode().split()[0],
            scope='Physical PCM delivery and tested ownership/lease transitions; room-onset/reflex quality, competing routes and sustained resources remain open')
    except Exception:
        try:args.output.with_suffix('.failure.json').write_text(json.dumps(state(),indent=2)+'\n')
        except Exception:pass
        raise
    finally:
        if original is not None:
            shell('am','force-stop',PACKAGE);write('preferences.json',json.dumps(original));restore_permission();shell('am','start','-W','-n',COMPONENT)
        shell('rm','-f','/data/local/tmp/pip-acoustic-ui.xml')
    args.output.write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
