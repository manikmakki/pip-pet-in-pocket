"""Clock-driven environmental attention, separate from character memory.

Recent observations stay factual. A robust five-minute *stable* history estimates
normal variation; shorter evidence windows decide whether a situation changed.
Handling is one journey through changing light, rather than a series of rooms to
announce. Timers mature evidence and detect settling, never schedule chatter.
"""
import copy
from collections import deque
import math
from statistics import median


DEFAULT_POLICY = {
    'version':1, 'history_seconds':300, 'sample_seconds':1,
    'calibration_seconds':30, 'revalidation_seconds':10,
    'light_change':.22, 'light_persistence_seconds':8,
    'light_rearm_stable_seconds':30, 'light_reference_seconds':30,
    'motion_peak_g':.22, 'motion_jolt_g':.9, 'motion_orientation_delta':.25,
    'motion_persistence_seconds':1, 'motion_evidence_gap_seconds':.6,
    'motion_settle_seconds':20, 'motion_still_g':.08,
}
POLICY_RANGES = {
    'history_seconds':(60,900), 'sample_seconds':(.5,2),
    'calibration_seconds':(10,120), 'revalidation_seconds':(5,60),
    'light_change':(.1,.6), 'light_persistence_seconds':(3,30),
    'light_rearm_stable_seconds':(10,120), 'light_reference_seconds':(10,120),
    'motion_peak_g':(.12,.8), 'motion_jolt_g':(.7,3),
    'motion_orientation_delta':(.15,.7), 'motion_persistence_seconds':(.6,4),
    'motion_evidence_gap_seconds':(.3,1), 'motion_settle_seconds':(10,60),
    'motion_still_g':(.04,.15),
}


def number(value,low,high):
    if type(value) not in (float,int) or not math.isfinite(value) or not low<=value<=high:
        raise ValueError('Invalid environmental measurement')
    return float(value)


def policy_values(value=None):
    result=DEFAULT_POLICY.copy()
    if value is not None:
        if not isinstance(value,dict) or value.get('version')!=1 or set(value)-set(result):
            raise ValueError('Invalid environmental policy')
        for key,item in value.items():
            if key!='version':result[key]=number(item,*POLICY_RANGES[key])
    if result['motion_still_g']>=result['motion_peak_g'] or result['motion_jolt_g']<=result['motion_peak_g']:
        raise ValueError('Invalid motion hysteresis')
    return result


class Baseline:
    def __init__(self,saved=None,policy=None):
        self.policy=policy_values(policy);self.samples=deque(maxlen=1802)
        self.started=None;self.ready=False;self.center=None;self.noise=0.;self.restored=False
        self.stable_since=None;self.last_sample=None
        if isinstance(saved,dict):
            self.center=number(saved.get('center'),-4,4)
            self.noise=number(saved.get('noise'),0,4);self.restored=True
    def interrupt(self):
        if not self.ready:self.stable_since=None;self.samples.clear()
    def add(self,value,now,stable=True):
        if self.started is None:self.started=now
        while self.samples and now-self.samples[0][0]>self.policy['history_seconds']:self.samples.popleft()
        if not stable:self.interrupt();return
        if self.stable_since is None:self.stable_since=now
        self.samples.append((now,value));self.last_sample=now
        values=[v for _,v in self.samples];center=median(values)
        noise=median(abs(x-center) for x in values)*1.4826
        required=self.policy['revalidation_seconds'] if self.restored else self.policy['calibration_seconds']
        if not self.ready:
            if self.center is None:self.center=center
            # A fresh quiet window establishes today's reference, including a
            # changed starting pose/room. Retained priors never imply an event.
            if now-self.stable_since>=required and len(values)>=max(3,int(required/3)):
                self.center=center;self.noise=noise;self.ready=True
        else:self.center=center;self.noise=noise
    def revalidate(self):
        self.ready=False;self.started=None;self.stable_since=None;self.samples.clear()
        self.restored=self.center is not None
    def reference(self,value,now):
        self.center=value;self.samples.clear();self.samples.append((now,value))
        self.stable_since=now;self.last_sample=now
    def saved(self):return None if self.center is None else {'center':self.center,'noise':self.noise}
    def status(self):
        return {'center':self.center,'noise':round(self.noise,5),'ready':self.ready,
            'revalidated':self.restored and self.ready,'window_seconds':self.policy['history_seconds'],
            'stable_samples':len(self.samples),
            'stable_span_seconds':0 if self.stable_since is None or self.last_sample is None else round(self.last_sample-self.stable_since,2)}


class Environment:
    def __init__(self,restored=None,policy=None):
        self.policy=policy_values(policy)
        self.stats={};self.sources={};self.episodes={};self.reactions=deque(maxlen=16)
        self.trace=deque(maxlen=96);self.counter=0;self.power=None;self.power_changed=None
        self.motion_active=False;self.motion_still=None;self.movement_episode=None
        self.motion_candidate=None;self.last_pose=None;self.unstable_until=0
        self.light_candidate=None;self.light_since=None;self.light_level=None;self.last_light_at=None
        self.light_episode=None;self.light_last_change=None
        self.blocked=True;self.quiet=False;self.foreground=False;self._last_learn={};self.now=0
        if restored is not None:
            if not isinstance(restored,dict) or restored.get('version')!=1:raise ValueError('Invalid calibration version')
            self.counter=int(number(restored.get('counter',0),0,1e9))
            baselines=restored.get('baselines',{})
            if not isinstance(baselines,dict):raise ValueError('Invalid calibration baselines')
            for key,value in baselines.items():
                if key not in ('light','motion','tilt_x','tilt_y') or not isinstance(value,dict):raise ValueError('Invalid calibration baseline')
                self.stats[key]=Baseline(value,self.policy)
    def _stat(self,key):
        if key not in self.stats:self.stats[key]=Baseline(policy=self.policy)
        return self.stats[key]
    def _note(self,now,kind,**fields):self.trace.append(dict(at=now,kind=kind,**fields))
    def controls(self,now,foreground,blocked,quiet):
        self.now=now;self.foreground=bool(foreground);self.blocked=bool(blocked);self.quiet=bool(quiet)
        if self.blocked or self.quiet or not self.foreground:
            for episode in self.episodes.values():
                if not episode['acknowledged']:episode.update(acknowledged=True,delivery='suppressed')
            self.reactions.clear()
    def set_power(self,online,now):
        if online is not None and type(online) is not bool:raise ValueError('Invalid external power state')
        if online!=self.power:self.power_changed=now
        self.power=online
    def _learn(self,key,value,now,stable=True):
        stat=self._stat(key)
        if not stable:stat.interrupt();return stat
        if now-self._last_learn.get(key,-1e9)>=self.policy['sample_seconds']:
            stat.add(value,now);self._last_learn[key]=now
        return stat
    def _episode(self,kind,now,facts,expression,phrases=None,speech_eligible=True):
        self.counter+=1
        recent=next((e for e in reversed(list(self.episodes.values())) if now-e['at']<1),None)
        episode={'id':'environment-'+str(self.counter),'kind':kind,'at':now,'expires_at':now+8,
            'facts':facts,'confidence':.85,'baseline_confidence':'revalidated stable observations',
            'novelty':'new situation','speech_eligible':speech_eligible,'acknowledged':False,'delivery':None}
        episode['acknowledgment_group']=recent.get('acknowledgment_group',recent['id']) if recent else episode['id']
        if kind in ('pickup','movement'):
            episode['phase']='pickup' if kind=='pickup' else 'moving';self.movement_episode=episode['id']
        if not speech_eligible:episode.update(acknowledged=True,delivery='silent')
        elif recent and recent['acknowledged']:episode.update(acknowledged=True,delivery='correlated')
        elif self.blocked or self.quiet or not self.foreground:episode.update(acknowledged=True,delivery='suppressed')
        self.episodes[episode['id']]=episode
        while len(self.episodes)>8:del self.episodes[next(iter(self.episodes))]
        self._note(now,'episode',episode=copy.deepcopy(episode))
        self.reactions.append({'episode_id':episode['id'],'expression':expression,
            'text':None if not phrases or not speech_eligible else phrases[(self.counter-1)%len(phrases)]})
    def _reset_source(self,source,kind,now):
        self.sources.pop(source,None)
        if kind=='motion':
            self.motion_active=False;self.motion_still=None;self.motion_candidate=None;self.last_pose=None
        else:
            self.light_candidate=None;self.light_level=None;self.last_light_at=None
            self.light_episode=None;self.light_last_change=None
        for key in (('light',) if kind=='light' else ('motion','tilt_x','tilt_y')):
            if key in self.stats:self.stats[key].revalidate()
        self._note(now,'unknown',source=source)
    def observe(self,observation,now):
        self.now=now;source=observation.get('source');kind=observation.get('kind')
        if (source,kind) not in (('fp4.light','light'),('fp4.accelerometer','motion')):return
        if type(observation.get('simulated')) is not bool:return
        stamp=number(observation.get('at'),0,1e12);confidence=number(observation.get('confidence'),0,1)
        if confidence<.5 or stamp>now+1 or now-stamp>5:return
        previous=self.sources.get(source)
        if previous and stamp<=previous['at']:return
        if not observation.get('connected',True):self._reset_source(source,kind,now);return
        first=previous is None
        if kind=='light':value=number(observation['value'],0,1)
        else:
            raw=observation['value'];x=number(raw['x'],-1,1);y=number(raw['y'],-1,1)
            strength=number(raw['strength'],0,1);features=observation.get('features') or {}
            peak=number(features.get('peak',strength),0,4);jerk=number(features.get('jerk',0),0,100)
            own=features.get('self_haptic') is True;value=copy.deepcopy(raw)
        self.sources[source]={'at':stamp,'kind':kind,'delivery':observation.get('delivery','periodic'),'value':value}
        if kind=='light':self._light(value,now,first)
        else:self._motion(x,y,strength,peak,jerk,own,now,first)
    def _handling(self):return self.motion_active or self.motion_candidate is not None
    def _quiet_light_reference(self,value,now):
        self.light_level=value;self.last_light_at=now;self.light_candidate=None;self.light_since=None
    def _light(self,value,now,first):
        ready=self._stat('light').ready
        stable=not self._handling() and self.light_candidate is None
        stat=self._learn('light',value,now,stable)
        if first or not ready or not stat.ready or self._handling():
            self._quiet_light_reference(value,now);return
        delta=max(self.policy['light_change'],6*stat.noise)
        if abs(value-self.light_level)>=delta:
            direction='darkened' if value<self.light_level else 'brightened'
            if self.light_candidate!=direction:self.light_candidate=direction;self.light_since=now
        elif self.light_candidate and ((self.light_candidate=='darkened' and value>self.light_level-delta*.65) or
                                      (self.light_candidate=='brightened' and value<self.light_level+delta*.65)):
            self.light_candidate=None;self.light_since=None
        if self.light_candidate is None:
            elapsed=0 if self.last_light_at is None else max(0,min(5,now-self.last_light_at))
            alpha=1-math.exp(-elapsed/self.policy['light_reference_seconds'])
            self.light_level+=alpha*(value-self.light_level)
        self.last_light_at=now;self._mature_light(now)
    def _motion(self,x,y,strength,peak,jerk,own,now,first):
        step=0 if self.last_pose is None else math.hypot(x-self.last_pose[0],y-self.last_pose[1])
        self.last_pose=(x,y)
        if not own and (peak>.1 or jerk>1.5 or step>.04):self.unstable_until=now+.8
        stable=not self.motion_active and not self.motion_candidate and not own and now>=self.unstable_until
        ready=all(self._stat(k).ready for k in ('motion','tilt_x','tilt_y'))
        motion=self._learn('motion',strength,now,stable)
        tx=self._learn('tilt_x',x,now,stable);ty=self._learn('tilt_y',y,now,stable)
        if first or not ready or not all(s.ready for s in (motion,tx,ty)):return
        tilt=math.hypot(x-tx.center,y-ty.center)
        threshold=max(self.policy['motion_peak_g'],motion.center+6*motion.noise)
        dynamic=not own and peak>=threshold
        oriented=tilt>=max(self.policy['motion_orientation_delta'],6*max(tx.noise,ty.noise))
        jolt=not own and peak>=max(self.policy['motion_jolt_g'],threshold*2)
        if self.motion_active:
            still=(own or (peak<max(self.policy['motion_still_g'],motion.center+3*motion.noise) and jerk<1.2)) and step<.025
            if still:
                if self.motion_still is None:self.motion_still=now
                if now-self.motion_still>=self.policy['motion_settle_seconds']:
                    self.motion_active=False;self.motion_still=None
                    tx.reference(x,now);ty.reference(y,now)
                    light=self.sources.get('fp4.light')
                    if light:self._quiet_light_reference(light['value'],now)
                    episode=self.episodes.get(self.movement_episode)
                    if episode:
                        episode.update(phase='settled',updated_at=now)
                        self.reactions.append({'episode_id':episode['id'],'expression':'content','text':None})
                    self._note(now,'settled')
            else:
                self.motion_still=None
                episode=self.episodes.get(self.movement_episode)
                if episode:episode.update(phase='carrying',updated_at=now)
            return
        if not dynamic and not oriented:
            if self.motion_candidate and now-self.motion_candidate['last']>self.policy['motion_evidence_gap_seconds']:self.motion_candidate=None
            return
        if self.motion_candidate is None or now-self.motion_candidate['last']>self.policy['motion_evidence_gap_seconds']:
            self.motion_candidate={'since':now,'last':now,'peak':peak,'dynamic':dynamic}
        else:
            self.motion_candidate.update(last=now,peak=max(peak,self.motion_candidate['peak']),dynamic=self.motion_candidate['dynamic'] or dynamic)
        candidate=self.motion_candidate
        if not jolt and now-candidate['since']<self.policy['motion_persistence_seconds']:return
        self.motion_candidate=None;self.motion_active=True;self.motion_still=None
        departed=self.power is False and self.power_changed is not None and now-self.power_changed<10
        # Ordinary rotation is worth a silent glance, not an invitation for the
        # model to turn every minor handling event into speech.
        speak=candidate['dynamic'] or tilt>=.4
        phrases=("Oh! We're moving.","Whee!") if candidate['dynamic'] else ("Ooh, a new angle.",)
        if jolt:phrases=("Oh! That was a jolt.",)
        self._episode('pickup' if departed else 'movement',now,
            {'peak_acceleration_g':round(candidate['peak'],3),'orientation_change':round(tilt,3),
             'evidence_seconds':round(now-candidate['since'],2),'external_power':self.power},
            'surprised' if candidate['dynamic'] else 'curious',phrases,speech_eligible=speak)
        light=self.sources.get('fp4.light')
        if light:self._quiet_light_reference(light['value'],now)
    def _mature_light(self,now):
        source=self.sources.get('fp4.light');stat=self.stats.get('light')
        if not source or not stat or not stat.ready or not self.light_candidate:return
        if self._handling():self._quiet_light_reference(source['value'],now);return
        if now-self.light_since<self.policy['light_persistence_seconds']:return
        value=source['value'];kind=self.light_candidate
        self._quiet_light_reference(value,now)
        previous=self.episodes.get(self.light_episode)
        if previous and now-self.light_last_change<self.policy['light_rearm_stable_seconds']:
            previous.update(phase='fluctuating',updated_at=now);previous['facts']['light_level']=round(value,3)
            self.light_last_change=now;self._note(now,'light_fluctuation',episode_id=previous['id']);return
        self._episode(kind,now,{'light_level':round(value,3),'baseline':round(stat.center,3),
            'stable_seconds':self.policy['light_persistence_seconds']},'sleepy' if kind=='darkened' else 'curious',
            ("Oh, it's darker in here.","The light changed.") if kind=='darkened' else ("Ooh, brighter!","There's more light now."))
        self.light_episode='environment-'+str(self.counter);self.light_last_change=now
    def tick(self,now):
        self.now=now
        for source,state in list(self.sources.items()):
            if now-state['at']>5:self._reset_source(source,state['kind'],now)
        if self.motion_candidate and now-self.motion_candidate['last']>self.policy['motion_evidence_gap_seconds']:self.motion_candidate=None
        self._mature_light(now)
        for episode in self.episodes.values():
            if now>episode['expires_at'] and not episode['acknowledged']:episode.update(acknowledged=True,delivery='expired')
    def take_reactions(self):
        values=list(self.reactions);self.reactions.clear();return values
    def claim(self,episode_id,now,delivery):
        episode=self.episodes.get(episode_id)
        if (not episode or episode['acknowledged'] or not episode.get('speech_eligible',True) or now>episode['expires_at'] or self.blocked or self.quiet or not self.foreground):return False
        episode.update(acknowledged=True,delivery=delivery)
        for related in self.episodes.values():
            if related['id']!=episode_id and related.get('acknowledgment_group')==episode.get('acknowledgment_group'):related.update(acknowledged=True,delivery='correlated')
        self._note(now,'acknowledged',episode_id=episode_id,delivery=delivery);return True
    def context(self):
        return {'baselines':{key:stat.status() for key,stat in self.stats.items()},
            'episodes':copy.deepcopy(list(self.episodes.values())),'external_power':self.power,
            'moving':self.motion_active,'handling_candidate':self.motion_candidate is not None,
            'light_speech':'quiet during handling; new settled changes require sustained evidence',
            'policy':self.policy.copy(),'foreground':self.foreground,'speech_blocked':self.blocked or self.quiet}
    def persistent(self):
        return {'version':1,'counter':self.counter,'baselines':{key:stat.saved() for key,stat in self.stats.items() if stat.saved() is not None}}
