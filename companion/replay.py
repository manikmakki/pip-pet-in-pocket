#!/usr/bin/env python3
"""Isolated, deterministic environmental-attention replays.

run_scenario accepts an optional action_sink(action, epoch_seconds) returning an
acceptance/result dictionary, and event_sink(event, epoch_seconds) for a physical
preview adapter. Neither callback is used by headless tests. No Character, Store,
production socket, or persistent memory directory is opened here.
"""

import argparse
import copy
import json
from pathlib import Path
import time

from activity import ActivityRuntime, ScriptedDirector


ROOT = Path(__file__).resolve().parent
SCENARIOS = ROOT / 'scenarios'
EPOCH = 1_800_000_000.0
MOCK_CONTEXT = {
    'name': 'Pip', 'mood': 'curious', 'quiet': False,
    'affect': {'energy': .8, 'comfort': .66, 'interest': .45},
    'traits': {'curiosity': .68, 'playfulness': .45, 'gentleness': .82},
    'familiarity': 0, 'preferences': {}, 'recent_memories': [],
    'memory_scope': 'Isolated replay; no production relationship learning.',
    'simulated': True,
}


def _path(value, path):
    for part in path.split('.') if path else []:
        if isinstance(value, dict) and part in value:
            value = value[part]
        else:
            return None
    return value


def _matches(value, expected):
    if isinstance(expected, dict):
        return isinstance(value, dict) and all(
            key in value and _matches(value[key], item) for key, item in expected.items())
    if isinstance(expected, list):
        return isinstance(value, list) and all(item in value for item in expected)
    return value == expected


def _checks(specs, trace, final):
    results = []
    for spec in specs:
        if spec.get('where', 'trace') == 'final':
            actual = _path(final, spec.get('path', ''))
            passed = (_matches(actual, spec['equals']) if 'equals' in spec
                      else actual is not None)
        else:
            records = [record for record in trace if _matches(record, spec.get('match', {}))]
            if 'after' in spec:
                records = [r for r in records if r.get('at', EPOCH) >= EPOCH + spec['after']]
            if 'before' in spec:
                records = [r for r in records if r.get('at', EPOCH) <= EPOCH + spec['before']]
            actual = len(records)
            passed = actual >= spec.get('at_least', 0) and actual <= spec.get('at_most', float('inf'))
        results.append({'label': spec['label'], 'passed': passed, 'actual': actual})
    return results


def _scenario(path_or_dict):
    if isinstance(path_or_dict, dict):
        return copy.deepcopy(path_or_dict)
    path = Path(path_or_dict)
    if not path.is_file():
        path = SCENARIOS / (str(path_or_dict).removesuffix('.json') + '.json')
    return json.loads(path.read_text())


def run_scenario(path_or_dict, action_sink=None, event_sink=None, realtime=False, tick_sink=None):
    """Run a fixture in virtual time; optional callbacks can drive a silent display preview.

    Fixtures use seconds relative to a fixed epoch. Director workers settle at a
    fixed virtual timestamp; only async_windows deliberately advance time while
    work is pending. Thus worker scheduling never changes replay timestamps.
    Director fault-injection delay is wall-clock time. A director event may set
    realtime_delay to override delay only for a paced physical preview, where
    elapsed wall time must span the later interruption.
    """
    spec = _scenario(path_or_dict)
    if spec.get('engine') == 'independent':
        from independent_replay import run_independent_scenario
        if any(callback is not None for callback in (action_sink, event_sink, tick_sink)) or realtime:
            raise ValueError('Independent fixtures use isolated headless acknowledgements')
        return run_independent_scenario(spec)
    if spec.get('engine') == 'visual':
        from visual_replay import run_visual_scenario
        if any(callback is not None for callback in (action_sink, event_sink, tick_sink)):
            raise ValueError('Visual fixtures are headless; physical preview callbacks are not supported')
        return run_visual_scenario(spec, realtime=realtime)
    duration, interval = float(spec['duration']), float(spec.get('tick_seconds', .1))
    if not 0 < interval <= 1 or not 0 <= duration <= 3600:
        raise ValueError('Replay duration must be 0..3600s and tick interval 0..1s.')
    events = sorted(enumerate(spec.get('events', [])), key=lambda pair: (pair[1]['at'], pair[0]))
    if any(not 0 <= float(event['at']) <= duration for _, event in events):
        raise ValueError('Replay events must fall within the scenario duration.')
    director = ScriptedDirector(**spec.get('director', {}))
    runtime = ActivityRuntime(director, EPOCH, perception_config=spec.get('source_config'), simulated=True)
    trace, quiet, body_available = [], False, True
    action_sink = action_sink or (lambda action, now: {'accepted': True, 'simulated': True})
    start_wall = time.monotonic()
    last_snapshot = None

    def collect():
        trace.extend(runtime.drain_trace())

    def advance(now, settle=True):
        nonlocal last_snapshot
        deadline = time.monotonic() + 5
        while True:
            actions = runtime.step(now, copy.deepcopy(MOCK_CONTEXT), quiet=quiet,
                                   body_available=body_available)
            collect()
            for action in actions:
                try:
                    result = action_sink(copy.deepcopy(action), now)
                    if not isinstance(result, dict):
                        result = {'accepted': bool(result), 'simulated': True}
                except Exception as exc:  # A broken preview must not strand the runtime.
                    result = {'accepted': False, 'reason': 'Preview error: ' + str(exc), 'simulated': True}
                runtime.action_result(action['id'], result, now)
                collect()
            current = runtime.context(now)
            if not settle or not current.get('busy'):
                break
            if time.monotonic() > deadline:
                raise TimeoutError('Director did not settle within five wall-clock seconds.')
            time.sleep(.001)
        snapshot = {key: current.get(key) for key in
                    ('activity', 'suspended', 'wake_on', 'review_at', 'summary', 'baseline', 'last_error')}
        if snapshot != last_snapshot:
            trace.append({'at': now, 'kind': 'snapshot', 'simulated': True, **copy.deepcopy(snapshot)})
            last_snapshot = copy.deepcopy(snapshot)

    # Include exact input timestamps alongside the regular clock grid.
    times = {round(i * interval, 6) for i in range(int(duration / interval) + 1)}
    times.update(float(event['at']) for _, event in events)
    times.add(duration)
    cursor = 0
    try:
        for offset in sorted(times):
            now = EPOCH + offset
            if realtime:
                pause = start_wall + offset - time.monotonic()
                if pause > 0:
                    time.sleep(pause)
            while cursor < len(events) and float(events[cursor][1]['at']) <= offset:
                event = copy.deepcopy(events[cursor][1])
                cursor += 1
                kind = event['kind']
                trace.append({'at': now, 'kind': 'replay_input', 'simulated': True, 'input': event})
                if event_sink:
                    event_sink(copy.deepcopy(event), now)
                if kind == 'observe':
                    obs = copy.deepcopy(event['observation'])
                    obs.update(at=now, simulated=True)
                    runtime.observe(obs, now)
                elif kind == 'touch':
                    touch = copy.deepcopy(event['event'])
                    touch.update(source='replay', simulated=True)
                    runtime.touch(touch, now)
                elif kind == 'quiet':
                    quiet = bool(event['value'])
                elif kind == 'body':
                    body_available = bool(event['available'])
                elif kind == 'director':
                    for key in ('available', 'delay'):
                        if key in event:
                            setattr(director, key, event[key])
                    if realtime and 'realtime_delay' in event:
                        director.delay = event['realtime_delay']
                elif kind == 'restart':
                    saved = runtime.persistent(now)
                    runtime.close()
                    runtime = ActivityRuntime(director, now, restored=saved,
                                              perception_config=spec.get('source_config'), simulated=True)
                    trace.append({'at': now, 'kind': 'replay_restart', 'simulated': True})
                else:
                    raise ValueError(f'Unknown replay event kind: {kind}')
                collect()
            settle = not any(window['from'] <= offset < window['until']
                             for window in spec.get('async_windows', []))
            if tick_sink:
                tick_sink(runtime, now)
            advance(now, settle)
        final = runtime.context(EPOCH + duration)
        checks = _checks(spec.get('checks', []), trace, final)
        return {'scenario': spec['name'], 'simulated': True, 'passed': all(c['passed'] for c in checks),
                'duration_seconds': duration, 'checks': checks, 'trace': trace, 'final': final}
    finally:
        runtime.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scenario', nargs='?', default='all', help='Fixture name/path, or all.')
    parser.add_argument('--output', type=Path, help='Write full JSON trace to this path.')
    parser.add_argument('--realtime', action='store_true', help='Pace virtual events in wall time.')
    args = parser.parse_args()
    paths = (sorted(SCENARIOS.glob('*.json')) + sorted((SCENARIOS / 'visual').glob('*.json')) + sorted((SCENARIOS / 'independent').glob('*.json'))
             if args.scenario == 'all' else [args.scenario])
    results = [run_scenario(path, realtime=args.realtime) for path in paths]
    output = results if args.scenario == 'all' else results[0]
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(output, indent=2) + '\n')
        print(json.dumps([{'scenario': result['scenario'], 'passed': result['passed'],
                           'checks': result['checks']} for result in results], indent=2))
    else:
        print(json.dumps(output, indent=2))
    return 0 if all(result['passed'] for result in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
