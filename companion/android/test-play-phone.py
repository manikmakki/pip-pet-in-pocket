#!/usr/bin/env python3
"""Controlled object/draw/ownership checks in Pip's Android development package.

Forced family scenes are explicitly simulated and cannot teach activity habits.
The final ordinary bout must use real pacing and native draw acknowledgements.
No production character import, root, capture permission or model is involved.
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
    parser.add_argument('--serial',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--stage',choices=('all','scenes','ordinary'),default='all')
    args=parser.parse_args()
    checks=[]; old_body=None
    captures=args.output.parent/'pip-play-captures';captures.mkdir(exist_ok=True)
    def adb(*parts,data=None):
        p=subprocess.run(['adb','-s',args.serial,*parts],input=data,capture_output=True,timeout=25)
        if p.returncode:raise RuntimeError(p.stderr.decode(errors='replace') or p.stdout.decode(errors='replace'))
        return p.stdout
    def shell(*parts):return adb('shell',shlex.join(parts))
    def state():return json.loads(shell('run-as',PACKAGE,'cat','files/body-status.json'))
    def read(name):return json.loads(shell('run-as',PACKAGE,'cat','files/'+name))
    def record(label):
        checks.append(label);print('PASS',label,flush=True)
        args.output.with_suffix('.progress.json').write_text(json.dumps(dict(passed=False,stage=args.stage,checks=checks),indent=2)+'\n')
    def wait(predicate,label,seconds=25):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            try:
                value=predicate()
                if value:
                    record(label);return value
            except (RuntimeError,KeyError,ValueError):pass
            time.sleep(.25)
        raise AssertionError(label+': timed out')
    def start(family=''):
        nonlocal old_body
        try:old_body=state().get('body_generation')
        except (RuntimeError,ValueError):old_body=None
        shell('am','force-stop',PACKAGE)
        command=['am','start','-W','-n',COMPONENT]
        if family:command+=['--es','pip_test_activity',family]
        shell(*command)
    def ready():
        s=state()
        return s if s.get('body_generation')!=old_body and s.get('foreground') and s.get('character',{}).get('preferences_ready') else None
    def scene(family):
        s=ready()
        return s if s and s.get('simulated_activity') and s['independent']['activity']==family and s['object_layer']['visible'] and s['object_layer']['acknowledged_frames']>0 else None
    def activities():return read('character/state.json')['development']['activities']
    def center(s):
        v=[float(x) for x in s['viewport'].split(',')];o=[float(x) for x in s['view_origin'].split(',')]
        return round(o[0]+(v[0]+v[2])/2),round(o[1]+(v[1]+v[3])/2)
    def click(text=None,description=None):
        shell('uiautomator','dump','/data/local/tmp/pip-adr4-play-ui.xml')
        root=ET.fromstring(shell('cat','/data/local/tmp/pip-adr4-play-ui.xml'))
        node=next((n for n in root.iter('node') if (text is not None and n.attrib.get('text','').casefold()==text.casefold()) or
                   (description is not None and n.attrib.get('content-desc')==description)),None)
        if node is None:raise AssertionError('UI control not found: '+str(text or description))
        x1,y1,x2,y2=map(int,re.findall(r'\d+',node.attrib['bounds']))
        shell('input','tap',str((x1+x2)//2),str((y1+y2)//2))
    def open_settings():
        if state()['settings']['open']:return
        s=state();x,y=center(s)
        shell('input','tap',str(x),str(y));click(description='Settings')
        wait(lambda:state()['settings']['open'],'touch-revealed settings opens')
    def visible_pixels(s,family,path):
        from PIL import Image
        image=Image.open(path).convert('RGB')
        key='upper_objects' if family=='firefly' else 'lower_objects'
        rectangle=[float(v) for v in s[key].split(',')];origin=[float(v) for v in s['view_origin'].split(',')]
        crop=image.crop(tuple(round(v+origin[i%2]) for i,v in enumerate(rectangle)))
        return sum(max(p)>40 for p in crop.getdata())>30

    started=False;original_keep=None;original_play=None;result=None
    try:
        start();initial=wait(ready,'ordinary runtime and preferences ready')
        if initial['character']['context']['quiet_hours']:raise AssertionError('Device is in quiet hours; do not bypass quiet policy for testing')
        original_keep=read('preferences.json').get('keep_screen_awake',False)
        original_play=initial['settings']['independent_enabled']
        if not original_keep:
            open_settings();click(text='Keep screen awake');click(text='Done')
            wait(lambda:read('preferences.json').get('keep_screen_awake'),'foreground keep-screen-awake enabled through controls')
        if not initial['settings']['independent_enabled']:
            open_settings();click(text='Independent play');click(text='Done')
            wait(lambda:read('preferences.json')['independent_enabled'],'play enabled through ordinary controls')
        baseline=activities()
        for family in (() if args.stage=='ordinary' else ('firefly','pebbles','ball')):
            start(family);started=True
            s=wait(lambda:scene(family),family+' prepared and acknowledged by Android draw path')
            assert s['object_layer']['layer']==(1 if family=='firefly' else 2)
            capture=captures/(family+'.png');capture.write_bytes(adb('exec-out','screencap','-p'))
            assert visible_pixels(s,family,capture),family+' object strip is blank'
            checks.append(family+' object pixels visible in expected strip');print('PASS',checks[-1],flush=True)
            if family=='ball':
                x,y=center(s)
                shell('input','motionevent','DOWN',str(x),str(y))
                try:
                    def paused():
                        p=state()
                        return p if p['face']['touching'] and p['object_layer']['visible'] and p['object_layer']['paused'] else None
                    frozen=wait(paused,'physical touch pauses the visible ball')
                    time.sleep(1.5)
                    after=state()
                    assert after['object_layer']['id']==frozen['object_layer']['id']
                    assert after['object_layer']['position']==frozen['object_layer']['position']
                    for key in ('catches','misses','cleared','nudges','bounces'):
                        assert after['independent']['counts'][key]==frozen['independent']['counts'][key],key
                    checks.append('paused world freezes without new outcomes');print('PASS',checks[-1],flush=True)
                finally:shell('input','motionevent','UP',str(x),str(y))
                wait(lambda:scene(family) if not state()['object_layer']['paused'] else None,'ball resumes after physical interaction',seconds=18)
            def finished():
                p=state();c=p['independent']['counts']
                return p if c['completed']+c['abandoned']>0 else None
            final=wait(finished,family+' reaches a natural ending',seconds=35)
            c=final['independent']['counts']
            assert c['catches']+c['misses']+c['cleared']+c['nudges']>0
            assert activities()==baseline,'simulated family scene taught production activity state'
        if args.stage!='ordinary':
            record('forced scenes do not train activity habits')
            start();wait(ready,'normal scene restored for settings checks')
            open_settings();click(text='Independent play')
            wait(lambda:not read('preferences.json')['independent_enabled'],'play disable saved independently of character')
            wait(lambda:not state()['object_layer']['visible'],'settings/disable clears object visibility')
            click(text='Done');start()
            s=wait(ready,'disabled play survives process restart')
            assert not s['settings']['independent_enabled'] and s['independent']['counts']['starts']==0
            open_settings();click(text='Independent play');click(text='Done')
            wait(lambda:read('preferences.json')['independent_enabled'],'play re-enabled and saved')
        if args.stage!='scenes':
            before=activities()
            start();started=True;wait(ready,'ordinary runtime restarted for paced bout')
            def genuine():
                p=state()
                return p if not p['simulated_activity'] and p['object_layer']['acknowledged_frames']>0 and p['object_layer']['visible'] else None
            ordinary=wait(genuine,'ordinary paced activity uses native drawing',seconds=80)
            family=ordinary['independent']['activity']
            wait(lambda:activities()[family]['evidence']>before[family]['evidence'],
                 'natural native-acknowledged bout updates durable habit evidence',seconds=40)
        scope = 'Simulated Android family scenes and saved controls' if args.stage=='scenes' else 'Ordinary paced native-acknowledged activity and durable learning' if args.stage=='ordinary' else 'Simulated family scenes, saved controls and an ordinary native-acknowledged bout'
        result=dict(passed=True,checks=checks,scope=scope,
                    captures=str(captures),all_families=args.stage!='ordinary',stage=args.stage)
    finally:
        if started:
            try:shell('input','motionevent','CANCEL','0','0')
            except RuntimeError:pass
            start() # Leave ordinary behavior, never an accelerated debug scene.
        if original_keep is not None:
            wait(ready,'ordinary foreground restored after play tests')
            for key,label,original in [('keep_screen_awake','Keep screen awake',original_keep),
                                       ('independent_enabled','Independent play',original_play)]:
                if read('preferences.json').get(key,False)!=original:
                    open_settings();click(text=label);click(text='Done')
                    wait(lambda:read('preferences.json').get(key,False)==original,label+' original choice restored')
        try:shell('rm','-f','/data/local/tmp/pip-adr4-play-ui.xml')
        except RuntimeError:pass
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    return 0


if __name__=='__main__':raise SystemExit(main())
