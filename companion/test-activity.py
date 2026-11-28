#!/usr/bin/env python3
"""Director lifecycle tests with an explicit clock and isolated in-memory state."""
import copy
import threading
import time
import unittest

from activity import ActivityRuntime, ScriptedDirector, validate_persistent


def settle(runtime, now, quiet=False, body_available=True):
    actions = []
    deadline = time.monotonic() + 2
    while True:
        actions.extend(runtime.step(now, {'name': 'Test Pip'}, quiet, body_available))
        if not runtime.context(now)['busy']:
            return actions
        if time.monotonic() > deadline:
            raise AssertionError('Director did not settle')
        time.sleep(.001)


def observation(kind, value, now, source=None):
    return dict(source=source or kind, kind=kind, at=now, value=value,
                confidence=1, simulated=True)


class RecordingDirector:
    timeout = 2

    def __init__(self, callback=None):
        self.requests = []
        self.callback = callback or ScriptedDirector().decide

    def decide(self, request):
        self.requests.append(copy.deepcopy(request))
        return self.callback(request)


class ActivityTests(unittest.TestCase):
    def runtime(self, director=None, now=0, **kwargs):
        result = ActivityRuntime(director or ScriptedDirector(), now, **kwargs)
        self.addCleanup(result.close)
        return result

    def test_startup_progress_completion_then_no_empty_ticks(self):
        director = RecordingDirector()
        runtime = self.runtime(director, simulated=True)
        actions = settle(runtime, 0)
        self.assertEqual(actions[0]['expression'], 'focused')
        self.assertEqual(runtime.context(0)['activity']['kind'], 'simulated_work')
        settle(runtime, 20)
        self.assertEqual(runtime.context(20)['activity']['remaining'], 20)
        self.assertEqual(len(director.requests), 1)
        settle(runtime, 40)
        self.assertEqual(runtime.context(40)['activity']['kind'], 'rest')
        self.assertEqual(director.requests[-1]['wake_reason'], 'task_completed')
        self.assertTrue(director.requests[-1]['results'][0]['simulated'])
        self.assertEqual(director.requests[-1]['results'][0]['status'], 'completed')
        for now in range(41, 101):
            settle(runtime, now)
        self.assertEqual(len(director.requests), 2)

    def test_touch_priority_suspension_and_resumption(self):
        runtime = self.runtime(simulated=True)
        settle(runtime, 0)
        runtime.touch({'event': 'contact', 'source': 'replay'}, 5)
        self.assertEqual(settle(runtime, 5), [])
        self.assertIsNone(runtime.context(5)['baseline'])
        runtime.touch({'event': 'stroke', 'source': 'replay'}, 6)
        actions = settle(runtime, 6)
        self.assertEqual(actions[0]['expression'], 'content')
        state = runtime.context(6)
        self.assertEqual(state['activity']['id'], 'attend-touch')
        self.assertEqual(state['suspended']['id'], 'simulated-pattern')
        remaining = state['suspended']['remaining']
        settle(runtime, 9)
        state = runtime.context(9)
        self.assertEqual(state['activity']['id'], 'simulated-pattern')
        self.assertIsNone(state['suspended'])
        self.assertEqual(state['activity']['remaining'], remaining)

    def test_real_presence_is_anonymous_and_does_not_make_relationship_memory(self):
        director = RecordingDirector()
        runtime = self.runtime(director, simulated=True,
                               perception_config={'presence': {'persist_seconds': .1}})
        settle(runtime, 0)
        runtime.observe(observation('presence', False, 1), 1)
        settle(runtime, 1)
        self.assertEqual(len(director.requests), 1)
        runtime.observe(observation('presence', True, 2), 2)
        actions = settle(runtime, 2.2)
        self.assertEqual(actions[0]['expression'], 'happy')
        request = director.requests[-1]
        self.assertEqual(request['changes'][0]['type'], 'presence.arrived')
        self.assertNotIn('identity', request['observations']['presence'])
        self.assertEqual(runtime.context(2.2)['suspended']['kind'], 'simulated_work')
        self.assertNotIn('familiarity', runtime.persistent(2.2))
        settle(runtime, 6.2)
        self.assertEqual(runtime.context(6.2)['activity']['kind'], 'simulated_work')

    def test_production_has_no_simulated_work_and_ignores_control_touch(self):
        director = RecordingDirector()
        runtime = self.runtime(director)
        settle(runtime, 0)
        self.assertEqual(runtime.context(0)['activity']['kind'], 'observe')
        runtime.touch({'event': 'tap', 'source': 'control'}, 1)
        settle(runtime, 1)
        self.assertEqual(len(director.requests), 1)
        with self.assertRaises(ValueError):
            runtime.observe(observation('light', .5, 2), 2)
        runtime.observe({'kind': 'light', 'source': 'ambient', 'at': 2,
                         'confidence': 1, 'value': .4}, 2)
        self.assertTrue(runtime.context(2)['perception']['ambient']['known'])
        self.assertFalse(runtime.context(2)['perception']['ambient']['simulated'])
        settle(runtime, 45)
        self.assertEqual(runtime.context(45)['activity']['kind'], 'rest')
        self.assertIsNone(runtime.context(45)['review_at'])

    def test_quiet_suppresses_actions_but_not_decisions_or_observations(self):
        runtime = self.runtime(simulated=True)
        self.assertEqual(settle(runtime, 0, quiet=True), [])
        self.assertEqual(runtime.context(0)['activity']['kind'], 'simulated_work')
        trace = runtime.drain_trace()
        rejected = [item for item in trace if item['kind'] == 'action_result']
        self.assertEqual(rejected[0]['result'], {'accepted': False, 'reason': 'quiet'})
        runtime.touch({'event': 'tap', 'source': 'replay'}, 1)
        self.assertEqual(settle(runtime, 1, quiet=True), [])
        self.assertEqual(runtime.context(1)['activity']['id'], 'attend-touch')

    def test_restore_holds_work_offline_and_requires_fresh_observations(self):
        runtime = self.runtime(simulated=True)
        settle(runtime, 0)
        runtime.observe(observation('light', .2, 1), 1)
        settle(runtime, 10)
        saved = runtime.persistent(10)
        self.assertEqual(saved['activity']['remaining'], 30)
        director = RecordingDirector()
        restored = self.runtime(director, now=1000, restored=saved, simulated=True)
        settle(restored, 1000)
        self.assertEqual(restored.context(1000)['activity']['remaining'], 30)
        self.assertEqual(director.requests[0]['restored_elapsed_seconds'], 990)
        self.assertEqual(director.requests[0]['observations'], {})
        self.assertEqual(director.requests[0]['results'], [])
        with self.assertRaises(ValueError):
            self.runtime(now=1000, restored=saved, simulated=False)

    def test_single_worker_coalesces_and_discards_interrupted_result(self):
        entered = threading.Event()
        release = threading.Event()
        calls = []

        def delayed(request):
            calls.append(request)
            if len(calls) == 1:
                entered.set()
                release.wait(1)
            return ScriptedDirector().decide(request)

        runtime = self.runtime(RecordingDirector(delayed), simulated=True)
        runtime.step(0, {})
        self.assertTrue(entered.wait(.5))
        runtime.touch({'event': 'contact', 'source': 'replay'}, .1)
        runtime.touch({'event': 'hold', 'source': 'replay'}, .2)
        runtime.touch({'event': 'tap', 'source': 'replay'}, .3)
        runtime.step(.3, {})
        self.assertEqual(len(calls), 1)
        release.set()
        actions = settle(runtime, .3)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[-1]['changes'][0]['gesture'], 'tap')
        self.assertEqual(actions[0]['expression'], 'content')
        self.assertTrue(any(item['kind'] == 'stale' for item in runtime.drain_trace()))

    def test_timeout_never_spawns_a_second_worker_and_new_event_recovers(self):
        entered = threading.Event()
        release = threading.Event()
        director = RecordingDirector()
        calls = []

        def blocked(request):
            calls.append(request)
            if len(calls) == 1:
                entered.set()
                release.wait(1)
            return ScriptedDirector().decide(request)

        director.callback = blocked
        runtime = self.runtime(director, simulated=True)
        runtime.step(0, {})
        self.assertTrue(entered.wait(.5))
        runtime.step(3, {})
        self.assertFalse(runtime.context(3)['available'])
        self.assertIsNone(runtime.context(3)['baseline'])
        runtime.touch({'event': 'tap', 'source': 'replay'}, 3)
        runtime.step(3, {})
        self.assertEqual(len(calls), 1)
        release.set()
        settle(runtime, 3)
        self.assertEqual(len(calls), 2)
        self.assertTrue(runtime.context(3)['available'])

    def test_unavailable_director_retries_only_at_new_opportunity(self):
        director = ScriptedDirector(available=False)
        runtime = self.runtime(director, simulated=True)
        settle(runtime, 0)
        self.assertFalse(runtime.context(0)['available'])
        director.available = True
        settle(runtime, 20)
        self.assertFalse(runtime.context(20)['available'])
        runtime.touch({'event': 'tap', 'source': 'replay'}, 21)
        settle(runtime, 21)
        self.assertTrue(runtime.context(21)['available'])

    def test_invalid_decisions_are_rejected_without_body_work(self):
        def invalid(request):
            return {'operation': 'start', 'activity': {'id': 'bad', 'goal': 'bad', 'kind': 'simulated_work',
                                                     'duration': 20}, 'summary': 'Invalid in production.'}
        runtime = self.runtime(RecordingDirector(invalid))
        self.assertEqual(settle(runtime, 0), [])
        self.assertFalse(runtime.context(0)['available'])
        self.assertIsNone(runtime.context(0)['activity'])
        self.assertIn('isolated', runtime.context(0)['last_error'])

    def test_persistence_is_bounded_and_copied(self):
        runtime = self.runtime(simulated=True)
        settle(runtime, 0)
        for now in range(1, 30):
            runtime.touch({'event': 'tap', 'source': 'replay'}, now)
            settle(runtime, now)
        data = runtime.persistent(30)
        self.assertLessEqual(len(data['episodes']), 12)
        data['activity']['goal'] = 'Edited copy'
        self.assertNotEqual(data['activity']['goal'], runtime.context(30)['activity']['goal'])
        data['review_remaining'] = float('nan')
        with self.assertRaises(ValueError):
            validate_persistent(data)

    def test_declined_expression_result_is_inspectable_and_not_a_new_turn(self):
        director = RecordingDirector()
        runtime = self.runtime(director, simulated=True)
        action = settle(runtime, 0)[0]
        runtime.action_result(action['id'], {'accepted': False, 'reason': 'physical reflex busy'}, 0)
        settle(runtime, 1)
        self.assertEqual(len(director.requests), 1)
        runtime.touch({'event': 'tap', 'source': 'replay'}, 2)
        settle(runtime, 2)
        self.assertEqual(director.requests[-1]['results'][0]['reason'], 'physical reflex busy')

    def test_result_facts_survive_a_superseded_request(self):
        entered = threading.Event()
        release = threading.Event()
        calls = []

        def callback(request):
            calls.append(request)
            if len(calls) == 2:
                entered.set()
                release.wait(1)
            return ScriptedDirector().decide(request)

        runtime = self.runtime(RecordingDirector(callback), simulated=True)
        action = settle(runtime, 0)[0]
        runtime.action_result(action['id'], {'accepted': True}, 0)
        runtime.touch({'event': 'tap', 'source': 'replay'}, 1)
        runtime.step(1, {})
        self.assertTrue(entered.wait(.5))
        runtime.touch({'event': 'hold', 'source': 'replay'}, 1.1)
        release.set()
        settle(runtime, 1.1)
        self.assertEqual(calls[1]['results'][0]['id'], action['id'])
        self.assertEqual(calls[2]['results'][0]['id'], action['id'])

    def test_restored_review_deadline_is_retained_without_offline_replay(self):
        runtime = self.runtime(now=0)
        settle(runtime, 0)
        saved = runtime.persistent(10)
        restored = self.runtime(now=1000, restored=saved)
        settle(restored, 1000)
        self.assertEqual(restored.context(1000)['review_at'], 1035)
        settle(restored, 1035)
        self.assertEqual(restored.context(1035)['activity']['kind'], 'rest')

    def test_unknown_source_wake_preserves_interruption_review(self):
        runtime = self.runtime(simulated=True, perception_config={'light': {'stale_seconds': 1}})
        settle(runtime, 0)
        runtime.touch({'event': 'tap', 'source': 'replay'}, 1)
        settle(runtime, 1)
        runtime.observe(observation('light', .3, 1.1), 1.1)
        settle(runtime, 1.1)
        settle(runtime, 2.2)
        self.assertEqual(runtime.context(2.2)['review_at'], 4)
        settle(runtime, 4)
        self.assertEqual(runtime.context(4)['activity']['kind'], 'simulated_work')
        self.assertIsNone(runtime.context(4)['suspended'])

    def test_body_snapshot_recovers_missed_release_without_inventing_gesture(self):
        director = RecordingDirector()
        runtime = self.runtime(director, simulated=True)
        settle(runtime, 0)
        runtime.touch({'event': 'contact', 'source': 'replay'}, 1)
        settle(runtime, 1)
        self.assertTrue(runtime.touching)
        self.assertEqual(len(director.requests), 1)
        runtime.sync_touch(False, 2)
        settle(runtime, 2)
        change = director.requests[-1]['changes'][0]
        self.assertEqual(change['gesture'], 'release_recovered')
        self.assertTrue(change['recovered'])
        self.assertNotIn('duration', change)
        revision = runtime.revision
        runtime.sync_touch(False, 3)
        self.assertEqual(runtime.revision, revision)
        with self.assertRaises(ValueError):
            runtime.sync_touch(1, 3)

    def test_body_snapshot_contact_invalidates_pending_director(self):
        entered = threading.Event()
        release = threading.Event()

        def callback(request):
            entered.set()
            release.wait(1)
            return ScriptedDirector().decide(request)

        runtime = self.runtime(RecordingDirector(callback), simulated=True)
        runtime.step(0, {})
        self.assertTrue(entered.wait(.5))
        runtime.sync_touch(True, .1)
        release.set()
        self.assertEqual(settle(runtime, .1), [])
        self.assertFalse(runtime.available)
        self.assertTrue(any(item['kind'] == 'stale' for item in runtime.drain_trace()))
        runtime.sync_touch(False, .2)
        settle(runtime, .2)
        self.assertTrue(runtime.available)


if __name__ == '__main__':
    unittest.main()
