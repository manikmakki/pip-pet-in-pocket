"""Original Pip vocalization sketches. Requires Python, numpy, scipy.
Run: python synthesize.py .
All sounds are synthesized, no recordings or external assets.
"""
from pathlib import Path
import sys
import numpy as np
from scipy import signal
from scipy.io import wavfile

SR=44100
# duration, relative level, phrase segments: (start, end, pitch knots, loudness, texture)
PHRASES={
 '01_curiosity': (0.54, .65, [(0.025,.48,[490,475,560,770,720],1,'call')]),
 '02_recognition': (.76,.69, [(0.025,.28,[540,660,590],.86,'call'),(.33,.72,[570,730,660,520],1,'call')]),
 '03_contentment': (2.45,.52, [(0.02,2.41,[175,195,180,205,170],1,'purr')]),
 '04_surprise': (.32,.86, [(0.008,.255,[490,960,790,470],1,'startle')]),
 '05_playfulness': (1.12,.72, [(0.02,.28,[550,730,590],.8,'call'),(.30,.54,[650,875,690],1,'call'),(.59,1.06,[560,730,590,800,530],.88,'call')]),
 '06_uncertainty': (.91,.58, [(0.025,.85,[430,495,455,515,390],1,'hesitate')]),
 '07_relaxation': (1.28,.51, [(0.02,1.22,[460,415,340,285,210],1,'sigh')]),
}
STYLES=['synthetic','organic','biomechanical']

def bandnoise(rng,n,lo,hi):
    sos=signal.butter(2,[lo,hi],btype='bandpass',fs=SR,output='sos')
    y=signal.sosfilt(sos,rng.standard_normal(n))
    return y/(np.std(y)+1e-9)

def smoothcurve(knots,u):
    # cosine interpolation, continuous slope at knots
    z=u*(len(knots)-1); i=np.minimum(z.astype(int),len(knots)-2)
    w=(1-np.cos(np.pi*(z-i)))/2
    k=np.asarray(knots); return k[i]*(1-w)+k[i+1]*w

def segment(n,knots,kind,style,rng):
    t=np.arange(n)/SR; u=np.linspace(0,1,n)
    p=smoothcurve(knots,u)
    # deliberate phrase contours shared across the three sonic identities
    if style=='organic': p*=.86
    elif style=='biomechanical': p*=.94
    vibrato={'synthetic':.009,'organic':.024,'biomechanical':.015}[style]
    p*=1+vibrato*np.sin(2*np.pi*(5.6*t+.7*t*t))+vibrato*.28*np.sin(2*np.pi*13.3*t+.4)
    if kind=='hesitate': p*=1+.035*np.sin(2*np.pi*7.2*t)
    ph=2*np.pi*np.cumsum(p)/SR
    attack={'startle':.012,'purr':.19,'sigh':.10}.get(kind,.035)
    release={'startle':.09,'purr':.32,'sigh':.40}.get(kind,.105)
    env=np.sin(np.pi/2*np.clip(t/attack,0,1))**2 * np.sin(np.pi/2*np.clip((t[-1]-t)/release,0,1))**2
    env*=.84+.16*np.sin(np.pi*u)
    if kind=='purr':
        # A resonant hum with overlapping pulse trains; harmonics survive phone speakers.
        pulse=.63+.37*np.sin(2*np.pi*(25*t+.13*np.sin(2*np.pi*.65*t)))
        breath=.75+.25*np.sin(2*np.pi*.8*t-.7)
        env*=pulse*breath
    elif kind=='hesitate': env*=.75+.25*np.sin(2*np.pi*4.3*t+.2)
    elif kind=='sigh': env*=1-.65*u
    # Warm two-operator FM rather than a pure notification sine tone.
    idx=(.34+.38*np.sin(np.pi*u))*(.5 if kind in ('sigh','purr') else 1)
    synth=np.sin(ph+idx*np.sin(2*ph+.2))+.22*np.sin(2*ph+.3)+.075*np.sin(3*ph+.6)
    synth+=.07*np.sin(ph*1.006+.3*np.sin(ph*1.5))
    # Harmonic source shaped by moving vocal resonances, plus breath texture.
    f1=650+260*np.sin(np.pi*u); f2=1520+260*np.cos(np.pi*u)
    if kind=='purr': f1=410+100*np.sin(2*np.pi*.8*t); f2=1000+100*np.cos(2*np.pi*.8*t)
    if kind=='sigh': f1=520+100*(1-u); f2=1250-200*u
    voice=np.zeros(n)
    for h in range(1,17):
        f=h*p
        weight=(.28+1.05*np.exp(-.5*((f-f1)/260)**2)+.65*np.exp(-.5*((f-f2)/430)**2))/h**.8
        voice+=weight*np.sin(h*ph+.32*h+.05*np.sin(2*np.pi*3.3*t+h))
    voice/=1.7
    breath_noise=bandnoise(rng,n,430,4600)
    low_noise=bandnoise(rng,n,180,1350)
    breath_amt={'sigh':.25,'purr':.12,'startle':.11,'hesitate':.14}.get(kind,.085)
    organic=voice+breath_amt*(.7*breath_noise+.3*low_noise)*(1+.25*np.sin(2*np.pi*17*t))
    if style=='synthetic':
        out=synth+.014*breath_noise
    elif style=='organic':
        out=organic
    else:
        resonance=np.sin(1.5*ph+.27*np.sin(2*ph))
        out=.53*organic+.42*synth+.075*resonance+.035*low_noise
    if kind=='purr': out+=({'synthetic':.17,'organic':.25,'biomechanical':.22}[style])*np.sin(ph*2)
    return out*env

def render(style,key,seed):
    duration,level,segments=PHRASES[key]; y=np.zeros(round(duration*SR)); rng=np.random.default_rng(seed)
    for start,end,knots,amp,kind in segments:
        a,b=round(start*SR),round(end*SR)
        y[a:b]+=amp*segment(b-a,knots,kind,style,rng)
    # Gentle bandwidth limiting and headroom, no hard clipping.
    y=signal.sosfilt(signal.butter(2,[100,6500],btype='bandpass',fs=SR,output='sos'),y)
    y=np.tanh(y*.7)
    return (y/(np.max(np.abs(y))+1e-9))*(.58*level)

def save(path,y):
    wavfile.write(path,SR,np.round(np.clip(y,-1,1)*32767).astype(np.int16))

def main(root):
    root=Path(root); root.mkdir(parents=True,exist_ok=True); sounds={}
    for si,style in enumerate(STYLES):
        d=root/'individual'/style; d.mkdir(parents=True,exist_ok=True)
        for j,key in enumerate(PHRASES):
            y=render(style,key,1030+j+si*100); sounds[style,key]=y; save(d/(key+'.wav'),y)
        playlist=[np.zeros(int(.35*SR))]
        for key in PHRASES: playlist.extend([sounds[style,key],np.zeros(int(1.05*SR))])
        save(root/(style+'_audition.wav'),np.concatenate(playlist))
    # A/B/C comparison by expression; short gaps inside each trio, long between families.
    playlist=[np.zeros(int(.35*SR))]; timings=[]; pos=len(playlist[0])
    for key in PHRASES:
        for i,style in enumerate(STYLES):
            y=sounds[style,key]; timings.append((key,style,pos/SR)); gap=np.zeros(int((1.65 if i==2 else .65)*SR)); playlist.extend([y,gap]); pos+=len(y)+len(gap)
    save(root/'compare_by_expression.wav',np.concatenate(playlist))
    with open(root/'comparison_timestamps.tsv','w') as f:
        f.write('expression\tstyle\tstart_seconds\n')
        for key,style,t in timings: f.write(f'{key}\t{style}\t{t:.2f}\n')

if __name__=='__main__': main(sys.argv[1] if len(sys.argv)>1 else '.')
