#!/usr/bin/env python3
"""Nonverbal output checks on the isolated Android test profile, without capture.

Temporarily changes app settings via normal controls; the quiet stage also tests
a temporary profile quiet-hours window. Restores original profile/preferences.
Playback-head and OS diagnostics prove rendering, not subjective speaker sound.
"""
import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess
import time
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET

PACKAGE='org.pipcompanion.android.test'
COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial',required=True);parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--stage',choices=('petting','ownership','quiet','firefly','pebbles','ball','ordinary'),required=True)
    args=parser.parse_args();checks=[];original=None;profile=None;stroke_process=None
    def adb(*parts,data=None):
        p=subprocess.run(['adb','-s',args.serial,*parts],input=data,capture_output=True,timeout=25)
        if p.returncode:raise RuntimeError(p.stderr.decode(errors='replace') or p.stdout.decode(errors='replace'))
        return p.stdout
    def shell(*parts):return adb('shell',shlex.join(parts))
    def read(path):return json.loads(shell('run-as',PACKAGE,'cat','files/'+path))
    def state():return read('body-status.json')
    def audio():return read('audio-status.json')
    def record(label):
        checks.append(label);print('PASS',label,flush=True)
        args.output.with_suffix('.progress.json').write_text(json.dumps(dict(passed=False,stage=args.stage,checks=checks),indent=2)+'\n')
    def wait(fn,label,seconds=15):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            try:
                value=fn()
                if value:record(label);return value
            except (KeyError,ValueError,RuntimeError):pass
            time.sleep(.15)
        raise AssertionError(label+': timed out')
    def ready(old):
        s=state();a=audio()
        return s if s.get('body_generation')!=old and s.get('foreground') and s['character'].get('preferences_ready') and a.get('owner')==s['body_generation'] and a.get('assets_ready') else None
    def start(family='',restart=True):
        old=state().get('body_generation')
        if restart:shell('am','force-stop',PACKAGE)
        command=['am','start','-W','-n',COMPONENT]
        if family:command+=['--es','pip_test_activity',family]
        shell(*command)
        return wait(lambda:ready(old),'foreground body and nine verified audio assets ready')
    def ui():
        shell('uiautomator','dump','/data/local/tmp/pip-audio-ui.xml')
        return ET.fromstring(shell('cat','/data/local/tmp/pip-audio-ui.xml'))
    def bounds(node):return tuple(map(int,re.findall(r'\d+',node.attrib['bounds'])))
    def find(text=None,desc=None):
        node=next((n for n in ui().iter('node') if text is not None and n.attrib.get('text','').casefold()==text.casefold() or desc is not None and n.attrib.get('content-desc')==desc),None)
        if node is None:raise AssertionError('Missing control '+str(text or desc))
        return bounds(node)
    def click(text=None,desc=None):
        x1,y1,x2,y2=find(text,desc);shell('input','tap',str((x1+x2)//2),str((y1+y2)//2))
    def center():
        s=state();v=list(map(float,s['viewport'].split(',')));o=list(map(float,s['view_origin'].split(',')))
        return round(o[0]+(v[0]+v[2])/2),round(o[1]+(v[1]+v[3])/2)
    def settings():
        if state()['settings']['open']:return
        x,y=center();shell('input','tap',str(x),str(y));click(desc='Settings')
        wait(lambda:state()['settings']['open'],'native Settings opens')
    def choose(key,label,enabled):
        if read('preferences.json').get(key,False)!=enabled:
            settings();click(text=label);click(text='Done')
            wait(lambda:read('preferences.json').get(key)==enabled,label+' saved through native controls')
            wait(lambda:not state()['settings']['open'],'Settings closes')
    def stroke():
        nonlocal stroke_process
        x,y=center()
        stroke_process=subprocess.Popen(['adb','-s',args.serial,'shell','input','swipe',str(x-250),str(y),str(x+250),str(y),'1800'],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    def finish():
        nonlocal stroke_process
        if stroke_process:
            _,err=stroke_process.communicate(timeout=10)
            if stroke_process.returncode:raise RuntimeError(err.decode(errors='replace'))
            stroke_process=None
    def write(path,text):
        adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > files/'+path),data=text.encode())
    result=None
    try:
        s=start();original=read('preferences.json')
        profile=shell('run-as',PACKAGE,'cat','files/character/profile.json').decode()
        if s['character']['context']['quiet_hours']:raise AssertionError('Current quiet hours block ordinary audio tests; do not bypass owner policy')
        choose('keep_screen_awake','Keep screen awake',True)
        choose('independent_enabled','Independent play',False)
        if args.stage=='petting':
            assert not s['character']['vocal_enabled'],'Default-off check requires the untouched fresh test setting'
            stroke();finish()
            wait(lambda:audio()['dropped']>0,'default-off real stroke is considered and stays silent')
            assert audio()['accepted']==0
            choose('vocal_enabled','Nonverbal calls',True);start()
            stroke()
            playing=wait(lambda:audio() if audio()['active'] and audio().get('played_frames',0)>0 else None,'approved petting call advances the Android playback head')
            assert playing['call']['source']=='petting' and playing['call']['variant']=='03_contentment.wav'
            assert abs(playing['gain']-.3)<1e-12
            record('petting uses unchanged contentment master at reference linear gain')
            service=shell('dumpsys','audio').decode(errors='replace');args.output.with_suffix('.audio-service.txt').write_text(service)
            finish()
            ended=wait(lambda:audio() if audio()['completed']==1 else None,'approved clip renders its complete static PCM buffer')
            assert ended['played_frames']>=ended['submitted_frames']>0
            stroke();finish()
            wait(lambda:audio()['dropped']>0,'new contact inside cooldown is dropped')
            assert audio()['accepted']==1
            record('cooldown does not queue or replay another utterance')
        elif args.stage=='ownership':
            choose('vocal_enabled','Nonverbal calls',True);start();stroke()
            wait(lambda:audio()['active'] and audio().get('played_frames',0)>0,'petting playback active before Home')
            shell('input','keyevent','3');finish()
            wait(lambda:not audio()['active'] and audio()['cancelled']==1 and audio().get('owner')=='','Home revokes audio owner and cancels output')
            start(restart=False);stroke();finish()
            wait(lambda:audio()['dropped']>0,'returning body retains the Application audio cooldown')
            assert audio()['accepted']==1
            start();stroke();wait(lambda:audio()['active'],'playback active before Settings')
            settings();finish()
            wait(lambda:not audio()['active'] and audio()['cancelled']==1,'Settings cancels active output')
            click(text='Done');wait(lambda:not state()['settings']['open'],'Settings closes after interruption')
            settings();click(text='Call volume')
            x1,y1,x2,y2=find(desc='Call volume');shell('input','tap',str(x1+1),str((y1+y2)//2));click(text='Apply');click(text='Done')
            wait(lambda:read('preferences.json')['vocal_volume']==0,'zero call volume saved through native slider')
            start();stroke();finish();wait(lambda:audio()['dropped']>0,'muted contact is dropped')
            assert audio()['accepted']==0
            record('saved zero gain cannot produce audio')
        elif args.stage=='quiet':
            choose('vocal_enabled','Nonverbal calls',True)
            p=json.loads(profile);local=datetime.now(ZoneInfo(p['timezone']))
            p['quiet_hours']=dict(start=(local-timedelta(minutes=2)).strftime('%H:%M'),end=(local+timedelta(minutes=2)).strftime('%H:%M'))
            shell('am','force-stop',PACKAGE);write('character/profile.json',json.dumps(p));s=start()
            assert s['character']['context']['quiet_hours']
            stroke();finish();wait(lambda:audio()['dropped']>0,'actual profile quiet hours reject nonverbal call')
            assert audio()['quiet'] and audio()['accepted']==0
            record('calendar quiet reaches the native output owner')
        else:
            choose('vocal_enabled','Nonverbal calls',True);choose('independent_enabled','Independent play',True)
            ordinary=args.stage=='ordinary'
            s=start('' if ordinary else args.stage)
            assert s['simulated_activity'] is not ordinary
            before=read('character/state.json')['development']['activities']
            heard=wait(lambda:audio() if audio()['accepted']>0 else None,'native-acknowledged '+args.stage+' event reaches approved playback',seconds=110 if ordinary else 40)
            assert heard['last_plan']['call']['source']=='activity'
            assert heard['last_plan']['message']['activity_id']==heard['last_plan']['call']['activity_id']
            assert heard['gain']<=.1
            record('activity offer retains current event identity and reference gain')
            wait(lambda:audio()['completed']>0 or audio()['cancelled']>0,'activity utterance ends without queued playback')
            if ordinary:
                wait(lambda:any(v['evidence']>before[k]['evidence'] for k,v in read('character/state.json')['development']['activities'].items()),'ordinary acknowledged activity retains durable learning',seconds=40)
            else:
                assert read('character/state.json')['development']['activities']==before
                record('simulated presentation does not train character habits')
        installed=shell('pm','path',PACKAGE).decode().strip().split(':',1)[1]
        result=dict(passed=True,stage=args.stage,checks=checks,apk_sha256=shell('sha256sum',installed).decode().split()[0],
            audio=audio(),scope='Approved nonverbal policy, static PCM rendering and tested ownership transitions; subjective speaker sound and integrated microphone/speech remain open')
    except Exception:
        try:args.output.with_suffix('.failure.json').write_text(json.dumps(dict(body=state(),audio=audio()),indent=2)+'\n')
        except Exception:pass
        raise
    finally:
        if stroke_process:stroke_process.terminate();stroke_process.wait(timeout=5)
        try:shell('input','motionevent','CANCEL','0','0')
        except RuntimeError:pass
        if original is not None:
            shell('am','force-stop',PACKAGE)
            write('preferences.json',json.dumps(original))
            if profile is not None:write('character/profile.json',profile)
            shell('am','start','-W','-n',COMPONENT)
        shell('rm','-f','/data/local/tmp/pip-audio-ui.xml')
    args.output.write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':main()
