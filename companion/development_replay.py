#!/usr/bin/env python3
"""Four isolated, deterministic experience profiles and a frozen learning control.

Synthetic gestures are explicitly confined to this replay. No production data,
model, network or sensor is accessed. Environmental adaptation is unchanged.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from independent_replay import run_independent_scenario


def compare():
    report={}
    for profile in ('playful','gentle','environment','independent','fixed'):
        events=[]
        # The first slice learns timing in gentle contexts. Playful taps retain
        # their existing reflex; no new playful learner is claimed.
        if profile in ('playful','gentle'):
            events=[dict(at=80+i*70,kind='touch',gesture='double_tap' if profile=='playful' else 'stroke',
                         duration=.1 if profile=='playful' else 1.2) for i in range(40)]
        spec=dict(name=profile,duration=3600,seed=43,development=True,learning=profile!='fixed',events=events)
        first=run_independent_scenario(spec)
        if first!=run_independent_scenario(spec):raise AssertionError('Nondeterministic '+profile)
        final=first['final'];starts=Counter(r['activity'] for r in first['trace'] if r['kind']=='started')
        report[profile]=dict(simulated=True,deterministic=True,selection_counts=dict(starts),
                             developmental=final['development'],counts=final['counts'])
        if len(starts)!=3:raise AssertionError('Lost diversity')
    return dict(isolated=True,simulated=True,environmental_learning_added=False,
                physical_touch_verified=False,profiles=report)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();result=compare();args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n');print('Five deterministic profiles passed; isolated evidence written.')
