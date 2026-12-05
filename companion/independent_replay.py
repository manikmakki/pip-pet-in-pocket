"""Seeded virtual-world replay with a silent, idealized body acknowledgement.

No camera, microphone, model, production character or renderer is accessed.
The gaze stand-in uses the native face's critically damped motion equation.
"""
import copy
import math

from activity import ActivityRuntime


def run_independent_scenario(spec):
    from replay import EPOCH, _checks
    duration = float(spec['duration'])
    interval = float(spec.get('tick_seconds', .1))
    if not 0 <= duration <= 3600 or not .02 <= interval <= .2:
        raise ValueError('Independent replay needs duration 0..3600 and tick .02...2')
    runtime = ActivityRuntime(None, EPOCH, simulated=True, local_seed=spec['seed'], local_now=0,
                              local_families=spec.get('families'))
    play = runtime.independent
    development = None
    if spec.get('development'):
        from development import Development, neutral
        development = Development(neutral(),dict(curiosity=.6,playfulness=.6,gentleness=.6),isolated=True,
                                  enabled=spec.get('learning',True))
        play.development=development
        play.simulated=True
    body = dict(ok=True, active=True, visible=True, interaction_revision=0,
                settings=dict(independent_enabled=True, vocal_enabled=False))
    events = sorted(spec.get('events', []), key=lambda event: event['at'])
    if any(not 0 <= event['at'] <= duration for event in events):
        raise ValueError('Replay event outside scenario duration')
    times = {round(i*interval, 6) for i in range(int(duration/interval)+1)}
    times.update(event['at'] for event in events)
    times.add(duration)
    gaze, velocity, target = [0., 0.], [0., 0.], [0., 0.]
    cursor = 0
    quiet = session = reject = False
    trace = []
    trace_serial = 0
    snapshot = None
    previous = 0.
    active_seconds = 0.
    try:
        for now in sorted(times):
            dt, previous = now-previous, now
            for axis in range(2):
                delta = gaze[axis]-target[axis]
                temp = (velocity[axis]+20*delta)*dt
                gaze[axis] = target[axis]+(delta+temp)*math.exp(-20*dt)
                velocity[axis] = (velocity[axis]-20*temp)*math.exp(-20*dt)
            while cursor < len(events) and events[cursor]['at'] <= now:
                event = events[cursor]
                cursor += 1
                kind = event['kind']
                if kind == 'touch':
                    if development is None:raise ValueError('Touch learning requires developmental replay')
                    development.touch(dict(event=event['gesture'],duration=event['duration'],source='qt-touch',
                                           event_id='replay-touch-'+str(cursor),simulated=True))
                    play.pause(now,'Isolated replay touch')
                elif kind == 'body':
                    body.update(copy.deepcopy(event['fields']))
                    body['interaction_revision'] += 1
                elif kind == 'settings':
                    body['settings'].update(copy.deepcopy(event['fields']))
                elif kind == 'quiet':
                    quiet = event['value']
                elif kind == 'session':
                    session = event['value']
                elif kind == 'reject':
                    reject = event['value']
                else:
                    raise ValueError('Unknown independent replay event')
                trace.append(dict(at=EPOCH+now, kind='replay_input', simulated=True, input=event))
            packet = play.tick(now, body, quiet=quiet, session=session)
            if packet['active']:
                vocal = play.presented(dict(accepted=not reject, id=packet['id'],
                    seq=packet['seq'], gaze=list(gaze)), now)
                if not reject:
                    target = packet['gaze']
                    active_seconds += dt
                if vocal:
                    trace.append(dict(at=EPOCH+now, kind='vocal_offer', simulated=True, call=vocal['call']))
            while play.experiences:
                if development:development.bout(play.experiences.popleft())
            for record in play.trace:
                if record['serial'] > trace_serial:
                    trace.append(dict(record, at=EPOCH+record['at'], simulated=True))
                    trace_serial = record['serial']
            current = (play.status()['id'], play.status()['phase'], play.suspended_at is not None)
            if current != snapshot:
                snapshot = current
                trace.append(dict(at=EPOCH+now, kind='snapshot', simulated=True,
                                  id=current[0], phase=current[1], suspended=current[2]))
        final = play.status()
        final['active_seconds'] = round(active_seconds, 3)
        checks = _checks(spec.get('checks', []), trace, final)
        return dict(scenario=spec['name'], simulated=True, passed=all(c['passed'] for c in checks),
                    duration_seconds=duration, checks=checks, trace=trace, final=final)
    finally:
        runtime.close()
