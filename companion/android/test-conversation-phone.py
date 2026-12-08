#!/usr/bin/env python3
"""Deliberate microphone, ASR/reply/playback and foreground ownership on a real phone.

Room audio stays in RAM, is transcribed locally and is never printed or saved.
The reply/playback proof uses only the pinned public recognition fixture and the
Fairphone's fixed offline response. Restores original microphone permission.
"""
import argparse,hashlib,json,re,shlex,subprocess,time
from pathlib import Path
import xml.etree.ElementTree as ET
PACKAGE='org.pipcompanion.android.test'
COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--fixtures',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();checks=[];metrics={};error=None;initial_permission=None;original=None;identity=None
    def adb(*args,data=None,allow_failure=False):
        r=subprocess.run(['adb','-s',a.serial,*args],input=data,capture_output=True,timeout=35)
        if r.returncode and not allow_failure:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
        return r.stdout
    def shell(*args,**kwargs):return adb('shell',shlex.join(args),**kwargs)
    def read(path):return json.loads(shell('run-as',PACKAGE,'cat',path))
    def state():return read('files/body-status.json')
    def c():return state()['conversation']
    def sound():return state()['audio']['acoustic']
    def record(label):checks.append(label);print('PASS',label,flush=True)
    def wait(fn,label,seconds=25):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            try:
                value=fn()
                if value:record(label);return value
            except (RuntimeError,ValueError,KeyError):pass
            time.sleep(.12)
        raise AssertionError(label+': timed out')
    def start(fixture=False):
        try:old=state()['body_generation']
        except (RuntimeError,ValueError,KeyError):old=None
        shell('am','force-stop',PACKAGE)
        shell('am','start','-W','-n',COMPONENT,*(['--ez','pip_test_conversation','true'] if fixture else []))
        def ready():
            s=state();return s if s_ready(s,old) else None
        return wait(ready,'fresh foreground conversation body')
    def s_ready(s,old):return s.get('body_generation')!=old and s.get('foreground') and s.get('conversation',{}).get('foreground') and s.get('character',{}).get('preferences_ready')
    def hierarchy():
        shell('uiautomator','dump','/data/local/tmp/pip-conversation-ui.xml')
        return ET.fromstring(shell('cat','/data/local/tmp/pip-conversation-ui.xml'))
    def point(text=None,desc=None,optional=False):
        def norm(t):return t.replace('\u2019',"'").casefold()
        n=next((n for n in hierarchy().iter('node') if (text and norm(n.get('text',''))==norm(text)) or (desc and n.get('content-desc','').startswith(desc))),None)
        if n is None:
            if optional:return None
            raise AssertionError('Missing control '+str(text or desc))
        x,y,x2,y2=map(int,re.findall(r'\d+',n.get('bounds')));return str((x+x2)//2),str((y+y2)//2)
    def click(text=None,desc=None,optional=False):
        xy=point(text,desc,optional)
        if xy:shell('input','tap',*xy);return True
        return False
    def permission():
        return 'android.permission.RECORD_AUDIO: granted=true' in shell('dumpsys','package',PACKAGE).decode()
    def recording():return '(running)' in shell('cmd','appops','get',PACKAGE,'RECORD_AUDIO').decode()
    def hold(xy):shell('input','motionevent','DOWN',*xy)
    def release(xy):shell('input','motionevent','UP',*xy)
    def idle():return c()['state']=='idle' and not sound().get('voice_active') and not state()['audio'].get('speech_playing')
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
            wait(lambda:not permission(),'original microphone permission restored in Android Settings')
    try:
        apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk'
        path=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:')
        metrics['apk_sha256']=shell('sha256sum',path).decode().split()[0]
        assert metrics['apk_sha256']==hashlib.sha256(apk.read_bytes()).hexdigest();record('installed build fingerprint verified')
        shell('input','keyevent','224');shell('wm','dismiss-keyguard');s=start()
        initial_permission=permission();original=shell('run-as',PACKAGE,'cat','files/preferences.json');identity=s['character']['context']['identity']
        assert not s.get('director',{}).get('configured',False),'Live room-capture test requires the external model connection off'
        assert not json.loads(original).get('passive_acoustic',False) and not json.loads(original).get('vocal_enabled',False)
        assert not recording() and not sound().get('voice_active');record('idle does not open microphone or speech output')
        xy=point(desc='Talk to Pip.')
        if not initial_permission:
            shell('input','tap',*xy);click(text='While using the app')
            wait(permission,'ordinary microphone permission granted')
            wait(idle,'permission grant requires a fresh deliberate hold')
            assert not recording();record('granting voice permission does not enable passive capture')
        before=c()['short_holds'];shell('input','tap',*xy)
        wait(lambda:c()['short_holds']>before,'short tap discarded below Fairphone 100ms bound')
        assert not recording();record('short tap releases the recorder without ASR or reply')
        before=c()['cancelled'];xy=point(desc='Talk to Pip.');hold(xy)
        wait(lambda:sound().get('voice_active') and c()['state']=='listening','physical hold opens deliberate recorder')
        assert recording() and not sound().get('active') and state()['voice_state']=='listening' and not state()['object_layer'].get('visible')
        record('OS microphone activity belongs to deliberate speech and play is hidden')
        shell('input','keyevent','3');release(xy)
        wait(lambda:not recording(),'Home revokes an active hold at the OS')
        shell('am','start','-W','-n',COMPONENT)
        wait(lambda:c()['foreground'] and idle(),'returning to Pip does not replay cancelled recording')
        assert c()['cancelled']>before;record('foreground loss invalidates conversation generation')
        before=c()['failures'];xy=point(desc='Talk to Pip.');hold(xy)
        wait(lambda:sound().get('voice_active'),'new hold acquires a fresh recorder')
        time.sleep(.5);release(xy)
        wait(idle,'release finishes bounded local recognition',40)
        assert c()['failures']==before and 1600<=c()['captured_frames']<=192000,c()
        metrics['live_captured_frames']=c()['captured_frames'];record('live mono utterance drains and releases without capture error')
        xy=point(desc='Talk to Pip.');hold(xy);started=time.monotonic()
        wait(lambda:sound().get('voice_active'),'long hold starts')
        wait(lambda:c()['state']!='listening' and not sound().get('voice_active'),'twelve second hold automatically releases',18)
        metrics['auto_release_seconds']=round(time.monotonic()-started,3);release(xy)
        wait(idle,'automatic release finishes local processing',40)
        assert 10<=metrics['auto_release_seconds']<=14 and c()['captured_frames']<=192000 and c()['failures']==before,(metrics,c())
        record('Fairphone twelve second and 192000 frame limits hold on real capture')
        before=c()['failures'];xy=point(desc='Talk to Pip.');hold(xy)
        wait(lambda:sound().get('voice_active'),'capture watchdog proof acquires microphone')
        shell('am','broadcast','-a',PACKAGE+'.STALL_AUDIO','-p',PACKAGE,'--ei','milliseconds','2000')
        wait(lambda:state()['audio'].get('test_stall_until',0)>state()['diagnostic_at_ms']+100 and not recording(),
             'microphone lease stops capture while audio worker is stalled',8)
        release(xy);wait(lambda:idle() and c()['failures']>before,'stalled capture is discarded without delayed submission',8)
        shell('run-as',PACKAGE,'mkdir','-p','cache/speech-fixtures')
        adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > cache/speech-fixtures/test.wav'),data=(a.fixtures/'test.wav').read_bytes())
        s=start(True);pid=s['speech']['main_pid'];first_frames=s['frames']
        wait(lambda:state()['audio'].get('speech_playing') and c()['state']=='speaking','public ASR reaches actual local speech playback',45)
        assert not recording() and not json.loads(original).get('vocal_enabled',False);record('speech playback works with nonverbal calls disabled and microphone closed')
        wait(lambda:idle() and c()['completed']==1,'public conversation completes playback',25)
        assert c()['turns']==1 and c()['failures']==0 and state()['speech']['main_pid']==pid and state()['frames']>first_frames+100
        record('same face process keeps drawing through complete ASR synthesis and playback')
        start(True)
        wait(lambda:c()['state']=='transcribing' and state()['speech'].get('active'),'public recognition is in flight before Home',15)
        before=c()['failures'];shell('input','keyevent','3')
        wait(lambda:not state()['speech'].get('bound') and not state()['speech'].get('active'),'Home revokes in-flight recognition')
        shell('am','start','-W','-n',COMPONENT)
        wait(lambda:c()['foreground'] and idle(),'cancelled recognition stays idle on return')
        assert c()['failures']==before and c()['turns']==0,c()
        record('recognition cancellation is not reported as an engine error or old reply')
        start(True);wait(lambda:state()['audio'].get('speech_playing'),'second public reply begins',45)
        shell('input','keyevent','3')
        wait(lambda:not state()['audio'].get('speech_playing') and not recording(),'Home stops reply and microphone')
        shell('am','start','-W','-n',COMPONENT);wait(lambda:c()['foreground'] and idle(),'reply stays cancelled after return')
        record('spoken reply is not replayed on foreground gain')
        start(True);wait(lambda:state()['audio'].get('speech_playing'),'playback watchdog proof begins reply',45)
        first=state()['frames']
        shell('am','broadcast','-a',PACKAGE+'.STALL_AUDIO','-p',PACKAGE,'--ei','milliseconds','2000')
        def paused_during_stall():
            s=state();track=s['audio'].get('speech_track',{})
            return s if s['audio'].get('test_stall_until',0)>s['diagnostic_at_ms']+100 and track.get('owned') and track.get('play_state')==2 else None
        paused=wait(paused_during_stall,'playback lease pauses actual AudioTrack while audio worker is stalled',8)
        # voice_token in the worker-published report is deliberately stale while
        # that worker is asleep. The separately sampled AudioTrack state above
        # is the hardware-owner observation this injection is meant to prove.
        assert paused['frames']>first+15 and paused['audio']['speech_track']['sample_rate']==16000
        metrics['paused_speech_head_frames']=paused['audio']['speech_track']['head_frames']
        metrics['playback_stall']=dict(frames_advanced=paused['frames']-first,
            sampled_at_ms=paused['diagnostic_at_ms'],worker_stalled_until=paused['audio']['test_stall_until'],
            actual_track=paused['audio']['speech_track'])
        wait(lambda:idle() and c()['failures']>0,'stalled speech is released and never resumed',8)
        assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and state()['character']['context']['identity']==identity
        record('character identity and all saved preferences preserved')
    except Exception as e:error=type(e).__name__+': '+str(e)
    finally:
        try:
            shell('input','keyevent','3');restore_permission();start()
            shell('run-as',PACKAGE,'rm','-f','cache/speech-fixtures/test.wav')
            if original is not None:assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original
            assert not recording();record('cleanup leaves foreground Pip idle with no microphone access')
        except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
        report={'passed':error is None,'checks':checks,'metrics':metrics,'error':error,'device':a.serial}
        a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+'\n')
    if error:raise SystemExit(error)
if __name__=='__main__':main()
