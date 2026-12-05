#!/usr/bin/env python3
"""Isolated developmental contracts and comparisons; no production state."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from continuity import Character, Store, new_state, load_profile, validate_state
from development import Development, neutral
from independent_replay import run_independent_scenario

PROFILE=load_profile(Path(__file__).with_name('personality.json'))
TRAITS=PROFILE['traits']

class DevelopmentTests(unittest.TestCase):
    def learner(self,**kw):return Development(neutral(),TRAITS,**kw)
    def bout(self,d,i,**fields):
        return d.bout(dict(id=str(i),family='firefly',accepted_actions=1,ending='natural',fit=.6,**fields))

    def test_eligibility_duplicates_and_bounds(self):
        d=self.learner()
        for fields in [dict(ending='interrupted'),dict(accepted_actions=0),dict(fit=float('nan'))]:
            e=dict(id='bad',family='ball',fit=.5,accepted_actions=1,ending='natural');e.update(fields)
            self.assertFalse(d.bout(e))
        self.assertFalse(self.bout(d,0,simulated=True))
        self.assertTrue(self.bout(d,1));before=copy.deepcopy(d.state)
        self.assertFalse(self.bout(d,1));self.assertEqual(d.state,before)
        for i in range(2,10002):self.bout(d,i)
        self.assertEqual(d.state,validate_state(dict(new_state(100),development=d.state))['development'])
        self.assertLessEqual(len(d.state['seen']),64)
        self.assertLessEqual(len(d.state['updates']),16)
        self.assertTrue(all(.85<=v<=1.15 for v in d.weights().values()))
        self.assertGreater(d.weights()['firefly'],1)

    def test_affinity_target_is_fit_not_success_count(self):
        a,b=self.learner(),self.learner()
        for i in range(20):
            self.bout(a,i)
            b.bout(dict(id=str(i),family='firefly',accepted_actions=30,ending='natural',fit=.6))
        self.assertEqual(a.state,b.state)

    def test_social_context_sources_and_no_intrinsic_effect(self):
        d=self.learner();weights=d.weights();balance=list(d.inclinations)
        for i in range(200):
            d.touch(dict(event_id=str(i),source='qt-touch',event='stroke',duration=1))
        self.assertLess(d.durations()['stroke'],3.1)
        self.assertEqual(d.durations()['hold'],3.5)
        self.assertEqual(d.weights(),weights);self.assertEqual(d.inclinations,balance)
        before=copy.deepcopy(d.state)
        for source in ('control','model','simulation'):
            self.assertFalse(d.touch(dict(event_id=source,source=source,event='stroke',duration=4)))
        self.assertEqual(before,d.state)

    def test_migration_recovery_preserves_identity_and_preferences(self):
        old=new_state(100);old.pop('development');old['preferences']['stroke']=10
        for value in [None,dict(version=99),dict(neutral(),balance=[float('nan')]*3)]:
            state=copy.deepcopy(old)
            if value is not None:state['development']=value
            restored=validate_state(state)
            self.assertEqual(restored['id'],old['id']);self.assertEqual(restored['preferences'],old['preferences'])
            self.assertEqual(restored['development'],neutral())

    def test_checkpoint_repeated_saves_restart_and_offline_neutrality(self):
        with tempfile.TemporaryDirectory() as directory:
            store=Store(directory);c=Character(PROFILE,new_state(100),100)
            for i in range(10):
                self.bout(c.development,i);store.save(c.state)
            restored=Character(PROFILE,store.load(100+365*86400),100+365*86400)
            self.assertEqual(restored.state['development'],c.state['development'])
            self.assertEqual(restored.development.inclinations,c.development.inclinations)
            self.assertEqual(restored.state['id'],c.state['id'])
            store.save(restored.state);store.path.write_text('{broken')
            self.assertEqual(store.load(200)['development'],c.state['development'])

    def test_history_changes_actual_selection_with_exploration(self):
        from independent import IndependentActivities
        a,b=self.learner(),self.learner()
        for i in range(150):
            for d,fit in ((a,1.),(b,0.)):
                d.bout(dict(id=str(i),family='firefly',accepted_actions=1,ending='natural',fit=fit))
        counts=[]
        for d in (a,b):
            play=IndependentActivities(43,0);play.development=d
            choices=[play._select(1000) for _ in range(10000)]
            counts.append(choices.count('firefly'))
            self.assertEqual(set(choices),{'firefly','pebbles','ball'})
        self.assertGreater(counts[0]-counts[1],100)

    def test_learning_off_and_reset_isolation(self):
        d=self.learner(enabled=False);before=copy.deepcopy(d.state)
        self.assertFalse(self.bout(d,1));self.assertEqual(before,d.state)
        with self.assertRaises(ValueError):d.reset()
        d=self.learner(isolated=True);self.bout(d,1,simulated=True);d.reset()
        self.assertEqual(d.state,neutral())

    def test_real_controller_replay_determinism_and_no_human_development(self):
        spec=dict(name='development',duration=3600,seed=43,development=True)
        a=run_independent_scenario(spec);b=run_independent_scenario(spec)
        self.assertEqual(a,b)
        dev=a['final']['development']
        self.assertGreater(sum(v['evidence'] for v in dev['state']['activities'].values()),0)
        self.assertEqual(dev['state']['social'],neutral()['social'])
        self.assertGreaterEqual(len({r['activity'] for r in a['trace'] if r['kind']=='started'}),3)
        fixed=run_independent_scenario(dict(spec,learning=False))
        self.assertEqual(fixed['final']['development']['state'],neutral())
        self.assertNotEqual(dev['state'],neutral())

if __name__=='__main__':unittest.main()
