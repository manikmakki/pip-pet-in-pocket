#!/usr/bin/env python3
"""Real remote speech IPC, native failure containment and foreground revocation.

Only the pinned public recording and fixed public synthesized speech are used.
No microphone/speaker is opened. Preserves identity, preferences and permissions.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import struct
import time
import xml.etree.ElementTree as ET
import zipfile

PACKAGE='org.pipcompanion.android.test'
COMPONENT=PACKAGE+'/org.pipcompanion.android.MainActivity'
LIBRARIES=['libvosk.so','libpip_recognizer.so','libpip_amy.so','libpip_espeak.so','libonnxruntime.so']
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--serial',required=True);p.add_argument('--fixtures',type=Path,required=True)
    p.add_argument('--reference',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();checks=[];trace=[];proof=None;error=None;installed=None;maps_seen=set();workers=set();ranges={};package_path=''
    def adb(*parts,data=None,allow_failure=False):
        r=subprocess.run(['adb','-s',a.serial,*parts],input=data,capture_output=True,timeout=35)
        if r.returncode and not allow_failure:raise RuntimeError(r.stderr.decode(errors='replace') or r.stdout.decode(errors='replace'))
        return r.stdout+r.stderr if allow_failure else r.stdout
    def shell(*parts,**kwargs):return adb('shell',shlex.join(parts),**kwargs)
    def read(path):return json.loads(shell('run-as',PACKAGE,'cat',path))
    def state():return read('files/body-status.json')
    def record(label):checks.append(label);print('PASS',label,flush=True)
    def wait(fn,label,seconds=30):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            try:
                value=fn()
                if value:record(label);return value
            except (KeyError,ValueError,RuntimeError):pass
            time.sleep(.2)
        raise AssertionError(label+': timed out')
    def start(mode=None):
        try:old=state().get('body_generation')
        except (RuntimeError,ValueError):old=None
        shell('am','force-stop',PACKAGE);shell('run-as',PACKAGE,'rm','-f','files/speech-broker-report.json')
        options=['--ez','pip_test_'+mode,'true'] if mode else []
        shell('am','start','-W','-n',COMPONENT,*options)
        def ready():
            s=state();return s if s.get('body_generation')!=old and s.get('foreground') and s['character'].get('preferences_ready') and 'speech' in s else None
        return wait(ready,'fresh foreground body and character ready')
    def permissions():
        return [l.strip() for l in shell('dumpsys','package',PACKAGE).decode().splitlines() if any(k in l for k in ['android.permission.CAMERA: granted=','android.permission.RECORD_AUDIO: granted='])]
    def libraries(pid):
        raw=shell('run-as',PACKAGE,'cat',f'/proc/{pid}/maps').decode();found=set()
        for line in raw.splitlines():
            parts=line.split(maxsplit=5)
            if len(parts)<6 or 'x' not in parts[1]:continue
            path=parts[5];offset=int(parts[2],16)
            for name,(begin,end) in ranges.items():
                if name in path or package_path in path and begin<=offset<end:found.add(name)
        return found
    def worker_gone():return not shell('pidof',PACKAGE+':speech',allow_failure=True).strip()
    def click(text=None,desc=None):
        shell('uiautomator','dump','/data/local/tmp/pip-broker-ui.xml')
        root=ET.fromstring(shell('cat','/data/local/tmp/pip-broker-ui.xml'))
        n=next(n for n in root.iter('node') if (text and n.get('text','').casefold()==text.casefold()) or (desc and n.get('content-desc')==desc))
        x,y,x2,y2=map(int,re.findall(r'\d+',n.get('bounds')));shell('input','tap',str((x+x2)//2),str((y+y2)//2))
    try:
        apk=Path(__file__).resolve().parent/'app/build/outputs/apk/debug/app-debug.apk'
        with zipfile.ZipFile(apk) as archive,apk.open('rb') as stream:
            for entry in archive.infolist():
                if entry.filename.startswith('lib/arm64-v8a/') and entry.filename.endswith('.so'):
                    assert entry.compress_type==zipfile.ZIP_STORED
                    stream.seek(entry.header_offset+26);name_size,extra_size=struct.unpack('<HH',stream.read(4))
                    begin=entry.header_offset+30+name_size+extra_size
                    ranges[Path(entry.filename).name]=(begin,begin+entry.file_size)
        package_path=shell('pm','path',PACKAGE).decode().strip().removeprefix('package:')
        installed=shell('sha256sum',package_path).decode().split()[0];assert installed==hashlib.sha256(apk.read_bytes()).hexdigest()
        record('installed build fingerprint verified')
        shell('input','keyevent','224');shell('wm','dismiss-keyguard');s=start()
        identity=s['character']['context']['identity'];prefs=shell('run-as',PACKAGE,'cat','files/preferences.json');perms=permissions()
        assert not any(json.loads(prefs).get(k,False) for k in ['passive_vision','passive_acoustic','vocal_enabled'])
        shell('run-as',PACKAGE,'mkdir','-p','cache/speech-fixtures')
        adb('shell','run-as',PACKAGE,'sh','-c',shlex.quote('cat > cache/speech-fixtures/test.wav'),data=(a.fixtures/'test.wav').read_bytes())
        first=start('speech_broker');main_pid=first['speech']['main_pid'];generation=first['body_generation'];first_frames=first['frames'];started=time.monotonic()
        end=started+140
        while time.monotonic()<end:
            try:
                s=state();assert s['speech']['main_pid']==main_pid and s['body_generation']==generation
                assert shell('pidof',PACKAGE).decode().strip()==str(main_pid)
                assert s['foreground'],'Face lost foreground during remote fault proof'
                trace.append(dict(at_ms=s['diagnostic_at_ms'],frames=s['frames'],worker_pid=s['speech']['worker_pid'],op=s['speech']['op'],reason=s['speech']['reason']))
                live=shell('pidof',PACKAGE+':speech',allow_failure=True).decode().strip()
                worker=int(live) if live.isdigit() else 0
                if worker:
                    workers.add(worker)
                    try:maps_seen.update(libraries(worker))
                    except RuntimeError:pass # A deliberately terminated worker can disappear between reads.
                try:proof=read('files/speech-broker-report.json')
                except RuntimeError:proof=None
                if proof is not None:break
            except ValueError:pass # Bounded developer snapshots can be replaced during a read.
            time.sleep(.15)
        assert proof is not None and proof['passed'],proof
        assert all(t['passed'] for t in proof['tests']) and len(proof['tests'])==18
        record('18 remote engine, consecutive PCM, stale reply and fault/recovery cases pass')
        assert state()['frames']-first_frames>100
        record('the same face process and native body keep drawing through worker faults')
        main_libraries=libraries(main_pid)
        assert 'libpip_face.so' in main_libraries and 'libpip_face.so' not in maps_seen and not set(LIBRARIES)&main_libraries and set(LIBRARIES)<=maps_seen,(main_libraries,maps_seen)
        record('speech libraries are resident in worker processes and absent from the face process')
        tests={t['name']:t for t in proof['tests']}
        reference=json.loads(a.reference.read_text());assert tests['public_batch_recognition']['text']==reference['batch']['text']
        record('remote public recognition matches unchanged Fairphone code')
        assert tests['pcm_larger_than_binder_limit_uses_pipe']['bytes']>1048576
        record('synthesized PCM exceeding one megabyte crosses the bounded pipe')
        assert tests['actual_in_transit_reply_rejected']['stale_results']>0
        record('an actual delayed IPC result is rejected after cancellation')
        assert tests['test_stall_does_not_complete_old_job']['elapsed_ms']<3000
        assert tests['test_wait_does_not_complete_old_job']['elapsed_ms']<1800
        assert tests['test_crash_does_not_complete_old_job']['elapsed_ms']<5000
        record('native stall, service-lease expiry and native abort recover with fresh workers')
        assert '(running)' not in shell('cmd','appops','get',PACKAGE,'RECORD_AUDIO').decode() and not read('files/audio-status.json').get('active')
        record('public speech proof opens neither microphone nor existing audio output')
        before=state();v=list(map(float,before['viewport'].split(',')));o=list(map(float,before['view_origin'].split(',')))
        shell('input','tap',str(round(o[0]+(v[0]+v[2])/2)),str(round(o[1]+(v[1]+v[3])/2)))
        wait(lambda:state()['completed_gestures']>before['completed_gestures'],'real touch remains responsive after native failure')
        wait(worker_gone,'completed proof leaves no worker process')
        s=start('speech_warm');wait(lambda:state()['speech']['ready'] and not state()['speech']['active'],'models warm in the remote foreground worker')
        s=state();v=list(map(float,s['viewport'].split(',')));o=list(map(float,s['view_origin'].split(',')))
        shell('input','tap',str(round(o[0]+(v[0]+v[2])/2)),str(round(o[1]+(v[1]+v[3])/2)))
        click(desc='Settings');wait(worker_gone,'Settings revokes and closes the worker')
        click(text='Done');assert not state()['speech']['active'];record('closing Settings does not replay prior work')
        start('speech_warm');wait(lambda:state()['speech']['ready'] and not state()['speech']['active'],'a new explicit request warms a fresh worker')
        shell('input','keyevent','3');wait(worker_gone,'Home unbinds and stops the remote process')
        time.sleep(1);assert worker_gone();record('no background service restart or retained speech job')
        shell('am','start','-W','-n',COMPONENT);wait(lambda:state()['foreground'],'ordinary foreground returns')
        assert not state()['speech']['bound'];record('foreground return does not replay or rebind old speech work')
        denied=shell('am','startservice','-n',PACKAGE+'/org.pipcompanion.android.SpeechEngineService',allow_failure=True).decode()
        assert 'not exported' in denied or 'Permission Denial' in denied,denied;record('Android rejects external access to the private speech service')
        assert shell('run-as',PACKAGE,'cat','files/preferences.json')==prefs and permissions()==perms
        assert state()['character']['context']['identity']==identity
        record('character identity, preferences and permissions remain unchanged')
    except Exception as e:error=str(e);raise
    finally:
        try:
            shell('am','force-stop',PACKAGE);shell('run-as',PACKAGE,'rm','-rf','cache/speech-fixtures');start()
        finally:a.output.write_text(json.dumps(dict(passed=error is None,error=error,checks=checks,proof=proof,trace=trace,observed_workers=sorted(workers),worker_speech_libraries=sorted(maps_seen),apk_sha256=installed),indent=2)+'\n')
if __name__=='__main__':main()
