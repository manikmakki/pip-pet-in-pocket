#!/usr/bin/env python3
"""Unchanged Fairphone Amy/eSpeak code on an isolated host ABI reference runtime.

Exports fixed public speech only, never microphone input or character material.
--runtime contains neural/python, neural/model and tts as expected by speech.py.
"""
import argparse
import array
import hashlib
import importlib.util
import json
from pathlib import Path
import math
import sys
import wave

PHRASE="Good morning. Let's play together."
TEXTS=[PHRASE,"Hello, friend; how are you? Let's play!","I see 12 pebbles and 3 fireflies.",
       "Café naïve déjà vu — hello, 世界.","Say [[həˈloʊ]] again.","[[həˈloʊ]]","One.\nTwo!","[[\u0085həˈloʊ\u0085]]"]
def statistics(path):
    with wave.open(str(path)) as w:
        assert w.getnchannels()==1 and w.getsampwidth()==2;rate=w.getframerate();data=w.readframes(w.getnframes())
    samples=array.array('h',data)
    if sys.byteorder!='little':samples.byteswap()
    return dict(sample_rate=rate,frames=len(samples),audio_seconds=len(samples)/rate,peak=max(abs(x) for x in samples),
                rms=math.sqrt(sum(x*x for x in samples)/len(samples))/32768,pcm_sha256=hashlib.sha256(data).hexdigest())
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--runtime',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--audio-output',type=Path,required=True)
    a=p.parse_args();source=Path(__file__).resolve().parent.parent/'fairphone/speech.py'
    spec=importlib.util.spec_from_file_location('pip_original_voice',source);speech=importlib.util.module_from_spec(spec);spec.loader.exec_module(speech)
    primary=speech.Piper(a.runtime);fallback=speech.ESpeak(a.runtime)
    phonemes=[]
    for text in TEXTS:
        sentences=primary.voice.phonemize(text)
        phonemes.append(dict(text=text,sentences=[dict(phones=p,ids=primary.voice.phonemes_to_ids(p)) for p in sentences]))
    a.audio_output.mkdir(parents=True,exist_ok=True);audio={}
    for name,engine in [('amy',primary),('fallback',fallback)]:
        path=a.audio_output/(name+'.wav');metadata=engine.synthesize(PHRASE,path);audio[name]={**metadata,**statistics(path)}
    import piper.voice
    result=dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),piper_python_sha256=hashlib.sha256(Path(piper.voice.__file__).read_bytes()).hexdigest(),
        simulated=True,production_input=False,phrase=PHRASE,phonemes=phonemes,audio=audio)
    a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(audio,indent=2))
if __name__=='__main__':main()
