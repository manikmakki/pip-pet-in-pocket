#!/usr/bin/env python3
"""Behavior-level checks for isolated environmental-attention replays."""
import copy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from activity import ScriptedDirector
from replay import EPOCH, SCENARIOS, run_scenario


def fixture(name):
    return json.loads((SCENARIOS / (name + '.json')).read_text())


def records(result, kind):
    return [record for record in result['trace'] if record['kind'] == kind]


class ReplayTests(unittest.TestCase):
    def test_six_scenario_acceptance_checks(self):
        for path in sorted(SCENARIOS.glob('*.json')):
            with self.subTest(scenario=path.stem):
                result = run_scenario(path)
                self.assertTrue(result['passed'], result['checks'])
                self.assertTrue(result['simulated'])
                self.assertTrue(all(record.get('simulated') is True for record in result['trace']))
                if path.stem != 'recovery':
                    self.assertFalse(records(result, 'error'))

    def test_replays_are_deterministic(self):
        for name in ('desk', 'wearable', 'repetition', 'touch', 'quiet', 'recovery'):
            with self.subTest(scenario=name):
                self.assertEqual(run_scenario(fixture(name)), run_scenario(fixture(name)))

    def test_pursuit_survives_arrival_and_resumes(self):
        result = run_scenario('desk')
        operations = [record['operation'] for record in records(result, 'decision')]
        self.assertIn('suspend', operations)
        self.assertIn('resume', operations)
        suspended = [record for record in records(result, 'activity') if record.get('suspended')]
        self.assertTrue(suspended)
        self.assertTrue(all(record['suspended']['kind'] == 'simulated_work' for record in suspended))
        completion = records(result, 'completion')
        self.assertEqual(len(completion), 1)
        self.assertEqual(completion[0]['result']['status'], 'completed')
        self.assertTrue(completion[0]['result']['simulated'])

    def test_repetition_is_less_disruptive_without_losing_observations(self):
        result = run_scenario('repetition')
        attention = records(result, 'attention')
        first = [r for r in attention if r['at'] < EPOCH + 5]
        last = [r for r in attention if r['at'] > EPOCH + 13]
        self.assertTrue(first and last)
        first_values = [r.get('event', r).get('salience') for r in first]
        last_values = [r.get('event', r).get('salience') for r in last]
        # The exact curve is configurable; the direction of habituation matters.
        self.assertLess(max(last_values), max(first_values))
        self.assertTrue(result['final']['perception']['flicker']['known'])

    def test_touch_supersedes_pending_result(self):
        result = run_scenario('touch')
        self.assertTrue(records(result, 'stale'))
        self.assertTrue(any(r['reason'] == 'touch' for r in records(result, 'wake')))
        self.assertFalse(result['final']['busy'])

    def test_quiet_wait_is_event_driven(self):
        result = run_scenario('quiet')
        self.assertTrue(records(result, 'action_result'))
        self.assertFalse(any(record['result']['accepted'] for record in records(result, 'action_result')))
        reasons = {record['reason'] for record in records(result, 'wake')}
        self.assertTrue({'startup', 'environment', 'review', 'task_completed'} <= reasons)
        self.assertLessEqual(len(records(result, 'request')), 5)
        self.assertIsNone(result['final']['review_at'])

    def test_isolation_never_opens_a_production_store(self):
        spec = fixture('desk')
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / 'companion'
            state.mkdir()
            memory = state / 'state.json'
            memory.write_text('{"sentinel":"real relationship memory"}\n')
            original = hashlib.sha256(memory.read_bytes()).hexdigest()
            with patch.dict(os.environ, {'XDG_STATE_HOME': directory}), \
                    patch('builtins.open', side_effect=AssertionError('Unexpected file access')), \
                    patch('pathlib.Path.open', side_effect=AssertionError('Unexpected file access')):
                result = run_scenario(spec)
            self.assertTrue(result['passed'])
            self.assertEqual(hashlib.sha256(memory.read_bytes()).hexdigest(), original)
            self.assertEqual(sorted(p.name for p in state.iterdir()), ['state.json'])

    def test_callbacks_report_acceptance_and_mock_touch_without_mutating_fixture(self):
        spec = fixture('touch')
        original = copy.deepcopy(spec)
        seen_events, seen_actions, seen_ticks = [], [], []

        def action_sink(action, now):
            seen_actions.append((action, now))
            return {'accepted': False, 'reason': 'physical touch priority', 'simulated': True}

        result = run_scenario(spec, action_sink=action_sink,
                              event_sink=lambda event, now: seen_events.append((event, now)),
                              tick_sink=lambda runtime, now: seen_ticks.append(now))
        self.assertEqual(spec, original)
        self.assertTrue(seen_actions)
        self.assertTrue(any(event['kind'] == 'touch' for event, _ in seen_events))
        self.assertGreater(len(seen_ticks), len(seen_events))
        self.assertTrue(all(not r['result']['accepted'] for r in records(result, 'action_result')))
        requests = records(result, 'request')
        changes = [change for r in requests for change in r['request']['changes']]
        touch = [change for change in changes if change['type'] == 'touch']
        self.assertTrue(touch)
        self.assertTrue(all(change.get('simulated') is True for change in touch))

    def test_preview_failure_becomes_action_result(self):
        def broken(action, now):
            raise RuntimeError('Preview display disconnected')
        result = run_scenario('desk', action_sink=broken)
        self.assertTrue(result['passed'])
        failed = records(result, 'action_result')
        self.assertTrue(failed)
        self.assertTrue(all('disconnected' in record['result']['reason'] for record in failed))

    def test_realtime_fault_delay_overrides_fast_headless_delay(self):
        spec = {'name': 'delay-control', 'duration': 0,
                'events': [{'at': 0, 'kind': 'director', 'delay': 0, 'realtime_delay': .01}]}
        for realtime, expected in ((False, 0), (True, .01)):
            with self.subTest(realtime=realtime):
                director = ScriptedDirector()
                with patch('replay.ScriptedDirector', return_value=director):
                    run_scenario(spec, realtime=realtime)
                self.assertEqual(director.delay, expected)


if __name__ == '__main__':
    unittest.main()
