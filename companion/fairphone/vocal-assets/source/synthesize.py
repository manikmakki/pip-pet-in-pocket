"""Pip Sound Lab 002. Python + numpy + scipy; no external audio.
Run: python synthesize.py [output directory]
"""
from pathlib import Path
import sys
import numpy as np
from scipy import signal
from original_synthesis import SR, PHRASES, segment, smoothcurve, bandnoise, render, save

# Same pitch contours and phrase timing, different register and spectral texture.
VARIANTS = {'A_original':(0,False), 'B_lower':(-3,False),
            'C_warm':(-3,True), 'D_deeper_warm':(-5,True)}

def soft_segment(n,knots,kind,rng):
    t=np.arange(n)/SR; u=np.linspace(0,1,n)
    p=smoothcurve(knots,u)
    p*=1+.009*np.sin(2*np.pi*(5.6*t+.7*t*t))+.009*.28*np.sin(2*np.pi*13.3*t+.4)
    if kind=='hesitate': p*=1+.035*np.sin(2*np.pi*7.2*t)
    ph=2*np.pi*np.cumsum(p)/SR
    attack={'startle':.018,'purr':.19,'sigh':.10}.get(kind,.035)
    release={'startle':.105,'purr':.32,'sigh':.40}.get(kind,.105)
    env=np.sin(np.pi/2*np.clip(t/attack,0,1))**2*np.sin(np.pi/2*np.clip((t[-1]-t)/release,0,1))**2
    env*=.84+.16*np.sin(np.pi*u)
    if kind=='purr':
        env*=(.63+.37*np.sin(2*np.pi*(25*t+.13*np.sin(2*np.pi*.65*t))))*(.75+.25*np.sin(2*np.pi*.8*t-.7))
    elif kind=='hesitate': env*=.75+.25*np.sin(2*np.pi*4.3*t+.2)
    elif kind=='sigh': env*=1-.65*u
    idx=(.15+.18*np.sin(np.pi*u))*(.5 if kind in ('sigh','purr') else 1)
    if kind=='startle': idx*=.68
    # Rounded sine-led FM, weaker upper partials, no waveshaping saturation.
    out=np.sin(ph+idx*np.sin(2*ph+.2))+.14*np.sin(2*ph+.3)+.035*np.sin(3*ph+.6)
    out+=.035*np.sin(ph*1.006+.12*np.sin(ph*1.5))
    out+=.006*bandnoise(rng,n,430,3200)
    if kind=='purr': out+=.17*np.sin(ph*2)
    return out*env

def variant(key, j, semitones, soft, reference):
    if semitones==0 and not soft: return reference.copy()
    duration,level,segments=PHRASES[key]; y=np.zeros(round(duration*SR)); rng=np.random.default_rng(1030+j)
    ratio=2**(semitones/12)
    for start,end,knots,amp,kind in segments:
        a,b=round(start*SR),round(end*SR); pitches=np.asarray(knots)*ratio
        y[a:b]+=amp*(soft_segment(b-a,pitches,kind,rng) if soft else segment(b-a,pitches,kind,'synthetic',rng))
    y=signal.sosfilt(signal.butter(2,[100,3800 if soft else 6500],btype='bandpass',fs=SR,output='sos'),y)
    if not soft: y=np.tanh(y*.7)
    # Match phrase RMS to original (not a psychoacoustic loudness measurement).
    y*=np.sqrt(np.mean(reference**2))/(np.sqrt(np.mean(y**2))+1e-12)
    peak=np.max(np.abs(y))
    if peak>.65: y*=.65/peak
    return y

def playlist(root,name,sequence, sounds):
    chunks=[np.zeros(round(.35*SR))]; rows=[]; n=len(chunks[0]);
    for key,style,gap in sequence:
        y=sounds[style,key]; rows.append((key,style,n/SR)); silence=np.zeros(round(gap*SR)); chunks.extend((y,silence)); n+=len(y)+len(silence)
    save(root/(name+'.wav'),np.concatenate(chunks))
    with open(root/(name+'_timestamps.tsv'),'w') as f:
        f.write('expression\tvariant\tstart_seconds\n')
        for key,style,t in rows: f.write(f'{key}\t{style}\t{t:.3f}\n')

def main(root):
    root=Path(root); root.mkdir(parents=True,exist_ok=True); sounds={}
    for j,key in enumerate(PHRASES):
        ref=render('synthetic',key,1030+j)
        for style,(semi,soft) in VARIANTS.items():
            y=variant(key,j,semi,soft,ref); sounds[style,key]=y
            d=root/'individual'/style; d.mkdir(parents=True,exist_ok=True); save(d/(key+'.wav'),y)
    for style in VARIANTS:
        playlist(root,style+'_audition',[(key,style,1.05) for key in PHRASES],sounds)
    playlist(root,'comparison',[(key,s,1.5 if i==3 else .55) for key in PHRASES for i,s in enumerate(VARIANTS)],sounds)
    playlist(root,'surprise_comparison',[('04_surprise',s,.9) for s in VARIANTS],sounds)
    with open(root/'measurements.tsv','w') as f:
        f.write('expression\tvariant\tpeak_dbfs\trms_dbfs\n')
        for (s,k),y in sounds.items(): f.write(f'{k}\t{s}\t{20*np.log10(np.max(np.abs(y))):.2f}\t{20*np.log10(np.sqrt(np.mean(y*y))):.2f}\n')

if __name__=='__main__': main(sys.argv[1] if len(sys.argv)>1 else '.')
