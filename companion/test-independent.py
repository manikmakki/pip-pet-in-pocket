#!/usr/bin/env python3
"""Local-world causality, pacing, ownership and continuity checks; no device."""
import copy
import json
import math
from pathlib import Path
import unittest
from unittest.mock import patch

from activity import ActivityRuntime, ScriptedDirector, validate_persistent
from continuity import new_state, validate_state
from independent import IndependentActivities
from replay import run_scenario


BODY = dict(ok=True, active=True, visible=True, interaction_revision=0,
            settings=dict(independent_enabled=True, vocal_enabled=False))


def ack(play, packet, now, accepted=True, **fields):
    return play.presented(dict(accepted=accepted, id=packet.get('id'),
        seq=packet.get('seq'), gaze=packet.get('gaze'), **fields), now)


class IndependentTests(unittest.TestCase):
    def test_replays_are_deterministic_and_acceptance_passes(self):
        for path in sorted((Path(__file__).parent/'scenarios/independent').glob('*.json')):
            with self.subTest(scenario=path.stem):
                result = run_scenario(path)
                self.assertTrue(result['passed'], result['checks'])
                self.assertEqual(result, run_scenario(path))
                self.assertTrue(all(r['simulated'] is True for r in result['trace']))

    def test_catches_and_misses_follow_geometry(self):
        result = run_scenario('independent/firefly')
        attempts = [r for r in result['trace'] if r['kind'] == 'attempt']
        for attempt in attempts:
            self.assertEqual(attempt['outcome'] == 'caught', attempt['distance'] <= IndependentActivities.CATCH_RADIUS)
        self.assertLess(result['final']['active_seconds'], 3600*.2)
        starts = [r['at'] for r in result['trace'] if r['kind'] == 'started']
        self.assertTrue(all(b-a >= 90 for a, b in zip(starts, starts[1:])))
        self.assertLessEqual(len(result['final']['history']), 8)
        self.assertTrue(all(item['attempts'] <= 3 for item in result['final']['history']))

    def test_rejected_or_stale_completion_never_counts_or_vocalizes(self):
        for mode in ('rejected', 'expired', 'old_sequence'):
            play = IndependentActivities(4, 0)
            for i in range(700):
                now = i/10
                packet = play.tick(now, BODY)
                if packet['active']:
                    if play.world['pending']:
                        before = dict(play.counts)
                        reply = dict(accepted=mode != 'rejected', id=packet['id'],
                                     seq=packet['seq']-(mode == 'old_sequence'), gaze=packet['gaze'])
                        self.assertIsNone(play.presented(reply, now+(.4 if mode == 'expired' else 0)))
                        self.assertEqual(play.counts['catches'], before['catches'])
                        self.assertEqual(play.counts['misses'], before['misses'])
                        self.assertTrue(play.suspended_at is not None)
                        self.assertFalse(play.world['pending'])
                        break
                    ack(play, packet, now)
            else:
                self.fail('Fixture did not reach an attempted catch')

    def test_suspension_freezes_object_and_resumes_same_pursuit(self):
        play = IndependentActivities(1, 0)
        for i in range(311):
            now=i/10;packet=play.tick(now, BODY)
            if packet['active']:ack(play,packet,now)
        before=copy.deepcopy(play.world)
        body=dict(BODY,touching=True)
        for i in range(311,351):play.tick(i/10,body)
        for key in ('id','x','y','vx','vy','age','phase_age'):
            self.assertEqual(play.world[key],before[key])
        self.assertIsNone(play.world['event'])  # Stale sound is never resumed.
        packet=play.tick(35.1,BODY)
        self.assertTrue(packet['active'])
        self.assertEqual(play.world['id'],before['id'])
        self.assertEqual(play.world['age'],before['age'])
        self.assertEqual(play.counts['resumed'],1)

    def test_quiet_disable_background_terminate_without_offline_work(self):
        for body, quiet in ((BODY,True),(dict(BODY,settings={'independent_enabled':False}),False),
                            (dict(BODY,active=False),False)):
            play=IndependentActivities(1,0)
            for i in range(311):
                packet=play.tick(i/10,BODY)
                if packet['active']:ack(play,packet,i/10)
            self.assertIsNotNone(play.world)
            packet=play.tick(31.1,body,quiet=quiet)
            self.assertFalse(packet['active']);self.assertIsNone(play.world)
            self.assertEqual(play.counts['catches'],0)
            play.tick(3600,body,quiet=quiet)
            self.assertEqual(play.counts['starts'],1)

    def test_interrupted_world_stays_visible_without_actions_or_audio(self):
        for family in IndependentActivities.FAMILIES:
            for blocker in ('touching','visual_active'):
                with self.subTest(family=family,blocker=blocker):
                    play=IndependentActivities(4,0,families=[family]);play.next_start=0
                    first=play.tick(0,BODY);ack(play,first,0)
                    before=copy.deepcopy(play.world);counts=dict(play.counts)
                    for i in range(1,31):
                        packet=play.tick(i/10,dict(BODY,**{blocker:True}))
                        self.assertFalse(packet['active']);self.assertTrue(packet['visible'])
                        self.assertEqual(packet['id'],first['id'])
                        self.assertEqual(packet['position'],first['position'])
                        self.assertEqual(packet['velocity'],[0,0])
                        self.assertIsNone(packet['event']);self.assertFalse(packet['outcome_id'])
                        self.assertIsNone(ack(play,packet,i/10))
                    for key in ('age','phase_age','x','y','vx','vy'):
                        self.assertEqual(play.world[key],before[key])
                    for key in ('attempts','catches','misses','cleared','nudges','bounces'):
                        if key in counts:self.assertEqual(play.counts[key],counts[key])
                    resumed=play.tick(3.1,BODY)
                    self.assertTrue(resumed['active']);self.assertEqual(resumed['id'],first['id'])
                    self.assertEqual(play.world['age'],before['age'])

    def test_paused_visibility_expires_and_yields_to_deliberate_ui(self):
        for fields,session in ((dict(touching=True),False),(dict(visual_active=True),False),
                (dict(settings=dict(independent_enabled=True,open=True)),False),
                (dict(voice_state='listening'),False),(dict(presentation={'mode':'search'}),False),
                (dict(camera={'open':True}),False),({},True)):
            play=IndependentActivities(4,0,families=['ball']);play.next_start=0
            ack(play,play.tick(0,BODY),0)
            packet=play.tick(.1,dict(BODY,**fields),session=session)
            visible=bool(fields.get('touching') or fields.get('visual_active'))
            self.assertEqual(bool(packet.get('visible')),visible)
            packet=play.tick(20.2,dict(BODY,**fields),session=session)
            self.assertFalse(packet.get('visible'));self.assertIsNone(play.world)

    def test_runtime_touch_pauses_visible_world_without_becoming_a_conversation(self):
        runtime=ActivityRuntime(None,0,local_seed=4,local_now=0,local_families=['ball'])
        self.addCleanup(runtime.close);runtime.independent.next_start=0
        first=runtime.local_step(0,BODY);ack(runtime.independent,first,0)
        runtime.touching=True
        packet=runtime.local_step(.1,BODY)
        self.assertTrue(packet['visible']);self.assertFalse(packet['active'])
        self.assertEqual(packet['id'],first['id'])

    def test_missing_body_status_suspends_without_inventing_an_opt_out(self):
        play=IndependentActivities(1,0)
        for i in range(311):
            now=i/10;packet=play.tick(now,BODY)
            if packet['active']:ack(play,packet,now)
        identity=play.world['id']
        self.assertFalse(play.tick(31.1,{})['active'])
        self.assertEqual(play.world['id'],identity)
        self.assertEqual(play.counts['abandoned'],0)
        for i in range(312,328):play.tick(i/10,BODY)
        self.assertEqual(play.world['id'],identity)
        self.assertEqual(play.counts['resumed'],1)

    def test_voice_off_and_unavailable_sensors_do_not_disable_play(self):
        def run(body):
            play=IndependentActivities(1,0)
            for i in range(700):
                packet=play.tick(i/10,body)
                if packet['active']:ack(play,packet,i/10)
            return play.status(trace=True)
        self.assertEqual(run(BODY),run(dict(BODY,passive_visual={'available':False},
            acoustic={'available':False},settings=dict(independent_enabled=True,vocal_enabled=True))))

    def test_local_progress_does_not_call_or_depend_on_director(self):
        runtime=ActivityRuntime(None,0,local_seed=1,local_now=0)
        self.addCleanup(runtime.close)
        with patch.object(ScriptedDirector,'decide',side_effect=AssertionError('Unexpected cognition')):
            for i in range(700):
                now=i/10
                runtime.available=False
                runtime.step(now,{},body_available=False)
                packet=runtime.local_step(now,BODY)
                if packet['active']:ack(runtime.independent,packet,now)
        counts=runtime.independent.counts
        self.assertGreater(counts['catches']+counts['cleared']+counts['nudges'],0)
        self.assertFalse(any(r['kind']=='request' for r in runtime.drain_trace()))

    def test_object_state_never_enters_character_checkpoint_or_learning(self):
        runtime=ActivityRuntime(None,0,local_seed=1,local_now=0)
        self.addCleanup(runtime.close)
        state=new_state(0)
        original=copy.deepcopy(state)
        for i in range(311):
            packet=runtime.independent.tick(i/10,BODY)
            if packet['active']:ack(runtime.independent,packet,i/10)
        self.assertIsNotNone(runtime.independent.world)
        state['attention']=runtime.persistent(31)
        validate_state(state);validate_persistent(state['attention'])
        self.assertIsNone(state['attention']['activity'])
        del state['attention']
        self.assertEqual(state,original)
        self.assertNotIn('firefly',json.dumps(runtime.persistent(31)))

    def test_bounds_and_no_files_or_services(self):
        play=IndependentActivities(19,0)
        with patch('builtins.open',side_effect=AssertionError('Unexpected IO')):
            for i in range(36000):
                now=i/10;packet=play.tick(now,BODY)
                if packet['active']:
                    x,y=packet['position']
                    low,high=play.y_bounds(packet['family'])
                    self.assertTrue(-.87<=x<=.87 and low<=y<=high)
                    self.assertTrue(all(math.isfinite(v) for v in packet['velocity']))
                    ack(play,packet,now)
        self.assertLessEqual(len(play.trace),128)
        self.assertLessEqual(len(play.history),8)
        with self.assertRaises(ValueError):play.tick(0,BODY)

    def test_ball_and_pebbles_use_downward_gaze_while_firefly_stays_above(self):
        for family in IndependentActivities.FAMILIES:
            play=IndependentActivities(4,0,families=[family]);play.next_start=0
            packet=play.tick(0,BODY)
            sign=-1 if family=='firefly' else 1
            self.assertGreater(packet['position'][1]*sign,.6)
            self.assertEqual(packet['gaze'],packet['position'])
            for pebble in packet['objects']:
                self.assertGreater(pebble['position'][1],.6)

    def test_all_families_have_causal_outcomes_and_shared_spacing(self):
        result=run_scenario(dict(name='variety',engine='independent',seed=1,duration=3600))
        starts=[r for r in result['trace'] if r['kind']=='started']
        self.assertEqual({r['activity'] for r in starts},set(IndependentActivities.FAMILIES))
        self.assertTrue(all(a['activity']!=b['activity'] for a,b in zip(starts,starts[1:])))
        self.assertTrue(all(b['at']-a['at']>=90 for a,b in zip(starts,starts[1:])))
        for family in IndependentActivities.FAMILIES:
            records=[r for r in starts if r['activity']==family]
            self.assertTrue(all(b['at']-a['at']>=240 for a,b in zip(records,records[1:])))
        self.assertLess(result['final']['active_seconds'],3600*.2)
        self.assertTrue({'caught','tidied','played'} <= {r['result'] for r in result['final']['history']})
        self.assertGreater(result['final']['counts']['bounces'],0)

    def test_pebble_clear_is_acknowledged_and_preserved_across_interruption(self):
        play=IndependentActivities(4,0,families=['pebbles']);now=0
        for i in range(800):
            now=i/10;packet=play.tick(now,BODY)
            if packet['active']:
                if play.world['pending_action']=='clear':
                    previous=copy.deepcopy(play.world['pebbles'])
                    ack(play,packet,now,accepted=False)
                    self.assertEqual(play.world['pebbles'],previous)
                    self.assertEqual(play.counts['cleared'],0)
                    break
                ack(play,packet,now)
        else:self.fail('No pebble manipulation')
        for i in range(i+1,1200):
            now=i/10;packet=play.tick(now,BODY)
            if packet['active']:ack(play,packet,now)
            if play.counts['cleared']>0 and play.world and play.world['phase']!='tidied':break
        self.assertGreater(play.counts['cleared'],0)
        previous=copy.deepcopy(play.world['pebbles']);identity=play.world['id']
        play.tick(now+.1,dict(BODY,touching=True))
        play.tick(now+1.,dict(BODY,touching=True))
        play.tick(now+1.7,BODY)
        self.assertEqual(play.world['id'],identity)
        self.assertEqual(play.world['pebbles'],previous)

    def test_ball_moves_only_after_an_accepted_nudge_and_never_claims_a_catch(self):
        play=IndependentActivities(3,0,families=['ball'])
        for i in range(800):
            now=i/10;packet=play.tick(now,BODY)
            if packet['active']:
                if play.world['pending_action']=='nudge':
                    self.assertEqual(play.world['vx'],0)
                    self.assertEqual(play.counts['nudges'],0)
                    ack(play,packet,now)
                    self.assertGreater(abs(play.world['vx']),.4)
                    self.assertEqual(play.counts['nudges'],1)
                    before=play.world['x'];play.tick(now+.1,BODY)
                    self.assertNotEqual(play.world['x'],before)
                    self.assertEqual(play.counts['catches'],0)
                    break
                ack(play,packet,now)
        else:self.fail('No ball nudge')

    def test_audio_proposals_match_presented_event_and_never_repeat(self):
        play=IndependentActivities(1,0)
        offered=[]
        for i in range(36000):
            now=i/10;packet=play.tick(now,BODY)
            if packet['active']:
                event=ack(play,packet,now)
                if event:
                    self.assertEqual(packet['event']['id'],event['event_id'])
                    self.assertEqual(packet['event']['call'],event['call'])
                    self.assertNotIn(event['event_id'],offered);offered.append(event['event_id'])
                    self.assertIsNone(ack(play,packet,now))
        self.assertGreater(len(offered),5)

    def test_unacknowledged_action_cannot_be_committed_after_lifetime(self):
        for family in ('firefly','pebbles','ball'):
            play=IndependentActivities(1,0,families=[family])
            for i in range(900):
                now=i/10;packet=play.tick(now,BODY)
                if packet['active']:
                    if play.world['pending']:
                        play.world['lifetime']=play.world['age']+.01
                        before=dict(play.counts)
                        for j in range(1,21):
                            packet=play.tick(now+j/10,BODY)
                            if packet['active'] and play.world and play.world['phase'] in ('settled','escaped'):
                                ack(play,packet,now+j/10)
                        for key in ('catches','cleared','nudges'):
                            self.assertEqual(play.counts[key],before[key])
                        break
                    ack(play,packet,now)
            else:self.fail('No pending action for '+family)


if __name__=='__main__':unittest.main()
