#!/usr/bin/env python3
"""Export fixed public attention timelines and unchanged Python reference states."""
import argparse,hashlib,importlib.util,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
loader=importlib.util.spec_from_file_location('pip_attention_reference',ROOT/'test-core-attention.py')
m=importlib.util.module_from_spec(loader);loader.loader.exec_module(m)
event,settle,touch,observation,decision=m.event,m.settle,m.touch,m.observation,m.decision

def cases():
    values=[]
    def add(name,steps,**options):values.append(dict(name=name,steps=steps,**options))
    add('ordinary_startup_rest_and_action_outcomes',settle(0)+[event('action_result',1,id='action-1',result=dict(accepted=False,reason='Physical priority'))]+settle(45)+[event('trace',45)])
    add('touch_supersedes_in_flight_result',[event('step',0),event('take',0),touch('contact',.1),touch('hold',.2),touch('tap',.3),event('step',.3),event('complete',.3,request=0),event('step',.3),event('take',.3),event('complete',.3),event('step',.3),event('trace',.3)],simulated=True)
    add('timeout_retains_single_worker_slot',[event('step',0),event('take',0),event('step',3),touch('tap',3),event('step',3),event('take',3),event('complete',3),event('step',3),event('take',3),event('complete',3),event('step',3),event('trace',3)],simulated=True)
    add('offline_restore_does_not_make_progress',settle(0)+[event('step',10),event('restart',1000,saved_at=10)]+settle(1000)+[event('trace',1000)],simulated=True)
    add('anonymous_presence_and_stale_sources',settle(0)+[observation('presence',False,1),event('step',1),observation('presence',True,2)]+settle(2.2)+settle(6.2)+[event('step',20),event('trace',20)],simulated=True,perception_config={'presence':{'persist_seconds':.1}})
    add('quiet_declines_actions_without_losing_interest',settle(0,quiet=True)+[touch('tap',1)]+settle(1,quiet=True)+[event('trace',1)],simulated=True)
    add('cancelled_and_replaced_explicit_turn',settle(0)+[event('converse',1,text='Hello Pip 🌙',turn_id='first'),event('step',1),event('take',1),event('converse',1.1,text='A newer public question',turn_id='second'),event('complete',1.2,request=1),event('step',1.2),event('take',1.2),event('complete',1.2),event('step',1.2),event('conversation',1.2,turn_id='first'),event('conversation',1.2,turn_id='second'),event('trace',1.2)],conversation=True)
    visual=dict(session_id='public-camera',frame_id='public-frame',camera_generation=1,captured_at=1.5,facing='rear',fresh=True,path='/public/fixed.jpg')
    add('camera_session_temporary_history_and_prior_interest',settle(0)+[event('begin_session',1,session_id='public-camera'),event('converse',2,text='What is this public fixture?',turn_id='image',visual=visual,camera_available=True)]+settle(2)+[event('converse',3,text='Tell me more.',turn_id='followup',visual=dict(visual,fresh=False),camera_available=True),event('step',3),event('take',3),event('trace',3),event('end_session',4)]+settle(4),conversation=True)
    result=dict(query='current facts',error=None,results=[dict(title='Public source',url='https://example.test/source')],pages=[dict(url='https://example.test/redirect',requested_url='https://example.test/source',text='Public fixed evidence.')])
    add('web_evidence_and_read_provenance',settle(0)+[event('converse',1,text='Check this public fact.',turn_id='web',web_available=True,search_query=' current\u2003 facts '),event('web_result',2,turn_id='web',result=result)]+settle(2)+[event('conversation',2,turn_id='web'),event('trace',2)],conversation=True)
    steps=settle(0)
    for i in range(10):steps += [event('converse',i+1,text='Fixed public greeting.',turn_id=f'turn-{i}')]+settle(i+1)
    add('history_and_reply_bounds',steps+[event('conversation',11,turn_id='turn-0'),event('converse',11,text='Next public question.',turn_id='next'),event('step',11),event('take',11),event('trace',11)],conversation=True)
    add('fresh_passive_counts_exclude_tracking_identity',settle(0)+[event('visual',9,value=dict(at=9,available=True,faces=1,hands=1,attention='hand',track_id=123,raw='excluded')),event('converse',10,text='Hello.',turn_id='turn'),event('step',10),event('take',10),event('trace',10)],conversation=True)
    add('production_rejects_simulated_work_and_invalid_reply',settle(0)+[touch('tap',1,'qt-touch'),event('step',1),event('take',1),event('complete',1,value=decision(operation='start',activity=dict(id='invalid',goal='Invalid in production.',kind='simulated_work',duration=20))),event('step',1),event('trace',1)])
    episode=dict(id='episode-1',kind='brightened',at=3,expires_at=33,acknowledged=False)
    add('episode_owner_wakes_once_with_factual_provenance',settle(0)+[event('environment',1,value={'episodes':[]},episode_attention=True),
        observation('light',.1,1,'fp4.light'),observation('light',.9,2,'fp4.light'),event('step',3),
        event('environment',3,value={'episodes':[episode]},episode_attention=True),
        event('reconsider',3,reason='environment',event=dict(type='light.changed',source='fp4.light',episode_id='episode-1',at=3,salience=.8))]+settle(3)+[event('trace',3)])
    return values

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    specs=cases();raw=(json.dumps(dict(version=1,cases=specs),ensure_ascii=True,separators=(',',':'))+'\n').encode()
    reference=dict(version=1,fixture_sha256=hashlib.sha256(raw).hexdigest(),cases=[dict(name=s['name'],value=m.reference(s)) for s in specs])
    (a.output/'fixtures.json').write_bytes(raw);(a.output/'reference.json').write_text(json.dumps(reference,ensure_ascii=True,separators=(',',':'))+'\n')
    print(json.dumps(dict(cases=len(specs),snapshots=sum(len(s['steps']) for s in specs),fixture_sha256=reference['fixture_sha256'])))
if __name__=='__main__':main()
