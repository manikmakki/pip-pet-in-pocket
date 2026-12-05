"""Bounded local object play, owned by ActivityRuntime. No hardware or inference.

The caller supplies monotonic time, body facts and presentation acknowledgements.
Physics stays in RAM. Gaze commits an action; accepted presentation commits its
result and any contextual sound. Fireflies live above the eyes; the ball and
pebbles use downward gaze coordinates and a separate lower display area.
"""
from collections import deque
import copy
import math
import random


ACTIVITY_CALLS = {'discover': 'curiosity', 'caught': 'playfulness', 'miss': 'uncertainty',
                  'tidied': 'contentment', 'bounce': 'surprise', 'settled': 'relaxation'}


class IndependentActivities:
    FAMILIES = ('firefly', 'pebbles', 'ball')
    INITIAL_QUIET = (25., 55.)
    BETWEEN_BOUTS = (90., 180.)
    FAMILY_COOLDOWN = 240.
    MAX_SUSPEND = 20.
    CATCH_RADIUS = 18.
    X_BOUNDS = (-.87, .87)
    Y_BOUNDS = (-.96, -.68)
    LOWER_Y_BOUNDS = (.68, .96)
    EXPRESSIVE_SECONDS = {'caught': 1.6, 'tidied': 3., 'settled': 1.7, 'escaped': 1.7}

    def __init__(self, seed, now, families=None):
        self.families = tuple(self.FAMILIES if families is None else families)
        if not self.families or len(set(self.families)) != len(self.families) or any(f not in self.FAMILIES for f in self.families):
            raise ValueError('Unknown or repeated activity family')
        self.rng = random.Random(seed)
        self.audio_rng = random.Random(seed ^ 0x504950)
        self.seed = seed
        self.clock = float(now)
        self.next_start = now + self.rng.uniform(*self.INITIAL_QUIET)
        self.family_ready = {family: now for family in self.families}
        self.world = None
        self.suspended_at = None
        self.resume_after = now
        self.sequence = self.serial = self.event_serial = self.trace_serial = 0
        self.last_gaze = self.last_packet = None
        self.history = deque(maxlen=8)
        self.trace = deque(maxlen=128)
        self.counts = dict(starts=0, catches=0, misses=0, cleared=0, nudges=0, bounces=0,
                           completed=0, abandoned=0, suspended=0, resumed=0, rejected=0)
        self.development = None
        self.experiences = deque(maxlen=8)
        self.reason = 'Quiet observation before play'

    @property
    def occupied(self):
        return self.world is not None and self.suspended_at is None

    @staticmethod
    def distance(a, b):
        return math.hypot((a[0]-b[0])*175, (a[1]-b[1])*120)

    @classmethod
    def y_bounds(cls, family):
        return cls.Y_BOUNDS if family=='firefly' else cls.LOWER_Y_BOUNDS

    def _note(self, now, kind, **fields):
        self.trace_serial += 1
        self.trace.append(dict(at=round(now, 6), kind=kind, domain='virtual', serial=self.trace_serial, **fields))

    def _event(self, kind, chance):
        self.event_serial += 1
        self.world.update(event=dict(id=f"{self.world['id']}-e{self.event_serial}", kind=kind,
                                    call=ACTIVITY_CALLS[kind]), event_age=0., event_handled=False,
                          event_audible=self.audio_rng.random() < chance)

    def _phase(self, name):
        self.world.update(phase=name, phase_age=0.)

    def _finish(self, now, reason):
        if self.world:
            w = self.world
            result = w.get('completed_reason') or reason
            record = dict(id=w['id'], activity=w['family'], result=result, attempts=w['attempts'],
                          cleared=sum(p['cleared'] for p in w.get('pebbles', [])))
            if self.development is not None:
                self.experiences.append(dict(id=w['id'], family=w['family'], fit=w['initial_fit'],
                    accepted_actions=w['attempts'], ending='natural' if reason in ('Lost interest','caught','tidied','played') else 'interrupted',
                    simulated=getattr(self, 'simulated', False)))
            self.history.append(record)
            self.counts['completed' if w.get('completed_reason') else 'abandoned'] += 1
            self.family_ready[w['family']] = now + self.FAMILY_COOLDOWN
            self._note(now, 'finished', **record)
        self.world = None
        self.suspended_at = self.last_gaze = None
        self.reason = reason
        self.next_start = now + self.rng.uniform(*self.BETWEEN_BOUTS)

    def pause(self, now, reason, terminate=False):
        self.reason = reason
        if terminate:
            if self.world:
                self._finish(now, reason)
            self.next_start = max(self.next_start, now + self.INITIAL_QUIET[0])
        elif self.world and self.suspended_at is None:
            w = self.world
            if w.get('completed_reason'):
                self._finish(now, w['completed_reason'])
                return
            # An unpresented manipulation never becomes a delayed success.
            if w['pending']:
                self._phase('track' if w['family']=='firefly' else 'observe')
                w.update(pending=False, pending_action=None, outcome_id='', aim=None)
            w.update(event=None, event_handled=True)
            self.suspended_at = now
            self.resume_after = now + 1.5
            self.last_gaze = None
            self.counts['suspended'] += 1
            self._note(now, 'suspended', reason=reason, activity=w['family'])

    @staticmethod
    def _blocked(body, quiet, session):
        if quiet:
            return 'Quiet: resting', True
        if body.get('ok') is not True:
            return 'Body status temporarily unavailable', False
        if body.get('active') is False or body.get('visible') is False:
            return 'Body backgrounded', True
        if body.get('active') is not True or body.get('visible') is not True:
            return 'Body status temporarily unavailable', False
        if (body.get('settings') or {}).get('independent_enabled') is not True:
            return 'Independent activity is off', True
        if session or body.get('voice_state', 'idle') not in ('idle', 'disabled'):
            return 'Deliberate interaction', False
        if (body.get('settings') or {}).get('open') or (body.get('camera') or {}).get('open'):
            return 'Settings or camera', False
        if (body.get('presentation') or {}).get('mode', 'face') != 'face':
            return 'Presentation owns the face', False
        if body.get('touching') or body.get('visual_active'):
            return 'Physical attention', False
        return None, False

    def _select(self, now):
        eligible = [f for f in self.families if now >= self.family_ready[f]]
        recent = [item['activity'] for item in self.history]
        alternatives = [f for f in eligible if not recent or f != recent[-1]]
        if alternatives:
            eligible = alternatives
        if not eligible:
            self.next_start = max(now+3, min(self.family_ready.values()))
            return None
        # Rest is an eligible choice, including when objects could be created.
        if self.history and self.rng.random() < .15:
            self.next_start = now + self.rng.uniform(30., 60.)
            return None
        multipliers = self.development.selection_weights() if self.development else {}
        weights = [multipliers.get(f,1)/(1+recent.count(f)) for f in eligible]
        return self.rng.choices(eligible, weights=weights, k=1)[0]

    def _start(self, now, family):
        self.serial += 1
        w = self.world = dict(id=f'{family}-{self.seed:x}-{self.serial}', family=family,
            phase='discover', phase_age=0., age=0., lifetime=self.rng.uniform(12., 18.),
            attempts=0, aim=None, x=self.rng.uniform(*self.X_BOUNDS), y=self.rng.uniform(*self.y_bounds(family)),
            vx=0., vy=0., pending=False, pending_action=None, outcome_id='',
            event=None, event_age=0., event_handled=True, completed_reason=None,
            track_for=self.rng.uniform(1.3, 2.5), charge=self.rng.uniform(.2, .45))
        w['initial_fit'] = self.development.fit(family) if self.development else .5
        if family == 'firefly':
            w.update(vx=self.rng.choice((-1, 1))*self.rng.uniform(.16, .42),
                     vy=self.rng.uniform(-.08, .08), turn=self.rng.uniform(0, math.tau))
        elif family == 'pebbles':
            count = self.rng.randint(3, 5)
            points = [(-.7+i*1.4/(count-1)+self.rng.uniform(-.06,.06),self.rng.uniform(*self.LOWER_Y_BOUNDS)) for i in range(count)]
            w.update(pebbles=[dict(id=f'p{i}', x=x, y=y, cleared=False) for i,(x,y) in enumerate(points)],
                     selected=None, lifetime=self.rng.uniform(14., 21.))
        else:
            w.update(nudges=0, max_nudges=self.rng.randint(3,5), last_bounce=-10.,
                     restitution=self.rng.uniform(.65,.88))
        self.counts['starts'] += 1
        self.reason = f'Playing in the virtual world: {family}'
        self._note(now, 'started', id=w['id'], activity=family)
        self._event('discover', .5)

    def _move(self, dt, now):
        w = self.world
        while dt > 1e-8:
            step = min(.02, dt)
            w['age'] += step
            w['phase_age'] += step
            w['event_age'] += step
            if w['family'] == 'firefly':
                w['vx'] = max(-.5, min(.5, w['vx']+math.sin(w['age']*2+w['turn'])*.13*step))
                w['vy'] = max(-.12, min(.12, w['vy']+math.cos(w['age']*3+w['turn'])*.07*step))
            elif w['family'] == 'ball':
                w['vx'] *= math.exp(-.38*step)
                w['vy'] *= math.exp(-.38*step)
            if w['family'] != 'pebbles' and w['phase'] not in self.EXPRESSIVE_SECONDS:
                bounced = False
                for coordinate, velocity, bounds in (('x','vx',self.X_BOUNDS),('y','vy',self.y_bounds(w['family']))):
                    w[coordinate] += w[velocity]*step
                    if w[coordinate] < bounds[0] or w[coordinate] > bounds[1]:
                        w[coordinate] = max(bounds[0],min(bounds[1],w[coordinate]))
                        w[velocity] *= -w.get('restitution',1.)
                        bounced = True
                if bounced and w['family']=='ball':
                    self.counts['bounces'] += 1
                    if w['age']-w['last_bounce']>1.5 and abs(w['vx'])+abs(w['vy'])>.12:
                        w['last_bounce']=w['age']
                        self._note(now,'bounce',id=w['id'],activity='ball')
                        self._event('bounce',.5)
            dt -= step
        if w['event'] and w['event_age'] > 3.:
            w['event'] = None

    def _target(self):
        w = self.world
        if w['family']=='pebbles':
            remaining=[p for p in w['pebbles'] if not p['cleared']]
            if w['selected'] is None and remaining:
                chosen=self.rng.choice(remaining)
                w['selected']=w['pebbles'].index(chosen)
            if w['selected'] is not None:
                p=w['pebbles'][w['selected']]
                w['x'],w['y']=p['x'],p['y']
        return [w['x'],w['y']]

    def _propose(self, kind, phase, distance):
        w=self.world
        self._phase(phase)
        w.update(pending=True,pending_action=kind,distance=round(distance,4),
                 outcome_id=f"{w['id']}-a{w['attempts']+1}")
        if kind=='caught':self._event('caught',.85)
        elif kind=='miss':self._event('miss',.35)

    def _settle(self, completed=False):
        w=self.world
        w.update(pending=False,pending_action=None,outcome_id='')
        if completed:w['completed_reason']='played'
        self._phase('escaped' if w['family']=='firefly' else 'settled')
        self._event('settled',.2)

    def _progress(self, now):
        w=self.world
        if w['phase'] in self.EXPRESSIVE_SECONDS:
            if w['pending'] and w['age']>w['lifetime']+.35:
                self._finish(now,'Unpresented result expired')
                return
            if not w['pending'] and w['phase_age']>=self.EXPRESSIVE_SECONDS[w['phase']]:
                self._finish(now,w.get('completed_reason') or 'Lost interest')
            return
        if w['age']>=w['lifetime']:
            self._settle(completed=w['family']=='ball' and w['nudges']>0)
            return
        if w['phase']=='discover' and w['phase_age']>=.9:
            self._phase('track' if w['family']=='firefly' else 'observe')
        elif w['phase'] in ('track','observe') and w['phase_age']>=w['track_for']:
            self._target()
            if self.last_gaze and now-self.last_gaze[0]<=.3:
                w['aim']=list(self.last_gaze[1]);self._phase('aim')
        elif w['phase']=='aim' and w['phase_age']>=w['charge']:
            distance=self.distance(self._target(),w['aim'])
            radius=self.CATCH_RADIUS if w['family']=='firefly' else 20.
            kind='miss' if distance>radius else {'firefly':'caught','pebbles':'clear','ball':'nudge'}[w['family']]
            self._propose(kind,{'caught':'caught','clear':'cleared','nudge':'nudged','miss':'miss'}[kind],distance)
        elif w['phase'] in ('miss','cleared','nudged') and not w['pending'] and w['phase_age']>=.85:
            if w['family']=='firefly' and (w['attempts']>=3 or self.rng.random()<.2):
                self._settle()
            elif w['family']=='pebbles' and (w['attempts']>=7 or self.rng.random()<.06):
                self._settle()
            elif w['family']=='ball' and w['nudges']>=w['max_nudges']:
                self._settle(completed=True)
            else:
                w.update(aim=None,track_for=self.rng.uniform(.9,1.8),charge=self.rng.uniform(.2,.45))
                self._phase('track' if w['family']=='firefly' else 'observe')
                self._target()

    def tick(self, now, body, *, quiet=False, session=False):
        if not math.isfinite(now) or now<self.clock:
            raise ValueError('Independent activity needs finite monotonic time')
        elapsed,self.clock=now-self.clock,now
        self.last_packet=None
        reason,terminate=self._blocked(body or {},quiet,session)
        if reason:
            self.pause(now,reason,terminate)
            return self.paused_snapshot(now,body or {},session=session)
        if elapsed>1:self.pause(now,'Caller stalled')
        if self.suspended_at is not None:
            if now-self.suspended_at>self.MAX_SUSPEND:self._finish(now,'Interrupted activity expired')
            elif now<self.resume_after:return self.paused_snapshot(now,body,session=session)
            else:
                self.suspended_at=None;self.counts['resumed']+=1
                self._note(now,'resumed',id=self.world['id'],activity=self.world['family']);elapsed=0
        if self.world is None:
            if now<self.next_start:return {'active':False,'at':now}
            family=self._select(now)
            if family is None:return {'active':False,'at':now}
            self._start(now,family);elapsed=0
        self._move(min(elapsed,.2),now)
        self._target()
        self._progress(now)
        if self.world is None:return {'active':False,'at':now}
        packet=self._snapshot(now,body)
        self.last_packet=packet
        return copy.deepcopy(packet)

    def paused_snapshot(self, now, body, *, session=False):
        """Renew only the visible world during a brief foreground interruption.

        No gaze, action acknowledgement or audio event accompanies this snapshot.
        Missing status and deliberate UI still let the native short lease expire.
        """
        self.last_packet=None
        if self.suspended_at is not None and now-self.suspended_at>self.MAX_SUSPEND:
            self._finish(now,'Interrupted activity expired')
        hidden=(session or body.get('ok') is not True or body.get('active') is not True or
                body.get('visible') is not True or
                (body.get('settings') or {}).get('independent_enabled') is not True or
                (body.get('settings') or {}).get('open') or (body.get('camera') or {}).get('open') or
                (body.get('presentation') or {}).get('mode','face')!='face' or
                body.get('voice_state','idle') not in ('idle','disabled'))
        if self.world is None or hidden:return {'active':False,'at':now}
        return self._snapshot(now,body,paused=True)

    def _snapshot(self, now, body, paused=False):
        w=self.world
        target=self._target()
        gaze=w['aim'] if w['phase'] in ('aim','miss','cleared','nudged') and w['aim'] else target
        if w['phase'] in self.EXPRESSIVE_SECONDS:gaze=[0.,-.15]
        self.sequence+=1
        packet=dict(active=not paused,visible=True,at=now,id=w['id'],seq=self.sequence,family=w['family'],
            interaction_revision=body.get('interaction_revision',-1),
            phase=('track' if w['family']=='firefly' else 'observe') if paused else w['phase'],
            phase_age=0. if paused else w['phase_age'],
            position=target,velocity=[0.,0.] if paused else [w['vx'],w['vy']],gaze=gaze,aim=w['aim'] or target,
            outcome_id='' if paused else w['outcome_id'],event=None if paused else copy.deepcopy(w['event']),
            objects=[dict(id=p['id'],position=[p['x'],p['y']]) for p in w.get('pebbles',[]) if not p['cleared']])
        return packet

    def presented(self, reply, now):
        packet=self.last_packet
        if packet is None or self.world is None:return None
        if (not reply or reply.get('accepted') is not True or reply.get('id')!=packet['id'] or
                reply.get('seq')!=packet['seq'] or now-packet['at']>.3):
            self.counts['rejected']+=1
            self.pause(now,str((reply or {}).get('reason','Presentation declined or expired'))[:160]);return None
        gaze=reply.get('gaze')
        if (isinstance(gaze,list) and len(gaze)==2 and
                all(type(v) in (int,float) and math.isfinite(v) and -1<=v<=1 for v in gaze)):
            self.last_gaze=(now,list(gaze))
        w=self.world
        if w['pending']:
            kind=w['pending_action'];w.update(pending=False,pending_action=None);w['attempts']+=1
            if kind in ('caught','miss'):
                self.counts['catches' if kind=='caught' else 'misses']+=1
                self._note(now,'attempt',id=w['id'],activity=w['family'],outcome=kind,
                           attempt=w['attempts'],distance=w['distance'])
                if kind=='caught':w['completed_reason']='caught'
            elif kind=='clear':
                p=w['pebbles'][w['selected']];p['cleared']=True;w['selected']=None
                self.counts['cleared']+=1
                remaining=sum(not p['cleared'] for p in w['pebbles'])
                self._note(now,'cleared',id=w['id'],object_id=p['id'],remaining=remaining)
                if not remaining:
                    # Completion gets its own accepted presentation next tick.
                    w['tidy_complete']=True
            elif kind=='nudge':
                w['nudges']+=1;self.counts['nudges']+=1
                direction=-1 if w['x']>.35 else 1 if w['x']<-.35 else self.rng.choice((-1,1))
                w['vx']=direction*self.rng.uniform(.45,.8);w['vy']=self.rng.uniform(-.12,.12)
                self._note(now,'nudged',id=w['id'],velocity=[w['vx'],w['vy']])
        # Announce tidying only after all actual clears and a fresh completion pose.
        if w.get('tidy_complete') and w['phase']!='tidied':
            w['tidy_complete']=False;w['completed_reason']='tidied';self._phase('tidied')
            self._event('tidied',.8)
            return None
        event=packet.get('event')
        if event and w['event'] and event['id']==w['event']['id'] and not w['event_handled']:
            w['event_handled']=True
            if w['event_audible']:
                return dict(call=event['call'],source='activity',event_id=event['id'],event_kind=event['kind'],
                            activity_id=w['id'],triggered_at=now,expires_at=now+.35)
        return None

    def status(self, trace=False):
        w=self.world
        result=dict(domain='virtual',activity=w['family'] if w else None,id=w['id'] if w else None,
            phase=w['phase'] if w else 'rest',suspended=self.suspended_at is not None,reason=self.reason,
            counts=dict(self.counts),history=list(self.history),family_ready=dict(self.family_ready))
        if self.development:result['development']=self.development.inspect()
        if trace:result['trace']=list(self.trace)
        return result
