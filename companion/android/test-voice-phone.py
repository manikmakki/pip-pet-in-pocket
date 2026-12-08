#!/usr/bin/env python3
"""Isolated public Amy/eSpeak synthesis, reference phonemes and model recovery.

Never opens a microphone/speaker or changes app preferences/permissions. Only
fixed public synthesized WAV fixtures are copied out, then removed from the app.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shlex
import subprocess
import time
import wave

PACKAGE='org.pipcompanion.android.test'
COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--recognition-runtime',type=Path);p.add_argument('--reference-audio',type=Path)
    a=p.parse_args();checks=[];proofs=[];error=None;installed_hash=None;original_cache=None;cache_path=None;exports={}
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
        shell('am','force-stop',PACKAGE);shell('run-as',PACKAGE,'rm','-f','files/voice-fixture-report.json')
        shell('am','start','-W','-n',COMPONENT,'--ez','pip_test_voice_fixtures',str(fixtures).lower())
        def ready():
            s=read('files/body-status.json')
            return s if s.get('body_generation')!=previous and s.get('foreground') and s['character'].get('preferences_ready') else None
        return wait(ready,'fresh foreground native body ready')
    def permission_snapshot():
        dump=shell('dumpsys','package',PACKAGE).decode()
        return [line.strip() for line in dump.splitlines() if any(k in line for k in ['android.permission.CAMERA: granted=','android.permission.RECORD_AUDIO: granted='])]
    reference=json.loads(a.reference.read_text())
    def proof(export=False):
        r=wait(lambda:read('files/voice-fixture-report.json'),'public native voice proof finishes');proofs.append(r)
        assert r['passed'],r
        assert r['simulated'] and not any(r[k] for k in ['production_input','microphone_opened','speaker_opened','character_effects'])
        assert len(r['tests'])==17 and all(t['passed'] for t in r['tests'])
        record('17 native voice, fallback, bounds, cancellation and recovery cases pass')
        assert r['phonemes']==reference['phonemes']
        record('all eight phoneme and ID vectors match unchanged Fairphone Piper 1.8.0')
        cases={t['name']:t for t in r['tests']}
        for name,engine in [('amy','piper-amy-low'),('fallback','espeak-ng')]:
            actual=cases[name];expected=reference['audio'][name]
            assert actual['engine']==engine and actual['sample_rate']==expected['sample_rate']
            # Neural timing varies with its stochastic durations. The older
            # deterministic fallback should preserve its terminal pause closely.
            limit=.15*expected['audio_seconds'] if name=='amy' else .03
            assert abs(actual['audio_seconds']-expected['audio_seconds'])<=limit,(name,'duration',actual,expected)
            assert .7<actual['rms']/expected['rms']<1.3,(name,'energy')
            if name=='amy':assert actual['peak']==32767 and actual['provider']=='CPUExecutionProvider' and actual['inference_threads']==1
            if export:
                path=a.output.with_name(a.output.stem+'.public-'+name+'.wav');path.write_bytes(shell('run-as',PACKAGE,'cat','cache/voice-fixtures/'+name+'.wav'))
                with wave.open(str(path)) as w:
                    assert (w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes())==(1,2,actual['sample_rate'],actual['frames'])
                    assert hashlib.sha256(w.readframes(w.getnframes())).hexdigest()==actual['pcm_sha256']
                exports[name]=str(path)
        record('actual mono PCM, voice rates, normalized Amy peak and reference duration/energy agree')
        for name in ['cancel_running_amy','cancel_running_fallback']:
            assert cases[name]['native_active_observed'] and cases[name]['seconds']<2
        record('both engines cancel after native work starts and accept a fresh utterance')
        assert '(running)' not in shell('cmd','appops','get',PACKAGE,'RECORD_AUDIO').decode()
        assert not read('files/audio-status.json').get('active')
        record('OS microphone and existing output owner stay inactive during synthesis')
    try:
        apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk'
        paths=shell('pm','path',PACKAGE).decode().strip().splitlines();assert len(paths)==1 and paths[0].startswith('package:')
        installed_hash=shell('sha256sum',paths[0].removeprefix('package:')).decode().split()[0]
        assert installed_hash==hashlib.sha256(apk.read_bytes()).hexdigest();record('installed APK fingerprint matches the tested build')
        shell('input','keyevent','224');shell('wm','dismiss-keyguard');s=start()
        preferences=shell('run-as',PACKAGE,'cat','files/preferences.json');permissions=permission_snapshot();identity=s['character']['context']['identity']
        saved=json.loads(preferences)
        assert not any(saved.get(k,False) for k in ['passive_vision','passive_acoustic','vocal_enabled']),'Use the isolated profile with camera, sound awareness and nonverbal calls off'
        start(True);proof(True)
        spec=json.loads((Path(__file__).resolve().parent/'app/build/pip-tts-assets/tts/amy.json').read_text())
        cache_path='code_cache/tts-amy-'+spec['sha256'][:16]+'/en_US-amy-low.onnx.json';original_cache=shell('run-as',PACKAGE,'cat',cache_path)
        before=shell('run-as',PACKAGE,'stat','-c','%i:%Y:%s',cache_path)
        start(True);proof();assert before==shell('run-as',PACKAGE,'stat','-c','%i:%Y:%s',cache_path)
        record('verified primary voice cache is reused across process restart')
        shell('am','force-stop',PACKAGE);write(cache_path,b'corrupt public voice configuration\n')
        start(True);proof();assert shell('run-as',PACKAGE,'cat',cache_path)==original_cache
        record('corrupt public voice cache is rebuilt from packaged verified bytes')
        assert shell('run-as',PACKAGE,'cat','files/preferences.json')==preferences and permission_snapshot()==permissions
        assert read('files/body-status.json')['character']['context']['identity']==identity
        record('character identity, preferences and permissions remain unchanged')
        if a.recognition_runtime:
            assert a.reference_audio is not None
            source=Path(__file__).resolve().parent.parent/'fairphone/speech.py'
            spec=importlib.util.spec_from_file_location('pip_voice_asr',source);speech=importlib.util.module_from_spec(spec);spec.loader.exec_module(speech)
            engine=speech.Vosk(a.recognition_runtime);transcripts={}
            try:
                for name,path in exports.items():
                    texts=[]
                    for wav in [a.reference_audio/(name+'.wav'),Path(path)]:
                        pcm=subprocess.check_output(['ffmpeg','-v','error','-i',str(wav),'-f','s16le','-ar','16000','-ac','1','pipe:1'])
                        texts.append(engine.recognize(pcm)['text'])
                    assert texts[0]==texts[1] and texts[1],(name,texts)
                    if name=='amy':assert 'good morning' in texts[1] and 'play together' in texts[1],(name,texts)
                    transcripts[name]=texts
                record('unchanged offline recognizer hears the same public phrase in reference and Android voices')
                proofs[0]['public_asr_comparison']=transcripts
            finally:engine.close()
    except Exception as e:error=str(e);raise
    finally:
        try:
            shell('am','force-stop',PACKAGE)
            if cache_path is not None and original_cache is not None:write(cache_path,original_cache)
            shell('run-as',PACKAGE,'rm','-rf','cache/voice-fixtures');start()
        finally:a.output.write_text(json.dumps(dict(passed=error is None,error=error,checks=checks,proofs=proofs,apk_sha256=installed_hash,public_audio_exports=exports),indent=2)+'\n')
if __name__=='__main__':main()
