#!/usr/bin/env python3
"""Character/checkpoint checks in the isolated Android development package.

No production import, device settings, root, capture or model access. Controlled
touch changes only the test profile. Optional fault tests preserve and restore
the latest healthy primary/backup before deliberately damaging test files.
"""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from continuity import validate_state

PACKAGE = 'org.pipcompanion.android.test'
COMPONENT = PACKAGE + '/org.pipcompanion.android.MainActivity'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial', required=True)
    parser.add_argument('--storage-faults', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    checks = []
    previous_body = None

    def adb(*parts, data=None):
        p = subprocess.run(['adb', '-s', args.serial, *parts], input=data,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=25)
        if p.returncode:
            raise RuntimeError(p.stderr.decode(errors='replace') or p.stdout.decode(errors='replace'))
        return p.stdout

    def shell(*parts, data=None):
        return adb('shell', shlex.join(parts), data=data)

    def read(name):
        return shell('run-as', PACKAGE, 'cat', 'files/' + name)

    def write(name, value):
        shell('run-as', PACKAGE, 'sh', '-c', 'cat > ' + shlex.quote('files/' + name), data=value)

    def stop():
        shell('am', 'force-stop', PACKAGE)

    def start():
        nonlocal previous_body
        try: previous_body = status().get('body_generation')
        except (RuntimeError, ValueError): previous_body = None
        shell('am', 'start', '-W', '-n', COMPONENT)

    def status():
        return json.loads(read('body-status.json'))

    def wait(predicate, label):
        deadline = time.monotonic() + 15
        last = None
        while time.monotonic() < deadline:
            try:
                last = predicate()
                if last:
                    checks.append(label); print('PASS', label, flush=True); return last
            except (RuntimeError, ValueError, KeyError):
                pass
            time.sleep(.2)
        raise AssertionError(label + ': timed out')

    def healthy():
        s = status()
        return s if s.get('foreground') and s.get('character', {}).get('context') and s.get('body_generation') != previous_body else None

    def recovery_state(expected):
        s = status()
        return s if s.get('body_generation') != previous_body and s.get('character', {}).get('recovery') == expected else None

    def durable(state):
        return {key: state[key] for key in ('id','counts','preferences','development','meaningful_seconds','encounters')}

    stop(); start()
    before = wait(healthy, 'native character ready')
    identity = before['character']['context']['identity']
    counts = before['character']['context']['counts']
    view = [float(x) for x in before['viewport'].split(',')]
    origin = [float(x) for x in before.get('view_origin', '0,0').split(',')]
    y = round(origin[1] + (view[1] + view[3]) / 2)
    x1, x2 = [round(origin[0] + view[0] + (view[2] - view[0]) * f) for f in (.25,.75)]
    shell('input', 'swipe', str(x1), str(y), str(x2), str(y), '950')

    def learned():
        value = json.loads(read('character/state.json'))
        validate_state(value)
        return value if value['id'] == identity and value['counts']['stroke'] > counts['stroke'] else None

    learned_state = wait(learned, 'native gesture reaches compatible durable checkpoint')
    shell('input', 'keyevent', 'KEYCODE_HOME')
    wait(lambda: not status()['foreground'], 'foreground loss recorded')
    time.sleep(.3) # Allow the already-queued controlled pause checkpoint to commit.
    healthy_primary = read('character/state.json')
    healthy_backup = read('character/state.json.bak')
    stop(); start()
    resumed = wait(healthy, 'character restored after process death')
    assert resumed['character']['context']['identity'] == identity
    restored = json.loads(read('character/state.json'))
    assert durable(restored) == durable(json.loads(healthy_primary))
    checks.append('identity and learned state preserved across process death')
    print('PASS', checks[-1], flush=True)

    if args.storage_faults:
        shell('input', 'keyevent', 'KEYCODE_HOME')
        wait(lambda: not status()['foreground'], 'pre-fault checkpoint requested')
        time.sleep(.3)
        healthy_primary = read('character/state.json')
        healthy_backup = read('character/state.json.bak')
        healthy_profile = read('character/profile.json')
        expected = durable(json.loads(healthy_primary))
        assert durable(json.loads(healthy_backup)) == expected, 'backup not current enough for isolated recovery test'
        stop()
        try:
            write('character/state.json', b'{broken-test-checkpoint')
            start()
            wait(lambda: recovery_state('recovered_backup'), 'corrupt primary recovers last-good backup')
            assert durable(json.loads(read('character/state.json'))) == expected
            assert read('character/state.corrupt.json').startswith(b'{broken-test-checkpoint')
            stop()
            unsupported = json.loads(healthy_primary); unsupported['version'] = 99
            write('character/state.json', json.dumps(unsupported).encode())
            start()
            wait(lambda: recovery_state('failed_preserved'), 'unsupported schema refuses silent replacement')
            assert json.loads(read('character/state.json'))['version'] == 99
            stop()
            optional = json.loads(healthy_primary); optional['development'] = dict(version=99, marker='isolated-recovery-test')
            write('character/state.json', json.dumps(optional).encode())
            start()
            wait(healthy, 'optional extension recovery keeps character available')
            recovered = json.loads(read('character/state.json'))
            for key in ('id','counts','preferences','meaningful_seconds','encounters'):
                assert recovered[key] == json.loads(healthy_primary)[key], key
            preserved = json.loads(read('character/state.development-recovery.json'))
            assert preserved['development']['marker'] == 'isolated-recovery-test'
            checks.append('invalid optional learning fields preserve identity and original evidence')
            print('PASS', checks[-1], flush=True)
            duplicate = b'{"id":"00000000-0000-4000-8000-000000000000",' + healthy_primary.lstrip()[1:]
            nested = json.loads(healthy_primary)
            nest = []
            for _ in range(40): nest = [nest]
            nested['future_history'] = nest
            for damaged, label in [(duplicate, 'duplicate JSON keys rejected with backup recovery'),
                                   (json.dumps(nested).encode(), 'excessive JSON nesting rejected with backup recovery')]:
                stop()
                write('character/state.json.bak', healthy_backup)
                write('character/state.json', damaged)
                start()
                wait(lambda: recovery_state('recovered_backup'), label)
                assert durable(json.loads(read('character/state.json'))) == expected
                assert read('character/state.corrupt.json') == damaged
            stop()
            oversized = b' ' * 524289
            write('character/state.json', oversized)
            start()
            wait(lambda: recovery_state('failed_preserved'), 'oversized checkpoint preserved without replacement')
            assert len(read('character/state.json')) == len(oversized)
            stop()
            write('character/state.json', healthy_primary)
            unicode_profile = json.loads(healthy_profile)
            unicode_profile.update(name='Pip 🐾', description='Gentle 日本語 companion 🐾')
            write('character/profile.json', json.dumps(unicode_profile, ensure_ascii=False).encode())
            start()
            unicode_status = wait(healthy, 'Unicode profile crosses Android/native bridge')
            assert unicode_status['character']['context']['name'] == 'Pip 🐾'
            assert unicode_status['character']['context']['temperament'] == 'Gentle 日本語 companion 🐾'
        finally:
            stop()
            write('character/state.json', healthy_primary)
            write('character/state.json.bak', healthy_backup)
            write('character/profile.json', healthy_profile)
            start()
            wait(healthy, 'healthy test checkpoint restored after fault tests')
    result = dict(passed=True, checks=checks, injected=True, storage_faults=args.storage_faults,
                  scope='Isolated Android character/checkpoint slice; no full parity claim')
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
