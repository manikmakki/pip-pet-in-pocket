#!/usr/bin/env python3
"""Cross-language character contracts, using isolated state and prescribed draws."""
import copy
import json
import math
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

from continuity import Character, new_state, load_profile

ROOT = Path(__file__).resolve().parent
PROFILE = load_profile(ROOT / 'personality.json')
IDENTITY = '12345678-1234-4567-89ab-123456789abc'


class Tape:
    def __init__(self, draws):
        self.draws = iter(draws)

    def random(self):
        return next(self.draws)

    def uniform(self, a, b):
        return a + (b - a) * self.random()


def reference(spec):
    tape = Tape(spec['draws'])

    class Reference(Character):
        # Install the same random source before the base constructor schedules
        # its two initial intervals. Keep the Python behavioral methods intact.
        def _interval(self, resting):
            self.rng = tape
            return super()._interval(resting)

        def quiet_hours(self, now):
            return quiet[0]

    quiet = [spec.get('quiet', False)]
    c = Reference(spec['profile'], copy.deepcopy(spec['state']), spec['start'])
    result = []
    for step in spec['steps']:
        now = step['now']
        quiet[0] = step.get('quiet', False)
        value = None
        action = step['action']
        if action == 'interaction':
            value = c.interaction(step['event'], now)
        elif action == 'advance':
            c.advance(now)
        elif action == 'bout':
            value = c.development.bout(step['evidence'])
        elif action == 'learning':
            c.development.enabled = step['enabled']
        elif action == 'intent':
            value = c.intent(now)
            if value and step.get('accepted', False):
                c.accepted(value, now)
        elif action == 'restart':
            c = Reference(spec['profile'], copy.deepcopy(c.state), now)
        else:
            raise AssertionError(action)
        context = c.context(now)
        result.append(copy.deepcopy(dict(result=value, context=context, state=c.state,
                                        development=c.development.inspect())))
    return result


def gesture(now, kind, duration=1., source='qt-touch', **extra):
    return dict(now=now, action='interaction', event=dict(source=source, event=kind,
        duration=duration, x=200., y=130., travel=140. if kind == 'stroke' else 0.,
        event_id=f'{source}-{now}-{kind}', **extra))


class CoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='pip-core-')
        cls.binary = str(Path(cls.tmp.name) / 'replay')
        subprocess.run(['g++', '-std=c++17', '-O1', '-Wall', '-Wextra', '-Werror',
                        str(ROOT/'core/replay.cpp'), str(ROOT/'core/character.cpp'),
                        '-o', cls.binary], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def compare(self, actual, expected, path='root'):
        if isinstance(expected, dict):
            self.assertIsInstance(actual, dict, path)
            self.assertEqual(set(actual), set(expected), path)
            for key in expected:
                self.compare(actual[key], expected[key], path + '.' + key)
        elif isinstance(expected, list):
            self.assertEqual(len(actual), len(expected), path)
            for i, (a, b) in enumerate(zip(actual, expected)):
                self.compare(a, b, f'{path}[{i}]')
        elif isinstance(expected, (int, float)) and not isinstance(expected, bool):
            self.assertTrue(math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-11),
                            f'{path}: {actual} != {expected}')
        elif path.endswith('.command') and expected.startswith('offer ') and expected != 'offer greeting':
            a, b = actual.split(), expected.split()
            self.assertEqual(a[:2], b[:2], path)
            for x, y in zip(a[2:], b[2:]):
                self.assertAlmostEqual(float(x), float(y), places=9, msg=path)
        else:
            self.assertEqual(actual, expected, path)

    def run_spec(self, steps, state=None, profile=None):
        rng = random.Random(914)
        spec = dict(profile=profile or PROFILE, state=state or new_state(100, IDENTITY), start=100,
                    draws=[rng.random() for _ in range(10000)], steps=steps)
        proc = subprocess.run([self.binary], input=json.dumps(spec), text=True,
                              capture_output=True, check=True)
        actual = json.loads(proc.stdout)
        self.compare(actual, reference(spec))
        return actual

    def test_gentle_development_rate_limit_and_return(self):
        steps = []
        for i in range(40):
            now = 105 + i * 4
            steps += [gesture(now, 'contact', 0), gesture(now + 1, 'stroke'),
                      dict(now=now + 3.2, action='intent', accepted=True)]
        steps += [dict(now=400, action='intent', accepted=True),
                  dict(now=500, action='intent', quiet=True, accepted=True),
                  dict(now=1000, action='advance'), dict(now=1001, action='restart')]
        self.run_spec(steps)

    def test_double_tap_pair_synthetic_and_brief_input(self):
        self.run_spec([gesture(101, 'contact', 0), gesture(101.2, 'tap', .2),
                       gesture(101.3, 'double_tap', .1), gesture(102, 'tap', .01),
                       gesture(104, 'hold', 1., source='control'),
                       gesture(106, 'hold', 2.), gesture(108, 'hold', 2., simulated=True),
                       dict(now=109, action='advance')])

    def test_activity_eligibility_bounds_duplicates_and_freeze(self):
        steps = []
        for i in range(200):
            steps.append(dict(now=110 + i, action='bout', evidence=dict(
                id=str(i), family=('firefly','pebbles','ball')[i % 3], accepted_actions=1,
                ending='natural', fit=(i % 7) / 6)))
        for extra in [dict(id='199'), dict(simulated=True), dict(accepted_actions=0),
                      dict(ending='interrupted'), dict(fit=-1)]:
            evidence = dict(id='bad', family='ball', accepted_actions=1, ending='natural', fit=.5)
            evidence.update(extra)
            steps.append(dict(now=400, action='bout', evidence=evidence))
        steps += [dict(now=401, action='learning', enabled=False),
                  dict(now=402, action='bout', evidence=dict(id='frozen',family='ball',accepted_actions=1,ending='natural',fit=.2)),
                  dict(now=500, action='restart'), dict(now=365*86400, action='advance')]
        self.run_spec(steps)

    def test_old_checkpoint_and_invalid_optional_extension(self):
        state = new_state(100, IDENTITY)
        state['preferences']['stroke'] = 9
        state.pop('development')
        self.run_spec([dict(now=110, action='advance')], state)
        state['development'] = dict(version=99)
        self.run_spec([dict(now=110, action='advance')], state)

    def test_clock_rollback_preserves_learning_and_memory(self):
        self.run_spec([gesture(110, 'hold', 2), gesture(109, 'tap', .2),
                       dict(now=105, action='advance'), dict(now=120, action='restart'),
                       dict(now=366*86400, action='advance')])

    def test_long_touch_history_preference_normalization_and_peeks(self):
        steps = []
        for i in range(400):
            now = 105 + i * 4
            kind = 'hold' if i < 200 else 'double_tap'
            steps.append(gesture(now, kind, 3. if kind == 'hold' else .12))
            if i % 20 == 0:
                steps.append(dict(now=now + 120, action='intent', accepted=True))
        steps += [dict(now=2000, action='intent', accepted=False),
                  dict(now=2300, action='intent', accepted=True),
                  dict(now=365*86400, action='restart')]
        self.run_spec(steps)

    def test_malformed_top_level_checkpoint_rejected(self):
        for mutation in [dict(version=99), dict(id='not-a-uuid'), dict(comfort=2),
                         dict(counts={'tap': True}), dict(saved_at=-1)]:
            state = new_state(100, IDENTITY); state.update(mutation)
            spec = dict(profile=PROFILE, state=state, start=100, steps=[])
            proc = subprocess.run([self.binary], input=json.dumps(spec), text=True, capture_output=True)
            self.assertNotEqual(proc.returncode, 0, mutation)

    def test_attention_history_normalization_and_nonexecution(self):
        state = new_state(100, IDENTITY)
        state['attention'] = dict(version=1, saved_at=99, wake_on=['touch', 'light.changed', 'touch'],
            activity=dict(id='observe', goal='Observe the room', kind='observe'),
            episodes=[dict(at=90, summary='An ordinary light episode.', ignored='extra')])
        self.run_spec([dict(now=110, action='advance'), dict(now=365*86400, action='restart')], state)

    def test_unicode_profile_and_preserved_unknown_history(self):
        profile = copy.deepcopy(PROFILE)
        profile['name'] = '🐾' * 40
        profile['description'] = 'Gentle 日本語 companion 🐾'
        state = new_state(100, IDENTITY)
        state['future_history'] = dict(summary='記憶 🐾')
        self.run_spec([gesture(110, 'hold', 2.), dict(now=120, action='restart')], state, profile)


if __name__ == '__main__':
    unittest.main()
