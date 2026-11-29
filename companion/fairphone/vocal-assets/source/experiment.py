"""Pip Sound Lab 004: single-voice tuned pitch anchors. numpy/scipy only."""
from pathlib import Path
import sys, inspect, csv, random
import numpy as np
from scipy import signal
from scipy.io import wavfile
import synthesize as lab
from original_synthesis import SR, PHRASES, render, save
src=inspect.getsource(lab.soft_segment).replace('def soft_segment(', 'def clean_segment(').replace('    out+=.035*np.sin(ph*1.006+.12*np.sin(ph*1.5))\n','')
exec(src,lab.__dict__)
lab.soft_segment=lab.clean_segment
NAMES=['F_reference','G_equal_temperament','H_just_intonation']
# Same pentatonic note choices for G/H. C reference aligned to A440 12-TET.
C4=440*2**(-9/12)
DEGREES=[0,2,4,7,9]
JUST=[1,9/8,5/4,3/2,5/3]
NOTES=[(o,d,C4*2**(o+s/12),C4*2**o*JUST[d]) for o in range(-4,5) for d,s in enumerate(DEGREES)]
TUNED={'01_curiosity','02_recognition','05_playfulness','06_uncertainty'}

def choices(p):
    return [min(NOTES,key=lambda n:abs(np.log2(x/n[2]))) for x in p]

def tune(key,j,style,f):
    duration,level,segments=PHRASES[key]
    if style==NAMES[0] or key not in TUNED:return f.copy()
    y=np.zeros(round(duration*SR)); rng=np.random.default_rng(1030+j)
    for start,end,knots,amp,kind in segments:
        a,b=round(start*SR),round(end*SR); original=np.array(knots)*2**(-4/12)
        selected=choices(original)
        pitches=np.array([n[2 if style==NAMES[1] else 3] for n in selected])
        y[a:b]+=amp*lab.clean_segment(b-a,pitches,kind,rng)
    y=signal.sosfilt(signal.butter(2,[100,3800],btype='bandpass',fs=SR,output='sos'),y)
    y*=np.sqrt(np.mean(f*f))/np.sqrt(np.mean(y*y))
    return y

def main(root,prior=None):
    root=Path(root); root.mkdir(parents=True,exist_ok=True); sounds={}
    with (root/'pitch_anchors.tsv').open('w') as out:
        out.write('expression\tsegment\tF_Hz\tG_Hz\tH_Hz\n')
        for j,k in enumerate(PHRASES):
            f=lab.variant(k,j,-4,True,render('synthetic',k,1030+j))
            if k in TUNED:
                for i,(_,_,knots,_,_) in enumerate(PHRASES[k][2]):
                    p=np.array(knots)*2**(-4/12); c=choices(p)
                    for x,n in zip(p,c):out.write(f'{k}\t{i+1}\t{x:.3f}\t{n[2]:.3f}\t{n[3]:.3f}\n')
            for s in NAMES:
                y=tune(k,j,s,f); assert np.isfinite(y).all() and np.max(np.abs(y))<1
                d=root/'individual'/s;d.mkdir(parents=True,exist_ok=True);save(d/(k+'.wav'),y)
                sounds[s,k]=y
            if prior:
                old=Path(prior)/'individual'/'F_clean_midpoint'/(k+'.wav')
                assert np.array_equal(wavfile.read(old)[1],wavfile.read(root/'individual'/NAMES[0]/(k+'.wav'))[1])
    for s in NAMES:lab.playlist(root,s+'_audition',[(k,s,1.05) for k in PHRASES],sounds)
    lab.playlist(root,'comparison',[(k,s,1.2 if i==2 else .6) for k in PHRASES if k in TUNED for i,s in enumerate(NAMES)],sounds)
    order=NAMES.copy(); random.Random(401).shuffle(order)
    for label,s in zip('XYZ',order):
        # No identifying metadata or timing sheet in blind track files.
        chunks=[np.zeros(round(.35*SR))]
        for k in PHRASES:chunks.extend([sounds[s,k],np.zeros(round(1.05*SR))])
        save(root/('blind_'+label+'.wav'),np.concatenate(chunks))
    (root/'blind_key.txt').write_text('\n'.join(f'{l}: {s}' for l,s in zip('XYZ',order))+'\n')
    with (root/'measurements.tsv').open('w') as f:
        f.write('expression\tvariant\tpeak_dbfs\trms_dbfs\n')
        for (s,k),y in sounds.items():f.write(f'{k}\t{s}\t{20*np.log10(np.max(np.abs(y))):.3f}\t{20*np.log10(np.sqrt(np.mean(y*y))):.3f}\n')
    print('Validated finite signals, no clipping; max peak',max(np.max(np.abs(y)) for y in sounds.values()))
    if prior:print('All seven F control samples bit-identical to Lab 003.')
if __name__=='__main__': main(sys.argv[1] if len(sys.argv)>1 else '.',sys.argv[2] if len(sys.argv)>2 else None)
