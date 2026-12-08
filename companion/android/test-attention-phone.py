#!/usr/bin/env python3
"""ARM64 attention timelines compared with fixed unchanged Python references.

Standalone actors open no microphone/camera/speaker/network and cannot mutate
the live character. Only fixed public fixture/reference text is saved.
"""
import argparse,hashlib,json,math,shlex,subprocess,time
from pathlib import Path
PACKAGE='org.pipcompanion.android.test'
COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--fixtures',required=True,type=Path);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args();checks=[];metrics={};error=None;proof=None;original=None;permissions=None
    def adb(*args,data=None):
        r=subprocess.run(['adb','-s',a.serial,*args],input=data,capture_output=True,timeout=35)
        if r.returncode:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
        return r.stdout
    def shell(*args,**kwargs):return adb('shell',shlex.join(args),**kwargs)
    def read(path):return json.loads(shell('run-as',PACKAGE,'cat',path))
    def state():return read('files/body-status.json')
    def record(label):checks.append(label);print('PASS',label,flush=True)
    def wait(fn,label,seconds=30):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            try:
                value=fn()
                if value:record(label);return value
            except (RuntimeError,KeyError,ValueError):pass
            time.sleep(.15)
        raise AssertionError(label+': timed out')
    def permission_state():
        return [l.strip() for l in shell('dumpsys','package',PACKAGE).decode().splitlines() if any(k in l for k in ['android.permission.CAMERA: granted=','android.permission.RECORD_AUDIO: granted='])]
    def compare(actual,expected,path='root'):
        if isinstance(expected,dict):
            assert isinstance(actual,dict) and set(actual)==set(expected),path+': keys'
            for k in expected:compare(actual[k],expected[k],path+'.'+k)
        elif isinstance(expected,list):
            assert isinstance(actual,list) and len(actual)==len(expected),path+': length'
            for i,(left,right) in enumerate(zip(actual,expected)):compare(left,right,f'{path}[{i}]')
        elif isinstance(expected,(float,int)) and not isinstance(expected,bool):assert isinstance(actual,(float,int)) and not isinstance(actual,bool) and math.isclose(actual,expected,rel_tol=1e-12,abs_tol=1e-9),path+': number'
        else:assert actual==expected,path+': value'
    try:
        apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk'
        path=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:')
        metrics['apk_sha256']=shell('sha256sum',path).decode().split()[0]
        assert metrics['apk_sha256']==hashlib.sha256(apk.read_bytes()).hexdigest();record('installed build fingerprint verified')
        shell('input','keyevent','224');shell('wm','dismiss-keyguard')
        old=state();identity=old['character']['context']['identity'];original=shell('run-as',PACKAGE,'cat','files/preferences.json');permissions=permission_state()
        prefs=json.loads(original);assert not any(prefs.get(k,False) for k in ['passive_vision','passive_acoustic','vocal_enabled'])
        raw=(a.fixtures/'fixtures.json').read_bytes();reference=json.loads((a.fixtures/'reference.json').read_text());assert hashlib.sha256(raw).hexdigest()==reference['fixture_sha256']
        shell('run-as',PACKAGE,'mkdir','-p','cache/attention-fixtures')
        adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > cache/attention-fixtures/fixtures.json'),data=raw)
        shell('am','force-stop',PACKAGE);shell('run-as',PACKAGE,'rm','-f','files/attention-fixture-report.json')
        shell('am','start','-W','-n',COMPONENT,'--ez','pip_test_attention','true')
        def ready():
            s=state();return s if s['body_generation']!=old['body_generation'] and s['foreground'] and s['character']['preferences_ready'] else None
        first=wait(ready,'fresh foreground native face and character ready');pid=first['speech']['main_pid']
        proof=wait(lambda:read('files/attention-fixture-report.json'),'standalone ARM64 attention timelines finish',45)
        assert proof['passed'],proof.get('error')
        assert proof['fixture_sha256']==reference['fixture_sha256'];record('device consumed the exact fixed public fixture bytes')
        compare(proof['cases'],reference['cases']);metrics['cases']=len(proof['cases']);metrics['snapshots']=proof['snapshots']
        assert metrics['cases']==13 and metrics['snapshots']==212
        record('13 ARM64 timelines and 212 full state snapshots match unchanged Fairphone Python')
        wait(lambda:state()['frames']>first['frames']+20,'native face keeps drawing after standalone actor proof')
        after=state();assert after['speech']['main_pid']==pid and after['body_generation']==first['body_generation'];record('proof leaves the same face process and body alive')
        assert after['character']['context']['counts']==first['character']['context']['counts'];record('standalone actor replies and simulated pursuits do not become live touch experience')
        assert not after['vision']['requested'] and not after['audio']['acoustic'].get('active') and not after['audio']['acoustic'].get('voice_active') and not after['audio'].get('speech_playing') and not after['speech']['bound']
        for op in ['CAMERA','RECORD_AUDIO']:assert '(running)' not in shell('cmd','appops','get',PACKAGE,op).decode()
        record('OS and app ownership show no microphone camera or speech worker use')
        assert permission_state()==permissions and shell('run-as',PACKAGE,'cat','files/preferences.json')==original and after['character']['context']['identity']==identity
        record('identity saved preferences and runtime permissions remain unchanged')
        x1,y1,x2,y2=map(float,after['viewport'].split(','));ox,oy=map(float,after['view_origin'].split(','))
        gestures=after['completed_gestures'];shell('input','tap',str(round(ox+(x1+x2)/2)),str(round(oy+(y1+y2)/2)))
        wait(lambda:state()['completed_gestures']>gestures,'real app touch remains available after actor proof')
    except Exception as e:error=type(e).__name__+': '+str(e)
    finally:
        try:
            shell('run-as',PACKAGE,'rm','-f','cache/attention-fixtures/fixtures.json','files/attention-fixture-report.json')
            if original is not None:assert shell('run-as',PACKAGE,'cat','files/preferences.json')==original and permission_state()==permissions
            record('public fixture removed and original app choices retained')
        except Exception as e:error=(error+'; ' if error else '')+'cleanup: '+str(e)
        result=dict(passed=error is None,checks=checks,metrics=metrics,error=error,proof=proof)
        a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n')
    if error:raise SystemExit(error)
if __name__=='__main__':main()
