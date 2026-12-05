"""Local bounded habits. Values are choice controls, never needs or wellbeing.

A bout's initial inclination fit is the affinity target. Actual accepted actions
qualify evidence; their success count is NOT the target. Procedural exploration
can therefore lead to experience, but cannot directly mutate a stored habit.
"""
import copy
import math

FAMILIES = ('firefly', 'pebbles', 'ball')
GESTURES = ('stroke', 'hold')
RATE = .04
MIN_EVIDENCE = 5
INFLUENCE = .3


def neutral():
    return dict(version=1, balance=[1.,1.,1.], activities={f:dict(fit=.5, evidence=0) for f in FAMILIES},
                social={g:dict(duration=3.5, evidence=0) for g in GESTURES},
                seen=[], updates=[])


def validate(value):
    """Recover the optional extension locally, preserving the surrounding identity."""
    try:
        if not isinstance(value, dict) or value.get('version') != 1:
            raise ValueError('version')
        if not isinstance(value['balance'],list) or len(value['balance'])!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or not .25<=x<=3 for x in value['balance']): raise ValueError('balance')
        for group, key, low, high in [('activities','fit',0,1),('social','duration',2.8,4.2)]:
            expected = FAMILIES if group == 'activities' else GESTURES
            if set(value[group]) != set(expected): raise ValueError('keys')
            for entry in value[group].values():
                if type(entry[key]) not in (int,float) or not math.isfinite(entry[key]) or not low <= entry[key] <= high: raise ValueError('value')
                if type(entry['evidence']) is not int or not 0 <= entry['evidence'] <= 1000000: raise ValueError('count')
        if not isinstance(value['seen'],list) or len(value['seen'])>64 or any(not isinstance(x,str) or len(x)>160 for x in value['seen']): raise ValueError('ids')
        if not isinstance(value['updates'],list) or len(value['updates'])>16: raise ValueError('updates')
        # Diagnostic summaries have a strict byte bound, too.
        import json
        if len(json.dumps(value,allow_nan=False))>16000: raise ValueError('size')
        if set(value)!=set(neutral()):raise ValueError('fields')
        for update in value['updates']:
            if not isinstance(update,dict) or set(update)!= {'id','domain','behavior','before','after','target','eligibility'}: raise ValueError('summary')
            if update['domain'] not in ('activity','social') or update['behavior'] not in (FAMILIES if update['domain']=='activity' else GESTURES):raise ValueError('summary context')
            if any(not isinstance(update[k],str) or len(update[k])>160 for k in ('id','eligibility')):raise ValueError('summary text')
            if any(type(update[k]) not in (int,float) or not math.isfinite(update[k]) for k in ('before','after','target')): raise ValueError('summary values')
        return copy.deepcopy(value)
    except (ValueError,KeyError,TypeError,OverflowError):
        return neutral()


class Development:
    def __init__(self, state, traits, *, isolated=False, enabled=True, rate=RATE):
        if type(rate) not in (int,float) or not math.isfinite(rate) or not 0<rate<=1:raise ValueError('Invalid learning rate')
        self.rate=rate
        self.state=state
        self.isolated=isolated
        self.enabled=enabled
        # Comfortable relative inclinations; no clock, deprivation or offline debt.
        self.base=[.75+traits['playfulness'], .75+traits['gentleness'], .75+traits['curiosity']]
        self.inclinations=[b*v for b,v in zip(self.base,state['balance'])]

    def fit(self, family):
        return self.inclinations[FAMILIES.index(family)]/sum(self.inclinations)

    def weights(self):
        return {f:1+INFLUENCE*(s['fit']-.5)*min(1,s['evidence']/MIN_EVIDENCE)
                for f,s in self.state['activities'].items()}

    def selection_weights(self):
        habits=self.weights()
        return {f:habits[f]*max(.8,min(1.2,3*self.fit(f))) for f in FAMILIES}

    def _update(self, event_id, domain, behavior, target, eligibility):
        if not self.enabled or not isinstance(event_id,str) or not 0<len(event_id)<=160 or event_id in self.state['seen']:return False
        group=self.state['activities' if domain=='activity' else 'social']
        entry=group[behavior]; key='fit' if domain=='activity' else 'duration'
        before=entry[key];entry[key]+=self.rate*(target-before)
        entry['evidence']=min(1000000,entry['evidence']+1)
        self.state['seen']=(self.state['seen']+[event_id])[-64:]
        self.state['updates']=(self.state['updates']+[dict(id=event_id,domain=domain,behavior=behavior,
            before=before,after=entry[key],target=target,eligibility=eligibility)])[-16:]
        return True

    def bout(self, evidence):
        if evidence.get('simulated') and not self.isolated:return False
        family=evidence.get('family')
        if family not in FAMILIES or evidence.get('accepted_actions',0)<1 or evidence.get('ending')!='natural':return False
        fit=evidence.get('fit')
        if type(fit) not in (int,float) or not math.isfinite(fit) or not 0<=fit<=1:return False
        # Relative fit, not success rate, completion count or time spent.
        changed=self._update(evidence.get('id'),'activity',family,min(1,fit*1.5),
                             'Natural bout with native-acknowledged action; target is initial inclination fit')
        if changed:
            index=FAMILIES.index(family)
            self.inclinations=[max(.5,min(2.,v*(.72 if i==index else 1.08))) for i,v in enumerate(self.inclinations)]
            self.state['balance']=[v/b for v,b in zip(self.inclinations,self.base)]
        return changed

    def touch(self, event):
        if event.get('source') not in ('qt-touch','evdev') or (event.get('simulated') and not self.isolated):return False
        kind=event.get('event');duration=event.get('duration')
        if kind not in GESTURES or type(duration) not in (float,int) or not math.isfinite(duration) or not .7<=duration<=3600:return False
        target=2.8+1.4*min(1,duration/6)
        return self._update(event.get('event_id'),'social',kind,target,'Completed physical gentle gesture, rate-limited by character')

    def durations(self):
        return {g:(s['duration'] if s['evidence']>=MIN_EVIDENCE else 3.5) for g,s in self.state['social'].items()}

    def reset(self):
        if not self.isolated:raise ValueError('Development reset requires an isolated test instance')
        self.state.clear();self.state.update(neutral());self.inclinations=list(self.base)

    def inspect(self):
        return dict(state=copy.deepcopy(self.state),enabled=self.enabled,isolated=self.isolated,
                    habit_multipliers=self.weights(),selection_multipliers=self.selection_weights(),inclinations=dict(zip(FAMILIES,self.inclinations)),
                    response_seconds=self.durations(),rate=self.rate,minimum_evidence=MIN_EVIDENCE)
