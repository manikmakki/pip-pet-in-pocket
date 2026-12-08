#!/usr/bin/env python3
"""Isolated model fixtures and real local camera ownership on the Pip test app.

No camera image is pulled, saved or sent anywhere. Fixtures are public test
images supplied by the caller and never enter production attention/learning.
Preferences and initial camera permission are restored after each stage.
"""
import argparse
import hashlib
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
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--serial',required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--stage',choices=('fixtures','live','lifecycle'),required=True);p.add_argument('--fixtures',type=Path)
    p.add_argument('--reference',type=Path,help='Original Python/OpenCV public-fixture results for geometry/score comparison')
    args=p.parse_args();checks=[];original=None;initial_permission=None;result=None
    def adb(*parts,data=None):
        r=subprocess.run(['adb','-s',args.serial,*parts],input=data,capture_output=True,timeout=30)
        if r.returncode:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
        return r.stdout
    def shell(*parts):return adb('shell',shlex.join(parts))
    def read(path):return json.loads(shell('run-as',PACKAGE,'cat',path))
    def write(path,data):adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > '+path),data=data)
    def state():return read('files/body-status.json')
    def permission():return 'android.permission.CAMERA: granted=true' in shell('dumpsys','package',PACKAGE).decode()
    def record(label):checks.append(label);print('PASS',label,flush=True)
    def wait(fn,label,seconds=20):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            try:
                value=fn()
                if value:record(label);return value
            except (KeyError,ValueError,RuntimeError):pass
            time.sleep(.2)
        raise AssertionError(label+': timed out')
    def start(fixtures=False):
        old=state().get('body_generation');shell('am','force-stop',PACKAGE)
        shell('am','start','-W','-n',COMPONENT,'--ez','pip_test_vision_fixtures',str(fixtures).lower())
        return wait(lambda:state() if state().get('body_generation')!=old and state().get('foreground') and state()['character'].get('preferences_ready') and 'vision' in state() else None,'fresh native body and remembered preferences ready')
    def click(text=None,desc=None,optional=False):
        shell('uiautomator','dump','/data/local/tmp/pip-vision-ui.xml')
        root=ET.fromstring(shell('cat','/data/local/tmp/pip-vision-ui.xml'))
        def normalized(t):return t.replace('\u2019',"'").casefold()
        node=next((n for n in root.iter('node') if (text and normalized(n.get('text',''))==normalized(text)) or (desc and n.get('content-desc')==desc)),None)
        if node is None:
            if optional:return False
            raise AssertionError('Missing '+str(text or desc))
        x,y,x2,y2=map(int,re.findall(r'\d+',node.get('bounds')));shell('input','tap',str((x+x2)//2),str((y+y2)//2))
        return True
    def settings():
        if state()['settings']['open']:return
        s=state();v=list(map(float,s['viewport'].split(',')));o=list(map(float,s['view_origin'].split(',')))
        shell('input','tap',str(round(o[0]+(v[0]+v[2])/2)),str(round(o[1]+(v[1]+v[3])/2)))
        click(desc='Settings');wait(lambda:state()['settings']['open'],'native Settings opens')
    def choose(key,label,value):
        if read('files/preferences.json').get(key,False)!=value:
            had_permission=permission()
            settings();click(text=label)
            if key=='passive_vision' and value:
                click(text='Enable')
                if not had_permission:click(text='While using the app')
            wait(lambda:read('files/preferences.json').get(key)==value,label+' choice saved')
            if state()['settings']['open'] and not click(text='Done',optional=True):
                wait(lambda:not state()['settings']['open'],'permission dialog lifecycle already closed Settings')
    def service():return shell('dumpsys','media.camera').decode(errors='replace').split('== Camera service events log',1)[0]
    try:
        s=start();original=read('files/preferences.json');initial_permission=s['vision']['permission'];identity=s['character']['context']['identity']
        choose('passive_vision','Look around',False)
        choose('keep_screen_awake','Keep screen awake',True)
        wait(lambda:not state()['vision'].get('requested') and not state()['vision'].get('camera_open'),'vision off leaves the camera closed')
        assert PACKAGE not in service();record('OS camera service has no Pip client while disabled')
        if args.stage=='fixtures':
            if args.fixtures is None:raise ValueError('--fixtures is required for isolated models')
            shell('run-as',PACKAGE,'mkdir','-p','cache/vision-fixtures')
            for name in ['face.jpg','palm.jpg','face.i420','palm.i420']:
                data=(args.fixtures/name).read_bytes();assert 0<len(data)<=640*640*3/2;write('cache/vision-fixtures/'+name,data)
            start(True)
            proof=wait(lambda:read('files/vision-fixture-report.json'),'isolated JPEG/YUV model proof finishes',seconds=45)
            args.output.with_suffix('.models.json').write_text(json.dumps(proof,indent=2)+'\n')
            assert proof['passed'] and proof['simulated'] and not proof['production_input'],proof
            assert len(proof['tests'])==4 and all(t['passed'] and t['iterations']==4 for t in proof['tests'])
            record('exact packaged ARM64 detector recognizes public faces and palms from JPEG and I420')
            if args.reference:
                reference=json.loads(args.reference.read_text())
                for test in proof['tests']:
                    assert reference['tests'][test['fixture']]['sha256']==hashlib.sha256((args.fixtures/test['fixture']).read_bytes()).hexdigest()
                    expected=reference['tests'][test['fixture']]['targets'];actual=test['targets']
                    assert len(expected)==len(actual),(test['fixture'],'target count')
                    for a,b in zip(actual,expected):
                        assert a['kind']==b['kind']
                        assert max(abs(x-y) for x,y in zip(a['box'],b['box']))<.0005,(test['fixture'],a,b)
                        assert abs(a['confidence']-b['confidence'])<.0005,(test['fixture'],a,b)
                record('fixture geometry and scores match original Python/OpenCV 4.11 CPU preprocessing')
            assert state()['vision']['body']['frames']==0 and not state()['vision']['camera_open']
            record('fixture inference cannot reach production attention, arrivals or camera capture')
        else:
            choose('passive_vision','Look around',True)
            live=wait(lambda:state() if state()['vision'].get('camera_open') and state()['vision'].get('inference',{}).get('frames',0)>5 and state()['vision']['body']['frames']>5 else None,'real front-camera frames reach local detector and native attention',seconds=45)
            assert PACKAGE in service();record('Android camera service attributes the active front camera to Pip')
            assert live['vision']['rotation']==270 and live['vision']['mirrored'] and live['vision']['realtime_timestamps']
            assert not live['vision']['frames_retained'] and not live['vision']['external_inference'] and live['vision']['body']['rejected']==0
            record('physical capture uses current generation, display orientation and local-only processing')
            if args.stage=='live':
                before=live['vision']['inference'];time.sleep(8);after=state()['vision']['inference']
                rate=(after['frames']-before['frames'])/(after['last_frame_at']-before['last_frame_at'])
                assert .5<rate<=2.1,rate;record('local inference stays bounded near two frames per second: '+str(round(rate,2)))
                assert after['capture_to_detect_ms']<=1000 and after['inference_ms']>0
                record('real completed inference remains inside the one-second capture deadline')
                settings();wait(lambda:not state()['vision'].get('requested') and not state()['vision'].get('camera_open'),'Settings stops passive camera capture')
                assert PACKAGE not in service();record('OS camera client disappears while Settings owns the UI')
                click(text='Done');wait(lambda:state()['vision'].get('camera_open'),'closing Settings opens a new passive capture generation')
            else:
                choose('passive_vision','Look around',False)
                wait(lambda:not state()['vision'].get('camera_open') and not state()['vision'].get('requested'),'disable releases camera and clears visual ownership')
                assert PACKAGE not in service();record('OS confirms disabled camera client is removed')
                start();assert not state()['character']['passive_vision'] and not state()['vision']['requested'];record('vision disable survives process restart')
                choose('passive_vision','Look around',True)
                wait(lambda:state()['vision'].get('camera_open'),'ordinary re-enable opens local front camera')
                shell('am','broadcast','-a',PACKAGE+'.STALL_CAMERA','-p',PACKAGE,'--ei','milliseconds','2000')
                stalled=wait(lambda:s if (s:=state())['vision']['test_stall_until_ms']>float(shell('cat','/proc/uptime').split()[0])*1000+900 else None,'camera worker is actually stalled before Home')
                # The Activity snapshot freezes on pause, before asynchronous
                # CameraDevice.close completes. Verify actual release at the OS.
                shell('input','keyevent','3');wait(lambda:not state()['foreground'] and not state()['vision'].get('requested'),'Home revokes the passive capture generation')
                wait(lambda:PACKAGE not in service(),'OS confirms no background Pip camera client')
                assert float(shell('cat','/proc/uptime').split()[0])*1000<stalled['vision']['test_stall_until_ms']
                record('Home releases the real camera before its stalled worker can resume')
                returned=start();wait(lambda:state()['vision'].get('inference',{}).get('frames',0)>2,'new foreground body obtains fresh local observations')
                assert not state()['vision']['body']['arrival']['armed'];record('foreground restart does not turn unknown time into arrival absence')
        assert state()['character']['context']['identity']==identity;record('vision work preserves the same character identity')
        installed=shell('pm','path',PACKAGE).decode().strip().split(':',1)[1]
        result=dict(passed=True,stage=args.stage,checks=checks,apk_sha256=shell('sha256sum',installed).decode().split()[0],scope='Local detector execution and tested ownership transitions; physical gaze/hand accuracy and sustained resources remain open')
    except Exception:
        try:args.output.with_suffix('.failure.json').write_text(json.dumps(state(),indent=2)+'\n')
        except Exception:pass
        raise
    finally:
        if original is not None:
            shell('am','force-stop',PACKAGE);write('files/preferences.json',json.dumps(original).encode())
            shell('run-as',PACKAGE,'rm','-rf','cache/vision-fixtures');shell('run-as',PACKAGE,'rm','-f','files/vision-fixture-report.json')
            if initial_permission is False and permission():
                shell('am','start','-W','-a','android.settings.APPLICATION_DETAILS_SETTINGS','-d','package:'+PACKAGE)
                # OxygenOS may retain the previous permission child page when
                # this Settings task is brought forward. Follow its current UI.
                for _ in range(4):
                    if not permission():break
                    if click(text="Don't allow",optional=True):continue
                    if click(text='Permissions',optional=True):continue
                    if click(text='Camera',optional=True):continue
                    raise AssertionError('Camera permission controls unavailable')
                wait(lambda:not permission(),'original denied camera permission restored through Android Settings')
            shell('am','start','-W','-n',COMPONENT,'--ez','pip_test_vision_fixtures','false')
        shell('rm','-f','/data/local/tmp/pip-vision-ui.xml')
    args.output.write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
