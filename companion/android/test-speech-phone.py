#!/usr/bin/env python3
"""Prove packaged local recognition with public audio and replaceable model cache.

No microphone permission is requested or changed. The public recording never
enters production interaction or learning. Test files are removed on completion.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time

PACKAGE='org.pipcompanion.android.test'
COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
MODEL='code_cache/speech-vosk-30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498/vosk-model-small-en-us-0.15/conf/model.conf'
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--fixtures',type=Path,required=True);p.add_argument('--reference',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();checks=[];proofs=[];error=None;identity=None;preferences=None;permissions=None;model_bytes=None
    def adb(*parts,data=None):
        r=subprocess.run(['adb','-s',a.serial,*parts],input=data,capture_output=True,timeout=40)
        if r.returncode:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
        return r.stdout
    def shell(*parts):return adb('shell',shlex.join(parts))
    def read(path):return json.loads(shell('run-as',PACKAGE,'cat',path))
    def write(path,data):adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > '+path),data=data)
    def record(label):checks.append(label);print('PASS',label,flush=True)
    def wait(fn,label,seconds=60):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            try:
                value=fn()
                if value:record(label);return value
            except (KeyError,ValueError,RuntimeError):pass
            time.sleep(.25)
        raise AssertionError(label+': timed out')
    def start(fixtures=False):
        try:previous=read('files/body-status.json').get('body_generation')
        except (RuntimeError,ValueError):previous=None
        shell('am','force-stop',PACKAGE);shell('run-as',PACKAGE,'rm','-f','files/speech-fixture-report.json')
        shell('am','start','-W','-n',COMPONENT,'--ez','pip_test_speech_fixtures',str(fixtures).lower())
        def ready():
            state=read('files/body-status.json')
            return state if state.get('body_generation')!=previous and state.get('foreground') and state['character'].get('preferences_ready') else None
        return wait(ready,'foreground native body ready')
    def permission_snapshot():
        dump=shell('dumpsys','package',PACKAGE).decode()
        return [line.strip() for line in dump.splitlines() if any(k in line for k in ['android.permission.CAMERA: granted=','android.permission.RECORD_AUDIO: granted='])]
    def proof():
        result=wait(lambda:read('files/speech-fixture-report.json'),'isolated speech proof finishes')
        proofs.append(result);assert result['passed'],result
        assert result['simulated'] and not result['production_input'] and not result['microphone_opened'] and not result['character_effects']
        assert len(result['tests'])==13 and all(t['passed'] for t in result['tests'])
        reference=json.loads(a.reference.read_text());cases={t['name']:t for t in result['tests']}
        assert result['fixture_sha256']==reference['fixture_sha256']==hashlib.sha256((a.fixtures/'test.wav').read_bytes()).hexdigest()
        assert cases['batch']['text']==reference['batch']['text'] and cases['stream']['text']==reference['stream']['text']
        assert cases['batch']['audio_seconds']==reference['batch']['audio_seconds']
        record('Android batch and streaming transcript match unchanged Fairphone Vosk 0.3.45 code')
        assert cases['stream']['nonempty_partials']>0 and result['cancel_seconds']<2
        record('actual ARM64 decoder passes 13 bounds, partial, cancellation and recovery cases')
        assert result['engine']['frames']<=240000 and not result['engine']['stream_open'] and not result['engine']['pcm_retained']
        record('utterance decoder is closed and retains no PCM')
        assert '(running)' not in shell('cmd','appops','get',PACKAGE,'RECORD_AUDIO').decode()
        record('OS confirms fixture recognition did not open the microphone')
        return result
    try:
        shell('input','keyevent','224');shell('wm','dismiss-keyguard');s=start()
        preferences=shell('run-as',PACKAGE,'cat','files/preferences.json');permissions=permission_snapshot();identity=s['character']['context']['identity']
        assert not s['character']['passive_vision'] and not s['character']['passive_acoustic'],'Turn off passive camera and sound awareness before isolated model verification'
        shell('run-as',PACKAGE,'mkdir','-p','cache/speech-fixtures');write('cache/speech-fixtures/test.wav',(a.fixtures/'test.wav').read_bytes())
        start(True);proof();model_bytes=shell('run-as',PACKAGE,'cat',MODEL)
        before=shell('run-as',PACKAGE,'stat','-c','%i:%Y:%s',MODEL)
        start(True);proof();assert shell('run-as',PACKAGE,'stat','-c','%i:%Y:%s',MODEL)==before
        record('validated model cache is reused across process restart')
        shell('am','force-stop',PACKAGE);write(MODEL,b'corrupted public model cache\n')
        start(True);proof();assert shell('run-as',PACKAGE,'cat',MODEL)==model_bytes
        record('corrupt model cache is detected and rebuilt from verified packaged bytes')
        assert shell('run-as',PACKAGE,'cat','files/preferences.json')==preferences and permission_snapshot()==permissions
        assert read('files/body-status.json')['character']['context']['identity']==identity
        record('character identity, preferences and runtime permissions are unchanged')
    except Exception as e:error=str(e);raise
    finally:
        try:
            shell('am','force-stop',PACKAGE)
            if model_bytes is not None:write(MODEL,model_bytes)
            shell('run-as',PACKAGE,'rm','-rf','cache/speech-fixtures')
            start()
        finally:
            apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk'
            a.output.write_text(json.dumps(dict(passed=error is None,error=error,checks=checks,proofs=proofs,apk_sha256=hashlib.sha256(apk.read_bytes()).hexdigest()),indent=2)+'\n')
if __name__=='__main__':main()
