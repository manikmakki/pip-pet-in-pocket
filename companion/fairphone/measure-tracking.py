#!/usr/bin/env python3
"""Measure local hand-detection/gaze timing from metadata only, on the phone.

Does not enable sensors, save frames/audio, or change character state. Camera
must already be opted in. Capture-to-detection excludes time before the sampled
frame; true scene-entry MTTD needs a separately synchronized ground-truth cue.
"""
import argparse
import json
import math
import os
from pathlib import Path
import socket
import statistics
import time


def summary(values):
    if not values:return {'samples':0}
    ordered=sorted(values)
    return {'samples':len(values),'mean':statistics.mean(values),
            'p50':ordered[int((len(values)-1)*.5)],'p95':ordered[int((len(values)-1)*.95)]}


class Observations:
    """Join observed detector frames to presented hand updates by capture time."""
    def __init__(self, started):
        self.started=started;self.last_presented=0;self.last_count=0;self.last_detector_count=None
        self.seen=set();self.missed=0;self.detector_missed=0
        self.report={'images_recorded':False,'audio_recorded':False,'samples':[],'detections':[],'timeline':[],
            'measurement':'Accepted hand detection to prepared face frameSwapped; compositor/panel latency excluded',
            'measurement_population':'Accepted hand updates; detector-positive frames are reported separately. Unmatched frames may be intentionally suppressed, not failures.',
            'scene_entry_mttd':'Not measured without a synchronized physical entry cue'}

    def add(self, body, now):
        visual=body.get('passive_visual',{});timing=body['metrics']['tracking']
        context={'following_hand':body.get('following_hand',False),'touching':body.get('touching',False),
            'interaction_revision':body.get('interaction_revision'),'attention':visual.get('attention'),
            'voice_state':body.get('voice_state'),'settings_open':body.get('settings',{}).get('open',False)}
        self.report['timeline'].append(dict(context,t=round(now-self.started,3),
            hand_detected=visual.get('hands') if visual.get('available') else None))
        capture=visual.get('last_frame_at')
        if (visual.get('available') and isinstance(capture,(int,float)) and math.isfinite(capture)
                and self.started<=capture<=now and round(capture,6) not in self.seen):
            self.seen.add(round(capture,6));count=visual.get('frames')
            if isinstance(count,(int,float)):
                if self.last_detector_count is not None:self.detector_missed+=max(0,int(count-self.last_detector_count-1))
                self.last_detector_count=count
            delay=visual.get('capture_to_detect_ms')
            detected=capture+delay/1000 if isinstance(delay,(int,float)) and math.isfinite(delay) else None
            self.report['detections'].append(dict(context,captured_at=capture,detected_at=detected,
                hands=visual.get('hands',0),capture_to_detect_ms=delay))
        presented=timing['last_presented_at']
        if presented!=self.last_presented and timing['samples']:
            self.missed+=max(0,timing['samples']-self.last_count-1)
            self.last_count=timing['samples'];self.last_presented=presented
            sample=dict(timing['last'],t=round(now-self.started,3),presented_at=presented)
            sample['captured_at']=presented-sample['capture_to_frame_swapped_ms']/1000
            sample['detected_at']=presented-sample['detect_to_frame_swapped_ms']/1000
            if sample['captured_at']>=self.started:self.report['samples'].append(sample)

    def finish(self, ended):
        report=self.report
        presented={round(s['captured_at'],6) for s in report['samples']}
        positive=[d for d in report['detections'] if d['hands']>0]
        unmatched=[d for d in positive if round(d['captured_at'],6) not in presented]
        report['response_coverage']={'observed_detector_positive_frames':len(positive),
            'matched_presented_frames':len(positive)-len(unmatched),'unmatched_detector_positive_frames':len(unmatched),
            'possibly_censored_at_end':sum(d['detected_at'] is not None and d['detected_at']>ended-.2 for d in unmatched),
            'note':'Unmatched frames are not automatically failures; inspect interaction context and observer gaps.'}
        report['unmatched_detector_positive_frames']=unmatched
        report['observer_missed_samples']=self.missed
        report['observer_missed_detector_frames']=self.detector_missed
        report['summary']={key:summary([s[key] for s in report['samples']]) for key in
            ('capture_to_detect_ms','detect_to_frame_swapped_ms','capture_to_frame_swapped_ms')}
        return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',type=Path,default=Path.home()/'.local/state/pip-phone')
    parser.add_argument('--duration',type=float,default=60)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if not math.isfinite(args.duration) or not 1<=args.duration<=600:parser.error('duration must be 1–600 seconds')
    runtime=Path(json.loads((args.state/'runtime.json').read_text())['runtime'])
    client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);local=runtime/('tracking-probe-'+str(os.getpid()))
    client.bind(str(local));client.settimeout(1)
    def request(message):
        client.sendto(message.encode(),str(runtime/'face.sock'))
        response=json.loads(client.recv(65536))
        if not response.get('ok'):raise RuntimeError(str(response))
        return response
    try:
        body=request('status')
        if not body['settings']['passive_vision']:raise RuntimeError('Enable passive vision before measuring')
        request('tracking reset');started=time.monotonic();observations=Observations(started)
        while time.monotonic()-started<args.duration:
            at=time.monotonic();observations.add(request('status'),time.monotonic())
            time.sleep(max(0,.1-(time.monotonic()-at)))
        report=observations.finish(time.monotonic());report['native_summary']=request('tracking status')
    finally:client.close();local.unlink(missing_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({key:report[key] for key in ('summary','response_coverage','observer_missed_samples','observer_missed_detector_frames')}))


if __name__=='__main__':main()
