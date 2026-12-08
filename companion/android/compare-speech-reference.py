#!/usr/bin/env python3
"""Run unchanged Fairphone speech.py against the public fixture, without capture.

--runtime has runtime/libvosk.so and runtime/vosk-model-small-en-us-0.15 from
Vosk 0.3.45 for this host. This verification runtime is never packaged in Android.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import time
import wave

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--runtime',type=Path,required=True);p.add_argument('--fixture',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();source=Path(__file__).resolve().parent.parent/'fairphone/speech.py'
    spec=importlib.util.spec_from_file_location('pip_original_speech',source);speech=importlib.util.module_from_spec(spec);spec.loader.exec_module(speech)
    with wave.open(str(a.fixture)) as w:
        assert (w.getnchannels(),w.getsampwidth(),w.getframerate())==(1,2,16000);pcm=w.readframes(w.getnframes())
    engine=speech.Vosk(a.runtime)
    try:
        batch=engine.recognize(pcm);stream=engine.stream();segments=[];partials=0;start=time.monotonic()
        for at in range(0,len(pcm),4000):
            result=stream.feed(pcm[at:at+4000]);segments.append(result['text']);partials+=bool(result['partial'])
        segments.append(stream.feed(b'',True)['text']);del stream
        result=dict(batch=batch,stream=dict(text=' '.join(t for t in segments if t).strip(),nonempty_partials=partials,decode_seconds=time.monotonic()-start),
            fixture_sha256=sha(a.fixture),source_sha256=sha(source),library_sha256=sha(a.runtime/'runtime/libvosk.so'),runtime='vosk-0.3.45',simulated=True,production_input=False)
        a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
    finally:engine.close()
if __name__=='__main__':main()
