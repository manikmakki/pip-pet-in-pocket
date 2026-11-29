"""Headless visual-attention fixtures in explicit virtual time.

This replay owns no camera, renderer, character store, or model connection.
Interpolated boxes are labeled simulated inputs, not detector measurements.
"""

import argparse
import copy
import json
from pathlib import Path
import time

from visual_attention import VisualAttention


EPOCH = 1_800_000_000.
SCENARIOS = Path(__file__).resolve().parent / 'scenarios' / 'visual'


def _scenario(path_or_dict):
    if isinstance(path_or_dict, dict):
        spec = copy.deepcopy(path_or_dict)
    else:
        path = Path(path_or_dict)
        if not path.is_file():
            path = SCENARIOS / (str(path_or_dict).removeprefix('visual/').removesuffix('.json') + '.json')
        spec = json.loads(path.read_text())
    return spec


def run_visual_scenario(path_or_dict, *, realtime=False, policy_factory=VisualAttention):
    spec = _scenario(path_or_dict)
    duration, interval = float(spec['duration']), float(spec.get('tick_seconds', .1))
    if not 0 < interval <= 1 or not 0 <= duration <= 3600:
        raise ValueError('Invalid visual replay timing')
    if len(spec.get('streams', [])) > VisualAttention.MAX_DETECTIONS:
        raise ValueError('Too many visual streams')
    policy = policy_factory()
    trace = []
    controls = {'enabled': True, 'foreground': True, 'touching': False, 'session': False}
    control_events = sorted(spec.get('controls', []), key=lambda event: event['at'])
    next_control = 0
    started = time.monotonic()
    for index in range(round(duration / interval) + 1):
        relative = round(index * interval, 8)
        now = EPOCH + relative
        if realtime:
            delay = relative - (time.monotonic() - started)
            if delay > 0:
                time.sleep(min(delay, 1.))
        while next_control < len(control_events) and control_events[next_control]['at'] <= relative:
            event = control_events[next_control]
            for key in controls:
                if key in event:
                    controls[key] = event[key]
            next_control += 1
        targets = []
        for stream in spec.get('streams', []):
            start, stop = stream.get('from', 0), stream.get('until', duration)
            if not start <= relative <= stop:
                continue
            ratio = min(1., max(0., (relative - start) / max(.0001, stop - start)))
            box = stream['box']
            end = stream.get('end_box', box)
            targets.append({'kind': stream['kind'], 'confidence': stream.get('confidence', .95),
                            'box': [a + ratio * (b - a) for a, b in zip(box, end)]})
        available = not any(start <= relative <= stop for start, stop in spec.get('outages', []))
        frame = {'at': now, 'available': available, 'targets': targets}
        command = policy.update(frame, now, **controls)
        trace.append({'kind': 'visual_attention', 'at': now, 'simulated': True,
                      'command': command})
    checks = []
    for check in spec.get('checks', []):
        matching = [record for record in trace
                    if check.get('after', 0) <= round(record['at'] - EPOCH, 6) <= check.get('before', duration)
                    and all(record['command'].get(key) == value
                            for key, value in check.get('match', {}).items())]
        actual = len(matching)
        passed = check.get('at_least', 0) <= actual <= check.get('at_most', float('inf'))
        checks.append({'label': check['label'], 'passed': passed, 'actual': actual})
    return {'scenario': spec['name'], 'simulated': True,
            'passed': all(check['passed'] for check in checks),
            'duration_seconds': duration, 'checks': checks, 'trace': trace,
            'final': policy.snapshot(EPOCH + duration)}


POLICIES = {
    'baseline': 'No visual attention; ordinary idle animation is outside this replay.',
    'reactive': 'A 0.6-second acknowledgment of each new anonymous face track, without return glances.',
    'tracking': 'Continuously follow the largest apparent face; apparent area is not measured distance.',
    'social': 'Production contextual attention with faces only.',
    'anticipatory': 'Current production policy, including continuous hands and deliberate-interaction priority.',
}


class ReferenceAttention:
    """Evaluation comparators using the same anonymous geometry association.

    Used in replays and isolated phone trials, never production settings.
    Only the anticipatory condition is the current complete production policy.
    """
    def __init__(self, mode):
        if mode not in POLICIES or mode=='anticipatory':raise ValueError('Unknown reference condition')
        self.mode=mode;self.tracker=VisualAttention()
        self.selected=None;self.until=0.;self.noticed=set();self.frame_at=None

    @property
    def last_error(self):return self.tracker.last_error

    def interrupt(self):
        self.tracker.interrupt();self.selected=None;self.until=0.;self.frame_at=None

    def update(self, frame, now, **controls):
        faces=dict(frame,targets=[t for t in frame.get('targets',[]) if t['kind']=='face'])
        contextual=self.tracker.update(faces,now,**controls)
        if not self.last_error:self.frame_at=frame['at']
        if self.mode=='social':return contextual
        return self.choose(now,**controls)

    def tick(self, now, **controls):
        contextual=self.tracker.tick(now,**controls)
        if self.mode=='social':return contextual
        return self.choose(now,**controls)

    def choose(self, now, **controls):
        snapshot=self.tracker.snapshot(now)
        self.noticed.intersection_update(t['id'] for t in snapshot['targets'])
        blocked=(controls.get('touching') or controls.get('session') or
                 not controls.get('foreground',True) or not controls.get('enabled',True))
        visible=[t for t in snapshot['targets'] if t['last_seen']==self.frame_at]
        selected=None
        if not blocked and snapshot['available']:
            if self.mode=='tracking' and visible:
                selected=max(visible,key=lambda t:(t['box'][2]*t['box'][3],-t['id']))
            elif self.mode=='reactive':
                selected=next((t for t in visible if t['id']==self.selected and now<self.until),None)
                new=[t for t in visible if t['id'] not in self.noticed]
                if selected is None and new:
                    selected=max(new,key=lambda t:(t['box'][2]*t['box'][3],-t['id']))
                    self.noticed.add(selected['id']);self.until=now+.6
        self.selected=selected['id'] if selected else None
        gaze=[selected['box'][0]*2+selected['box'][2]-1,
              selected['box'][1]*2+selected['box'][3]-1] if selected else [0.,0.]
        return dict(active=selected is not None,at=now,state='attend' if selected else 'idle',
                    track_id=self.selected,kind='face' if selected else None,
                    gaze=[round(v,5) for v in gaze],expression='neutral',tilt=0.,hold_seconds=.65 if selected else 0.)

    def snapshot(self, now):
        snapshot=self.tracker.snapshot(now)
        if self.mode!='social':snapshot['selected']=self.selected
        return snapshot


def attention_metrics(trace, duration):
    """Time-weighted ownership, not animation counts, recall, latency or comfort."""
    seconds={'face':0.,'hand':0.,'other':0.,'released':0.}
    longest={'face':0.,'hand':0.};episodes={'face':0,'hand':0}
    previous=None;streak=0.
    for index,record in enumerate(trace):
        after=trace[index+1]['at'] if index+1<len(trace) else EPOCH+duration
        dt=max(0.,min(EPOCH+duration,after)-max(EPOCH,record['at']))
        if not dt:continue
        command=record['command'];kind=command.get('kind') if command['active'] else None
        key=(kind,command.get('track_id')) if kind in longest else None
        seconds[kind if key else 'other' if command['active'] else 'released']+=dt
        if key is not None:
            if key==previous:streak+=dt
            else:streak=dt;episodes[kind]+=1
            longest[kind]=max(longest[kind],streak)
        else:streak=0.
        previous=key
    observed=sum(seconds.values())
    return dict(observed_seconds=round(observed,6),
                face_owned_seconds=round(seconds['face'],6),hand_owned_seconds=round(seconds['hand'],6),
                other_visual_seconds=round(seconds['other'],6),released_seconds=round(seconds['released'],6),
                visual_owned_percent=round(100*(observed-seconds['released'])/observed,3) if observed else 0.,
                longest_face_fixation_seconds=round(longest['face'],6),
                longest_hand_follow_seconds=round(longest['hand'],6),
                face_episodes=episodes['face'],hand_episodes=episodes['hand'])


def compare_visual_scenario(path_or_dict):
    spec=_scenario(path_or_dict);production=run_visual_scenario(spec)
    reference=dict(spec,checks=[])
    metrics={}
    for mode in POLICIES:
        result=production if mode=='anticipatory' else run_visual_scenario(
            reference,policy_factory=lambda mode=mode:ReferenceAttention(mode))
        metrics[mode]=attention_metrics(result['trace'],result['duration_seconds'])
    return {'scenario':spec['name'],'simulated':True,'duration_seconds':spec['duration'],
            'production_checks_passed':production['passed'],'production_checks':production['checks'],
            'policy_definitions':dict(POLICIES),'policies':metrics,
            'scope':'Identical idealized detections and control schedule. No camera, renderer, model or production state. Physical comparisons and naturalness remain unverified.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scenario',nargs='?',default='all')
    parser.add_argument('--compare',action='store_true',help='Compare the five ADR evaluation conditions offline')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args();paths=sorted(SCENARIOS.glob('*.json')) if args.scenario=='all' else [args.scenario]
    run=compare_visual_scenario if args.compare else run_visual_scenario
    results=[run(path) for path in paths];output=results if args.scenario=='all' else results[0]
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(output,indent=2)+'\n')
        print(json.dumps([{'scenario':r['scenario'],'passed':r.get('production_checks_passed',r.get('passed')),
                           **({'policies':r['policies']} if args.compare else {})} for r in results],indent=2))
    else:print(json.dumps(output,indent=2))
    return int(not all(r.get('production_checks_passed',r.get('passed')) for r in results))


if __name__=='__main__':raise SystemExit(main())
