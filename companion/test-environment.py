#!/usr/bin/env python3
"""Clock-controlled room, handling, and recovery scenarios; no physical device."""
import json
import unittest
from unittest.mock import Mock
from environment import Baseline, Environment, policy_values
from mind import environmental_reaction


def reading(kind,value,at,**fields):
    return dict(source='fp4.light' if kind=='light' else 'fp4.accelerometer',kind=kind,
        value=value,at=at,confidence=.9,simulated=True,**fields)


class Episodes(unittest.TestCase):
    def setUp(self):
        self.env=Environment();self.env.controls(100,True,False,False);self.t=100
        self.advance(35);self.env.take_reactions()
    def sample(self,light=.6,x=0,y=1,peak=0,jerk=0,own=False):
        self.env.observe(reading('light',light,self.t,delivery='on_change'),self.t)
        self.env.observe(reading('motion',{'x':x,'y':y,'strength':min(1,peak)},self.t,
            features={'peak':peak,'jerk':jerk,'self_haptic':own}),self.t)
        self.env.tick(self.t)
    def advance(self,seconds,**values):
        for _ in range(round(seconds/.2)):
            self.t=round(self.t+.2,6);self.sample(**values)
    def pickup(self,**values):self.advance(1.4,peak=.4,jerk=2,**values)
    def test_quiet_learning_and_unchanged_room_make_no_episodes(self):
        self.advance(600)
        self.assertEqual(self.env.episodes,{})
        self.assertTrue(all(s.ready for s in self.env.stats.values()))
        self.assertEqual(self.env.context()['baselines']['light']['window_seconds'],300)
    def test_brief_cover_is_quiet_but_sustained_darkness_acknowledges_once(self):
        self.advance(3,light=.05);self.advance(3)
        self.assertEqual(self.env.episodes,{})
        self.advance(9,light=.05)
        episodes=list(self.env.episodes.values());self.assertEqual(len(episodes),1)
        self.assertEqual(episodes[0]['kind'],'darkened')
        self.assertTrue(self.env.claim(episodes[0]['id'],self.t,'local'))
        self.assertFalse(self.env.claim(episodes[0]['id'],self.t,'director'))
    def test_flickering_light_is_not_a_series_of_rooms_to_announce(self):
        for i in range(24):self.advance(3,light=.05 if i%2 else .8)
        self.assertEqual(self.env.episodes,{})
    def test_reversing_persistent_light_groups_until_a_stable_situation(self):
        self.advance(9,light=.05);self.advance(9,light=.8);self.advance(9,light=.05)
        self.assertEqual(len(self.env.episodes),1)
        self.assertEqual(next(iter(self.env.episodes.values()))['phase'],'fluctuating')
        self.advance(35,light=.05);self.advance(9,light=.8)
        self.assertEqual(len(self.env.episodes),2)
    def test_slow_drift_is_absorbed_without_chatter(self):
        for i in range(1200):
            self.t=round(self.t+.2,6);self.sample(light=.6-i*.00015)
        self.assertEqual(self.env.episodes,{})
    def test_many_short_nudges_never_start_a_movement_episode(self):
        for i in range(40):
            self.advance(.2,peak=.18,jerk=5);self.advance(3.8)
        self.assertEqual(self.env.episodes,{})
    def test_isolated_larger_bumps_need_sustained_evidence(self):
        for _ in range(8):self.advance(.2,peak=.4,jerk=4);self.advance(2)
        self.assertEqual(self.env.episodes,{})
    def test_clear_jolt_is_a_valid_immediate_opportunity(self):
        self.advance(.2,peak=1.1,jerk=8)
        self.assertEqual(len(self.env.episodes),1)
        self.assertIn('jolt',self.env.take_reactions()[0]['text'])

    def test_validated_motion_gets_one_surprise_and_settling_stays_silent(self):
        self.pickup()
        body=Mock();body.request.return_value={'ok':True,'accepted':True}
        voice=Mock();voice.request.return_value={'ok':True,'accepted':True}
        for reaction in self.env.take_reactions():
            environmental_reaction(self.env,reaction,body,voice,self.t,20,True)
        self.assertEqual(voice.request.call_count,1)
        self.assertEqual(json.loads(voice.request.call_args.args[0])['call'],'surprise')
        self.advance(10,peak=.3,jerk=2);self.advance(22)
        for reaction in self.env.take_reactions():
            environmental_reaction(self.env,reaction,body,voice,self.t,52,True)
        self.assertEqual(voice.request.call_count,1)

    def test_own_haptic_motion_does_not_select_surprise(self):
        self.advance(3,peak=1.1,jerk=8,own=True)
        self.assertEqual(self.env.take_reactions(),[])
        self.advance(1.4,x=.5,y=.7,peak=1.1,own=True)
        body=Mock();body.request.return_value={'accepted':True}
        voice=Mock()
        for reaction in self.env.take_reactions():
            environmental_reaction(self.env,reaction,body,voice,self.t,20,True)
        voice.request.assert_not_called()
    def test_house_tour_is_one_movement_episode_and_no_light_speech(self):
        self.pickup(y=.7)
        for i in range(8):
            self.advance(7,peak=.3,jerk=2,y=.7,light=.05 if i%2 else .85)
            self.advance(6,y=.7,light=.05 if i%2 else .85)
        self.assertTrue(self.env.motion_active)
        self.assertEqual(len(self.env.episodes),1)
        episode=next(iter(self.env.episodes.values()));self.assertEqual(episode['phase'],'carrying')
        self.advance(22,y=.7,light=.05)
        self.assertFalse(self.env.motion_active);self.assertEqual(episode['phase'],'settled')
        self.advance(15,y=.7,light=.05)
        self.assertEqual(len(self.env.episodes),1)  # No queued arrival remark.
        self.advance(9,y=.7,light=.8)
        self.assertEqual(list(self.env.episodes.values())[-1]['kind'],'brightened')
    def test_settling_rearms_for_a_later_genuine_pickup(self):
        self.pickup();self.advance(12)
        self.assertTrue(self.env.motion_active)
        self.advance(10);self.assertFalse(self.env.motion_active)
        self.pickup();self.assertEqual(len(self.env.episodes),2)
    def test_charger_context_does_not_reduce_movement_evidence(self):
        self.env.set_power(False,self.t);self.assertEqual(self.env.episodes,{})
        self.advance(2,peak=.1,jerk=2);self.assertEqual(self.env.episodes,{})
        self.pickup();self.assertEqual(next(iter(self.env.episodes.values()))['kind'],'pickup')
    def test_unknown_charger_does_not_prevent_pickup(self):
        self.env.set_power(None,self.t);self.pickup()
        self.assertEqual(next(iter(self.env.episodes.values()))['kind'],'movement')
    def test_haptic_peaks_ignored_but_real_orientation_change_survives(self):
        self.advance(3,peak=.7,jerk=4,own=True);self.assertEqual(self.env.episodes,{})
        self.advance(1.4,x=.5,y=.7,peak=.7,own=True)
        self.assertEqual(len(self.env.episodes),1)
    def test_modest_orientation_change_cannot_be_promoted_to_speech(self):
        self.advance(1.4,x=.28,y=.95)
        episode=next(iter(self.env.episodes.values()))
        self.assertFalse(episode['speech_eligible']);self.assertEqual(episode['delivery'],'silent')
        self.assertFalse(self.env.claim(episode['id'],self.t,'director'))
    def test_quiet_conversation_and_background_never_queue_remarks(self):
        for foreground,blocked,quiet in ((True,True,False),(True,False,True),(False,False,False)):
            self.env.controls(self.t,foreground,blocked,quiet)
            self.advance(9,light=.05)
            episode=list(self.env.episodes.values())[-1];self.assertTrue(episode['acknowledged'])
            self.env.controls(self.t,True,False,False)
            self.assertFalse(self.env.claim(episode['id'],self.t,'director'))
            self.advance(35,light=.05);self.advance(9,light=.8)
    def test_expiry_rejects_late_model_speech(self):
        self.pickup();episode=list(self.env.episodes.values())[-1];self.advance(9)
        self.assertFalse(self.env.claim(episode['id'],self.t,'director'))
    def test_restart_revalidates_with_new_pose_and_no_offline_events(self):
        self.pickup();saved=self.env.persistent();self.assertNotIn('episodes',saved)
        self.assertNotIn('text',json.dumps(saved));self.env=Environment(saved)
        self.env.controls(self.t,True,False,False)
        self.advance(12,light=.05,x=.5,y=.7)
        self.assertEqual(self.env.episodes,{})
        self.assertTrue(all(s.ready for s in self.env.stats.values()))
    def test_disconnect_reconnect_establishes_baseline(self):
        self.env.observe(reading('light',None,self.t+.1,connected=False),self.t+.1)
        self.advance(12,light=.05)
        self.assertTrue(self.env.stats['light'].ready);self.assertEqual(self.env.episodes,{})
    def test_change_only_health_is_distinct_from_disconnection(self):
        for _ in range(10):self.t+=2;self.sample()
        self.assertIn('fp4.light',self.env.sources)
        self.env.tick(self.t+6);self.assertNotIn('fp4.light',self.env.sources)
    def test_startup_requires_quiet_coverage_not_just_elapsed_time(self):
        self.env=Environment();self.env.controls(self.t,True,False,False)
        self.advance(60,peak=.4,jerk=2)
        self.assertFalse(self.env.stats['motion'].ready);self.assertEqual(self.env.episodes,{})
        self.advance(35)
        self.assertTrue(self.env.stats['motion'].ready);self.assertEqual(self.env.episodes,{})
    def test_five_minute_statistics_bound_history_and_reject_outliers(self):
        baseline=Baseline()
        for i in range(601):baseline.add(.5+(i%3)*.001,i)
        self.assertLessEqual(len(baseline.samples),301);self.assertTrue(baseline.ready)
        baseline.add(1,602);self.assertLess(baseline.center,.51)
        baseline.add(.7,1000);self.assertEqual(len(baseline.samples),1)
    def test_replay_is_deterministic(self):
        def replay():
            self.setUp();self.pickup();self.advance(15,light=.05,peak=.3);self.advance(22,light=.05)
            return self.env.context(),list(self.env.trace),self.env.persistent()
        self.assertEqual(replay(),replay())
    def test_invalid_measurements_and_policy_are_rejected(self):
        for value in (float('nan'),2,True):
            with self.assertRaises(ValueError):self.env.observe(reading('light',value,self.t+.1),self.t+.1)
        for policy in ({'version':1,'motion_peak_g':0},{'version':1,'extra':1},{'version':1,'light_change':True}):
            with self.assertRaises(ValueError):policy_values(policy)
        self.assertEqual(self.env.episodes,{})
    def test_malformed_retained_statistics_are_validation_errors(self):
        for baselines in (None,[],{'light':None},{'light':{'center':True,'noise':0}}, {'unknown':{}}):
            with self.assertRaises(ValueError):Environment({'version':1,'counter':0,'baselines':baselines})
    def test_correlated_changes_share_one_acknowledgment(self):
        self.advance(8.4,light=.05);self.advance(.2,light=.05,peak=1.1)
        episodes=list(self.env.episodes.values());self.assertEqual(len(episodes),2)
        self.assertTrue(self.env.claim(episodes[0]['id'],self.t,'local'))
        self.assertFalse(self.env.claim(episodes[1]['id'],self.t,'director'))


if __name__=='__main__':unittest.main(verbosity=2)
