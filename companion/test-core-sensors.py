#!/usr/bin/env python3
"""Compare raw conditioning with the Fairphone's documented Sensors formulas."""
import json
import math
from pathlib import Path
import random
import subprocess
import tempfile
import unittest
from test_core_support import compare_json

ROOT=Path(__file__).resolve().parent
def reference(steps):
    gx=gy=gz=last_motion=last_light=last_sample=peak=jerk=previous=0.;ready=own=False;lux=None;acc=lights=0;out=[]
    def reading(kind,value,t,connected=True,features=None,cached=False):return dict(source='fp4.light' if kind=='light' else 'fp4.accelerometer',kind=kind,at=1000+t,confidence=.8,value=value,simulated=False,connected=connected,features=features or {},cached=cached,delivery='on_change' if kind=='light' else 'periodic')
    for c in steps:
        t=c['mono'];op=c['op'];r=None
        if op=='motion':
            x,y,z=c['x'],c['y'],c['z'];acc+=1;own=own or c.get('own',False)
            if not ready:gx,gy,gz=x,y,z;ready=True
            dt=max(.01,min(.5,t-last_sample)) if last_sample else .05;last_sample=t
            gx+=.08*(x-gx);gy+=.08*(y-gy);gz+=.08*(z-gz)
            strength=max(abs(math.sqrt(x*x+y*y+z*z)-9.80665),math.sqrt((x-gx)**2+(y-gy)**2+(z-gz)**2))/9.80665
            peak=max(peak,strength);jerk=max(jerk,abs(strength-previous)/dt);previous=strength
            if t-last_motion>=.2:
                last_motion=t;r=reading('motion',dict(x=max(-1,min(1,gx/9.80665)),y=max(-1,min(1,gy/9.80665)),strength=min(1,max(0,strength))),t,features=dict(peak=min(4,max(0,peak)),jerk=min(100,max(0,jerk)),self_haptic=own));peak=jerk=0;own=False
        elif op=='light':
            lights+=1;lux=max(0,c['lux'])
            if t-last_light>=.2:last_light=t;r=reading('light',min(1,math.log1p(lux)/math.log1p(1000)),t)
        elif op=='health':
            r=[]
            if lux is not None:r.append(reading('light',min(1,math.log1p(lux)/math.log1p(1000)),t,c.get('connected',True),cached=True))
            if t-last_sample>3:r.append(reading('motion',None,t,False))
        elif op=='stop':r=[reading('motion',None,t,False),reading('light',None,t,False)]
        out.append(dict(reading=r,status=dict(accelerometer_samples=acc,light_samples=lights,rejected=0,light_lux=lux,gravity_ready=ready,gravity=[gx,gy,gz],last_sample=last_sample)))
    return out

class SensorCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='pip-sensors-core-');cls.binary=str(Path(cls.tmp.name)/'replay')
        subprocess.run(['g++','-std=c++17','-O1','-Wall','-Wextra','-Werror',str(ROOT/'core/sensor-filter-replay.cpp'),str(ROOT/'core/sensor-filter.cpp'),'-o',cls.binary],check=True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_raw_noise_rotation_jolts_peaks_jerk_and_haptic_windows(self):
        rng=random.Random(829);steps=[]
        for i in range(1500):
            t=round(.05+i*.05,6);jolt=6 if 500<i<510 else 0
            steps.append(dict(op='motion',mono=t,x=math.sin(i/100)*2+rng.uniform(-.1,.1),y=9.80665+jolt+rng.uniform(-.1,.1),z=math.cos(i/100),own=300<i<350))
        self.compare(steps)
    def test_light_clamps_cached_health_unknown_and_stop(self):
        steps=[dict(op='light',mono=.1,lux=-1),dict(op='light',mono=.15,lux=1),dict(op='light',mono=.3,lux=4),dict(op='health',mono=2),dict(op='health',mono=4,connected=False),dict(op='light',mono=5,lux=100000),dict(op='stop',mono=6)]
        self.compare(steps)
    def compare(self,steps):
        r=subprocess.run([self.binary],input=json.dumps(dict(steps=steps)),capture_output=True,text=True,check=True)
        compare_json(self,json.loads(r.stdout),reference(steps),absolute=1e-10)

if __name__=='__main__':unittest.main()
