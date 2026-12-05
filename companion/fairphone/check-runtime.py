#!/usr/bin/env python3
"""Portable Pip smoke check: stdlib only, temporary state, no display or sensors.

Run from any directory. Keep this file in companion/fairphone, or pass
--runtime-root pointing to the directory containing mind.py and scenarios/.
The live service deliberately uses an absent body socket. Replays are virtual,
all observations are labelled simulated, and relationship learning is disabled.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def replay_checks(root):
    sys.path.insert(0, str(root))
    from replay import run_scenario

    results = []
    visual=sorted((root/'scenarios/visual').glob('*.json'))
    require(len(visual)>=4, 'Visual replay fixtures are missing')
    names=['desk','wearable','repetition','touch','quiet','recovery']+['visual/'+p.stem for p in visual]
    names += ['independent/'+p.stem for p in sorted((root/'scenarios/independent').glob('*.json'))]
    for name in names:
        first, second = run_scenario(name), run_scenario(name)
        require(first['passed'], f'{name}: acceptance checks failed: {first["checks"]}')
        require(first == second, f'{name}: replay was not deterministic')
        require(first['simulated'] and all(item.get('simulated') is True
                                          for item in first['trace']),
                f'{name}: unlabelled simulated trace')
        results.append({'scenario': name, 'passed': True, 'deterministic': True,
                        'trace_sha256': digest(first), 'checks': first['checks']})
    return results


class IsolatedMind:
    def __init__(self, runtime, directory):
        self.runtime, self.directory = runtime, directory
        self.path = directory/'mind.sock'
        self.state = directory/'isolated-state'
        self.process = None
        self.log = None
        self.client = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.client.bind(str(directory/'client.sock'))
        self.client.settimeout(.5)

    def request(self, command, **fields):
        self.client.sendto(json.dumps({'command': command, **fields}).encode(), str(self.path))
        result = json.loads(self.client.recv(65536))
        require(result.get('ok'), f'Mind command {command} failed: {result}')
        return result

    def start(self):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
                   XDG_STATE_HOME=str(self.directory/'unused-xdg'))
        self.log = open(self.directory/'mind.log', 'ab')
        self.process = subprocess.Popen(
            [sys.executable, str(self.runtime/'mind.py'), '--simulation',
             '--profile', str(self.runtime/'personality.json'),
             '--state-dir', str(self.state), '--socket', str(self.path),
             '--body-socket', str(self.directory/'absent-body.sock'), '--duration', '20'],
            env=env, stdout=self.log, stderr=subprocess.STDOUT)
        deadline = time.monotonic()+5
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError('Isolated mind exited: '+(self.directory/'mind.log').read_text())
            if self.path.exists():
                try:
                    return self.request('status')
                except (FileNotFoundError, ConnectionRefusedError, socket.timeout):
                    pass
            time.sleep(.02)
        raise TimeoutError('Isolated mind did not become ready in five seconds')

    def wait_for(self, predicate, description):
        deadline = time.monotonic()+5
        while time.monotonic() < deadline:
            result = self.request('status')
            if predicate(result):
                return result
            time.sleep(.03)
        raise TimeoutError(description)

    def stop(self):
        if not self.process:
            return
        try:
            if self.process.poll() is None and self.path.exists():
                self.request('stop')
        except (OSError, ValueError, AssertionError):
            pass
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=2)
        finally:
            self.log.close()
            self.log = None
        code = self.process.returncode
        self.process = None
        require(code == 0, f'Isolated mind exited with {code}: '+
                (self.directory/'mind.log').read_text())

    def close(self):
        try:
            self.stop()
        finally:
            self.client.close()


def service_checks(root, directory):
    mind = IsolatedMind(root, directory)
    try:
        first = mind.start()
        identity = first['continuity']['identity']
        require(first['simulation'], 'Mind did not start in simulation mode')
        require(not first['body_connected'], 'Unexpected connection to display hardware')
        require(first['storage'] == str(mind.state), 'Mind used an unexpected state directory')
        settled = mind.wait_for(lambda s: s['attention']['activity'] and
                                not s['attention']['busy'], 'Scripted director did not settle')
        require(settled['attention']['simulated'], 'Activity was not labelled simulated')
        observation = {'source': 'smoke_light', 'kind': 'light', 'value': .4,
                       'at': time.time(), 'confidence': .95, 'simulated': True}
        mind.request('observe', observation=observation)
        observed = mind.request('attention')['attention']['perception']['smoke_light']
        require(observed['known'] and observed['simulated'] and observed['value'] == .4,
                'Observation did not reach the factual snapshot')
        # Even an evdev-tagged synthetic gesture must not train this test character.
        for event in ('contact', 'stroke'):
            mind.client.sendto(json.dumps({'event': event, 'source': 'evdev',
                'duration': 2, 'x': 240, 'y': 120, 'travel': 200}).encode(), str(mind.path))
        touched = mind.wait_for(lambda s: s['observations']['received'] == 2,
                                'Semantic touch events did not reach the service')
        require(touched['observations']['accepted_touch_events'] == 0,
                'Simulation incorrectly enabled relationship learning')
        memory = mind.request('memory')
        require(sum(memory['counts'].values()) == 0 and not memory['memory'],
                'Simulation fabricated encounter memories')
        mind.request('quiet', minutes=1)
        require(mind.request('status')['continuity']['quiet_until'] > time.time(),
                'Explicit quiet request did not take effect')
        mind.request('resume')
        mind.request('flush')
        before = json.loads((mind.state/'state.json').read_text())
        require(before['attention']['simulated'], 'Attention state was not saved')
        mind.stop()
        require(not mind.path.exists(), 'Clean shutdown left its service socket behind')
        require(json.loads((mind.state/'state.json').read_text())['id'] == identity,
                'Clean shutdown lost the character identity')
        restored = mind.start()
        require(restored['continuity']['identity'] == identity, 'Restart lost character identity')
        require(restored['storage_recovery'] == 'loaded', 'Restart did not load its checkpoint')
        require(sum(restored['continuity']['counts'].values()) == 0,
                'Restart changed interaction counts')
        mind.stop()
        return {'passed': True, 'body_connected': False, 'simulation': True,
                'checks': ['scripted director', 'observation ingestion',
                           'touch routing without relationship learning', 'quiet/resume',
                           'atomic checkpoint', 'clean shutdown', 'identity restored'],
                'state_directory_mode': oct(mind.state.stat().st_mode & 0o777),
                'state_file_mode': oct((mind.state/'state.json').stat().st_mode & 0o777)}
    finally:
        mind.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime-root', type=Path, help='Directory containing mind.py and scenarios/.')
    parser.add_argument('--output', type=Path, help='Optional persistent JSON report; temporary test state is deleted.')
    args = parser.parse_args()
    candidates = (Path(__file__).resolve().parent, Path(__file__).resolve().parent.parent)
    root = (args.runtime_root or next((p for p in candidates if (p/'mind.py').is_file()),
                                      candidates[-1])).resolve()
    required = ('mind.py', 'development.py', 'continuity.py', 'perception.py', 'activity.py', 'independent.py', 'independent_replay.py', 'replay.py', 'visual_attention.py', 'visual_replay.py', 'acoustic.py',
                'personality.json', 'scenarios')
    missing = [name for name in required if not (root/name).exists()]
    if missing:
        parser.error('Missing runtime files in '+str(root)+': '+', '.join(missing))
    started = time.monotonic()
    report = {'passed': False, 'platform': platform.platform(), 'machine': platform.machine(),
              'python': platform.python_version(), 'stdlib_only': True,
              'runtime_root': str(root), 'hardware_access': False, 'production_state_access': False}
    try:
        report['replays'] = replay_checks(root)
        with tempfile.TemporaryDirectory(prefix='pip-smoke-', dir='/tmp') as temp:
            report['service'] = service_checks(root, Path(temp))
        report.update(passed=True, temporary_state_removed=not Path(temp).exists())
    except Exception as error:
        report['error'] = f'{type(error).__name__}: {error}'
    report['elapsed_seconds'] = round(time.monotonic()-started, 3)
    output = json.dumps(report, indent=2, allow_nan=False)+'\n'
    if args.output:
        args.output.write_text(output)
    print(output, end='')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
