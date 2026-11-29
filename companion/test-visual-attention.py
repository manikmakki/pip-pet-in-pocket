#!/usr/bin/env python3
"""Virtual-time visual behavior checks; no camera, model, or character state."""

import json
import math
import unittest

from visual_attention import VisualAttention
from visual_replay import SCENARIOS, ReferenceAttention, attention_metrics, compare_visual_scenario, run_visual_scenario


def target(kind='face', box=(.3, .2, .2, .25), confidence=.95):
    return {'kind': kind, 'box': list(box), 'confidence': confidence}


def frame(at, *targets, available=True):
    return {'at': at, 'available': available, 'targets': list(targets)}


class VisualAttentionTests(unittest.TestCase):
    def test_anonymous_arrival_tracks_motion_with_smoothed_gaze(self):
        policy = VisualAttention()
        first = policy.update(frame(0, target()), 0)
        moved = policy.update(frame(.1, target(box=(.4, .2, .2, .25))), .1)
        self.assertTrue(first['active'])
        self.assertEqual('face', first['kind'])
        self.assertEqual(first['track_id'], moved['track_id'])
        self.assertLess(first['gaze'][0], moved['gaze'][0])
        self.assertLess(moved['gaze'][0], 0.)  # Raw center has already reached zero.
        self.assertTrue(all(-1 <= v <= 1 for v in moved['gaze']))
        self.assertEqual({'active', 'at', 'state', 'track_id', 'kind', 'gaze',
                          'expression', 'tilt', 'hold_seconds'}, set(moved))

    def test_geometric_ids_survive_detection_reordering_and_brief_occlusion(self):
        policy = VisualAttention()
        a, b = target(box=(.1, .2, .15, .2)), target(box=(.7, .2, .15, .2))
        policy.update(frame(0, a, b), 0)
        before = {t['id']: t['raw_box'] for t in policy.snapshot(0)['targets']}
        policy.update(frame(.2, b, a), .2)
        self.assertEqual(before, {t['id']: t['raw_box'] for t in policy.snapshot(.2)['targets']})
        selected = policy.update(frame(.3), .3)
        self.assertEqual('occluded', selected['state'])
        self.assertEqual(1, selected['track_id'])
        reacquired = policy.update(frame(.5, a, b), .5)
        self.assertEqual(1, reacquired['track_id'])

    def test_shared_desk_habituates_and_return_glances_are_bounded(self):
        policy = VisualAttention()
        commands = [policy.update(frame(i / 10, target()), i / 10) for i in range(200)]
        self.assertIn('avert', {c['state'] for c in commands})
        self.assertIn('return_glance', {c['state'] for c in commands})
        self.assertIn('idle', {c['state'] for c in commands})
        attending = sum(c['kind'] == 'face' for c in commands)
        self.assertLess(attending / len(commands), .45)
        self.assertTrue(policy.snapshot(19.9)['available'])
        self.assertEqual(1, len(policy.snapshot(19.9)['targets']))

    def test_stationary_hand_keeps_focus_until_contact_or_detection_loss(self):
        policy = VisualAttention()
        commands = [policy.update(frame(i / 10, target('hand')), i / 10)
                    for i in range(600)]
        self.assertTrue(all(c['kind'] == 'hand' and c['active'] for c in commands))
        self.assertNotIn('avert', {c['state'] for c in commands})
        self.assertNotIn('return_glance', {c['state'] for c in commands})
        self.assertEqual({1}, {c['track_id'] for c in commands})
        self.assertEqual({'curious'}, {c['expression'] for c in commands})
        self.assertEqual({0.}, {c['tilt'] for c in commands})
        self.assertFalse(policy.update(frame(60.), 60.)['active'])

    def test_face_look_settles_before_disengaging_and_return_glance_lingers(self):
        policy=VisualAttention();commands=[]
        for i in range(70):
            now=i/10
            commands.append(policy.update(frame(now,target()),now) if i%5==0 else policy.tick(now))
        self.assertTrue(all(c['kind']=='face' and c['state']=='attend' for c in commands[:25]))
        self.assertTrue(any(c['state']=='avert' for c in commands[26:35]))
        returning=[i/10 for i,c in enumerate(commands) if c['state']=='return_glance']
        self.assertGreaterEqual(max(returning)-min(returning),1.)
        self.assertTrue(any(not c['active'] for c in commands))

    def test_longer_face_look_still_yields_immediately_to_hand_and_touch(self):
        policy=VisualAttention()
        for i in range(25):policy.update(frame(i/10,target()),i/10)
        hand=policy.update(frame(2.45,target(),target('hand',(.6,.4,.15,.2))),2.45)
        self.assertTrue(hand['active'])
        self.assertEqual('hand',hand['kind'])
        self.assertFalse(policy.tick(2.5,touching=True)['active'])

    def test_touch_ends_reach_without_immediately_refollowing_same_visible_hand(self):
        policy = VisualAttention();hand = target('hand')
        self.assertEqual('hand', policy.update(frame(0, hand), 0)['kind'])
        self.assertFalse(policy.tick(.1, touching=True)['active'])
        self.assertNotEqual('hand', policy.update(frame(.2, hand), .2)['kind'])
        self.assertNotEqual('hand', policy.update(frame(.4, hand), .4)['kind'])
        policy.update(frame(.6), .6)
        self.assertEqual('hand', policy.update(frame(.8, hand), .8)['kind'])

    def test_selected_hand_is_not_preempted_by_faces_or_other_hands(self):
        policy = VisualAttention();hand = target('hand', (.1,.3,.15,.2))
        selected = policy.update(frame(0, hand), 0)['track_id']
        for i in range(1,100):
            output = policy.update(frame(i/10, hand, target(box=(.5,.1,.4,.4)),
                target('hand', (.7,.5,.2,.25))), i/10)
            self.assertEqual(selected, output['track_id'])
            self.assertEqual('hand', output['kind'])

    def test_two_hz_detection_and_faster_ticks_do_not_reset_dwell(self):
        policy = VisualAttention()
        commands = []
        for i in range(200):
            now = i / 10
            if i % 5 == 0:
                output = policy.update(frame(now, target('hand')), now)
            else:
                output = policy.tick(now)
            commands.append(output)
        self.assertTrue(all(c['active'] and c['kind'] == 'hand' for c in commands))
        self.assertNotIn('occluded', {c['state'] for c in commands})
        self.assertNotIn('unavailable', {c['state'] for c in commands})

    def test_processing_latency_does_not_turn_confirmed_presence_into_idle_darts(self):
        policy = VisualAttention()
        commands = []
        # Captures arrive every 500 ms, with 350 ms of local inference latency.
        # A target confirmed in the latest frame remains present between results.
        for i in range(13):
            now = .35 + i / 10
            command = (policy.update(frame(i / 10, target()), now)
                       if i % 5 == 0 else policy.tick(now))
            commands.append(command)
        self.assertTrue(all(c['active'] and c['state'] == 'attend' for c in commands))
        self.assertEqual({1}, {c['track_id'] for c in commands})
        # Holding a confirmed observation still stops at the stale-frame bound.
        self.assertEqual('unavailable', policy.tick(2.1)['state'])

    def test_empty_detection_is_available_absence_and_then_releases_gaze(self):
        policy = VisualAttention()
        policy.update(frame(0, target()), 0)
        held = policy.update(frame(.2), .2)
        self.assertEqual('occluded', held['state'])
        self.assertTrue(policy.snapshot(.2)['available'])
        for i in range(3, 12):
            output = policy.update(frame(i / 10), i / 10)
        self.assertEqual('idle', output['state'])
        self.assertFalse(output['active'])
        self.assertTrue(policy.snapshot(1.1)['available'])

    def test_face_hand_approach_occlusion_contact_face_sequence(self):
        policy = VisualAttention()
        face = target(box=(.2, .15, .2, .25))
        first = policy.update(frame(0, face), 0)
        reached = policy.update(frame(.2, face, target('hand', (.55, .5, .12, .15))), .2)
        self.assertEqual('hand', reached['kind'])
        growth = policy.update(frame(.4, face, target('hand', (.52, .45, .2, .25))), .4)
        self.assertEqual('anticipate', growth['state'])
        # Hand following keeps one expression while its approach cue changes.
        self.assertEqual(reached['expression'], growth['expression'])
        self.assertEqual(reached['tilt'], growth['tilt'])
        lost = policy.update(frame(.7, face), .7)
        self.assertEqual('idle', lost['state'])
        physical = policy.update(frame(.8, face), .8, touching=True)
        self.assertFalse(physical['active'])
        self.assertEqual('suppressed', physical['state'])
        released = policy.update(frame(1., face), 1.)
        self.assertEqual('face', released['kind'])
        self.assertEqual(first['track_id'], released['track_id'])

    def test_aborted_reach_recedes_then_reacquires_face_without_interaction(self):
        policy = VisualAttention()
        face = target()
        first = policy.update(frame(0, face), 0)
        policy.update(frame(.2, face, target('hand', (.55, .4, .2, .25))), .2)
        retreat = policy.update(frame(.4, face, target('hand', (.57, .42, .13, .16))), .4)
        self.assertEqual('retreat', retreat['state'])
        policy.update(frame(.7, face), .7)
        self.assertFalse(policy.update(frame(1.1, face), 1.1)['active'])
        back = policy.update(frame(1.8, face), 1.8)
        self.assertEqual('attend', back['state'])
        self.assertEqual(first['track_id'], back['track_id'])
        # The entire output vocabulary is declarative visual attention.
        self.assertNotIn('touch', json.dumps(back))
        self.assertNotIn('voice', json.dumps(back))

    def test_new_hand_can_interrupt_a_gaze_break_but_stationary_face_cannot(self):
        policy = VisualAttention()
        face = target()
        for i in range(30):
            output = policy.update(frame(i / 10, face), i / 10)
            if output['state'] == 'avert':
                break
        self.assertEqual('avert', output['state'])
        # A new hand is interesting; growth supplies the stronger approach cue.
        now = i / 10 + .1
        policy.update(frame(now, face, target('hand', (.6, .5, .1, .15))), now)
        approach = policy.update(frame(now+.2, face, target('hand', (.55, .4, .2, .25))), now+.2)
        self.assertEqual('anticipate', approach['state'])
        self.assertEqual('hand', approach['kind'])

    def test_stale_failure_disable_and_background_release_attention(self):
        for controls in ({'enabled': False}, {'foreground': False}, {'session': True}, {'touching': True}):
            policy = VisualAttention()
            policy.update(frame(0, target()), 0)
            output = policy.tick(.1, **controls)
            self.assertFalse(output['active'])
            self.assertEqual('suppressed', output['state'])
            if 'enabled' in controls or 'foreground' in controls:
                self.assertEqual([], policy.snapshot(.1)['targets'])
        policy = VisualAttention()
        policy.update(frame(0, target()), 0)
        self.assertEqual('unavailable', policy.tick(1.1)['state'])
        self.assertEqual([], policy.snapshot(1.1)['targets'])
        policy.update(frame(1.2, target()), 1.2)
        failure = policy.update(frame(1.3, available=False), 1.3)
        self.assertEqual('unavailable', failure['state'])
        self.assertFalse(policy.tick(1.4)['active'])
        self.assertEqual([], policy.snapshot(1.4)['targets'])

    def test_late_frames_cannot_restore_old_attention(self):
        policy = VisualAttention()
        policy.update(frame(1., target()), 1.)
        identifier = policy.snapshot(1.)['selected']
        policy.update(frame(.9, target(box=(.8, .1, .1, .2))), 1.1)
        self.assertEqual(identifier, policy.snapshot(1.1)['selected'])
        self.assertIn('Out-of-order', policy.last_error)
        policy.update(frame(3., target()), 1.2)
        self.assertIn('future', policy.last_error)
        self.assertEqual('unavailable', policy.update(frame(1., target()), 2.1)['state'])
        # New IDs after a stale/failure boundary cannot impersonate an old track.
        new = policy.update(frame(2.2, target()), 2.2)
        self.assertNotEqual(identifier, new['track_id'])

    def test_malformed_values_are_rejected_and_state_is_bounded(self):
        policy = VisualAttention()
        for i, box in enumerate(((math.nan, 0, .1, .1), (-.1, 0, .1, .1),
                                 (.9, .9, .5, .5), (0, 0, 0, .1))):
            output = policy.update(frame(i / 10, target(box=box)), i / 10)
            self.assertFalse(output['active'])
        policy.update(frame(.5, target(confidence=.1)), .5)
        self.assertEqual([], policy.snapshot(.5)['targets'])
        detections = [target(box=(i / 30, .2, .02, .1)) for i in range(20)]
        policy.update(frame(.6, *detections), .6)
        self.assertLessEqual(len(policy.snapshot(.6)['targets']), policy.MAX_TRACKS)
        snap = policy.snapshot(.6)
        snap['targets'].clear()
        self.assertTrue(policy.snapshot(.6)['targets'])
        with self.assertRaises(ValueError):
            policy.tick(.5)

    def test_identical_virtual_time_replays_are_deterministic(self):
        def run():
            policy = VisualAttention()
            result = []
            for i in range(80):
                targets = [target()]
                if 10 <= i < 22:
                    width = .1 + (i - 10) * .008
                    targets.append(target('hand', (.6 - width / 2, .5, width, width)))
                result.append(policy.update(frame(i / 10, *targets), i / 10,
                                            touching=20 <= i < 24))
            return json.dumps(result, sort_keys=True, allow_nan=False)
        self.assertEqual(run(), run())

    def test_visual_replay_fixtures_pass_and_are_deterministic(self):
        for path in sorted(SCENARIOS.glob('*.json')):
            with self.subTest(scenario=path.name):
                result = run_visual_scenario(path)
                self.assertTrue(result['passed'], result['checks'])
                self.assertTrue(result['simulated'])
                self.assertEqual(result, run_visual_scenario(path))
                self.assertTrue(all(record['kind'] == 'visual_attention' for record in result['trace']))

    def test_existing_replay_entry_point_accepts_visual_fixture(self):
        from replay import run_scenario
        result = run_scenario('visual/approach-touch')
        self.assertTrue(result['passed'], result['checks'])

    def test_comparison_distinguishes_face_fixation_and_disengagement(self):
        result=compare_visual_scenario('shared-desk');m=result['policies']
        self.assertTrue(result['production_checks_passed'])
        self.assertEqual(0.,m['baseline']['visual_owned_percent'])
        self.assertEqual(20.,m['tracking']['face_owned_seconds'])
        self.assertEqual(20.,m['tracking']['longest_face_fixation_seconds'])
        self.assertAlmostEqual(.6,m['reactive']['face_owned_seconds'])
        self.assertLess(m['social']['face_owned_seconds'],9.)
        self.assertEqual(m['social'],m['anticipatory'])

    def test_comparison_preserves_continuous_hand_and_contact_boundary(self):
        result=compare_visual_scenario('continuous-hand');m=result['policies']
        self.assertTrue(result['production_checks_passed'])
        self.assertAlmostEqual(4.7,m['anticipatory']['longest_hand_follow_seconds'])
        self.assertEqual(2,m['anticipatory']['hand_episodes'])
        self.assertTrue(all(m[mode]['hand_owned_seconds']==0 for mode in m if mode!='anticipatory'))
        self.assertEqual(result,compare_visual_scenario('continuous-hand'))

    def test_ownership_metrics_weight_time_and_exclude_zero_length_endpoint(self):
        from visual_replay import EPOCH
        trace=[{'at':EPOCH+t,'command':dict(active=active,kind=kind,track_id=1)}
               for t,active,kind in [(0,True,'face'),(.2,False,None),(1.,True,'hand')]]
        result=attention_metrics(trace,1.)
        self.assertEqual(.2,result['face_owned_seconds'])
        self.assertEqual(.8,result['released_seconds'])
        self.assertEqual(0,result['hand_episodes'])
        self.assertEqual(20.,result['visual_owned_percent'])
        self.assertEqual(1.,result['observed_seconds'])
        self.assertEqual(0.,attention_metrics([],1.)['visual_owned_percent'])
        self.assertEqual(0.,attention_metrics([],1.)['observed_seconds'])

    def test_live_reference_reactive_ack_expires_between_camera_frames(self):
        policy=ReferenceAttention('reactive')
        self.assertTrue(policy.update(frame(0,target()),.15)['active'])
        self.assertTrue(policy.tick(.5)['active'])
        self.assertFalse(policy.tick(.76)['active'])
        self.assertFalse(policy.update(frame(.8,target()),.9)['active'])

    def test_live_references_yield_to_controls_staleness_and_interruptions(self):
        for mode in ('baseline','reactive','tracking','social'):
            with self.subTest(mode=mode):
                policy=ReferenceAttention(mode)
                policy.update(frame(0,target()),.1)
                self.assertFalse(policy.tick(.2,touching=True)['active'])
                policy.interrupt()
                self.assertFalse(policy.tick(.3,foreground=False)['active'])
                self.assertFalse(policy.tick(1.1)['active'])
                self.assertIsNone(policy.last_error)
                policy.update(frame(1.2,target()),1.3)
                self.assertFalse(policy.tick(1.4,enabled=False)['active'])

    def test_live_tracking_needs_fresh_observation_after_interrupt(self):
        policy=ReferenceAttention('tracking')
        self.assertTrue(policy.update(frame(0,target()),.1)['active'])
        policy.interrupt()
        self.assertFalse(policy.tick(.2)['active'])
        self.assertTrue(policy.update(frame(.3,target()),.4)['active'])


if __name__ == '__main__':
    unittest.main()
