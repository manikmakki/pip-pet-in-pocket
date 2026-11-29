"""Offline surprise derivatives; original F master is never overwritten.

Run: python3 surprise_variants.py [OUTPUT_DIRECTORY]
Uses standard-library linear interpolation; pitch and duration change together.
"""
import argparse
import array
import hashlib
import json
from pathlib import Path
import sys
import wave


def generate(output):
    source=Path(__file__).resolve().parent.parent/'04_surprise.wav'
    master_sha=hashlib.sha256(source.read_bytes()).hexdigest()
    with wave.open(str(source),'rb') as audio:
        if (audio.getframerate(),audio.getnchannels(),audio.getsampwidth())!=(44100,1,2):
            raise ValueError('Expected the original 44.1 kHz mono s16 master')
        samples=array.array('h',audio.readframes(audio.getnframes()))
    if sys.byteorder!='little':samples.byteswap()
    output=Path(output);output.mkdir(parents=True,exist_ok=True);entries=[]
    for label,semitones in [('low',-.5),('high',.5)]:
        ratio=2**(semitones/12)
        shifted=array.array('h')
        for frame in range(round(len(samples)/ratio)):
            position=min(frame*ratio,len(samples)-1);left=int(position);fraction=position-left
            shifted.append(round(samples[left]*(1-fraction)+samples[min(left+1,len(samples)-1)]*fraction))
        frames=len(shifted)
        if sys.byteorder!='little':shifted.byteswap()
        name='04_surprise_'+label+'.wav';path=output/name
        with wave.open(str(path),'wb') as audio:
            audio.setparams((1,2,44100,0,'NONE','not compressed'));audio.writeframes(shifted.tobytes())
        entries.append({'name':name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
            'bytes':path.stat().st_size,'duration_s':frames/44100,'sample_rate':44100,'channels':1,'bits':16,
            'derived_from':'04_surprise.wav','master_sha256':master_sha,'semitones':semitones,
            'method':'Offline linear interpolation; linked pitch/duration, no gain or EQ'})
    return entries


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',nargs='?',type=Path,default=Path(__file__).resolve().parent.parent)
    print(json.dumps(generate(parser.parse_args().output),indent=2))
