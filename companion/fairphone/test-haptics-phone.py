#!/usr/bin/env python3
"""Compare three bounded QtFeedback pulse patterns on a visible, idle Pip.

No amplitude/PWM claims: durations are API requests, not measured motor movement.
This helper changes no saved haptic preference and always stops the effect.
"""
import argparse
import json
import os
from pathlib import Path
import socket
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--delay',type=float,default=8)
    args=parser.parse_args();runtime=Path(json.loads((args.state/'runtime.json').read_text())['runtime'])
    client=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);local=runtime/('purr-lab-'+str(os.getpid())+'.sock')
    client.bind(str(local));client.settimeout(2);report={'patterns':[],'checks':{}}
    def request(message):
        client.sendto(message.encode(),str(runtime/'face.sock'));return json.loads(client.recv(65536))
    def haptics(**value):return request('haptics '+json.dumps(value))
    try:
        deadline=time.monotonic()+30
        while True:
            try:status=request('status')
            except OSError:status={}
            if status.get('voice_state')=='idle':break
            if time.monotonic()>deadline:raise TimeoutError('Pip did not become ready')
            time.sleep(.1)
        if not status['active'] or not status['visible'] or status['camera']['open'] or status['voice_state']!='idle':raise RuntimeError('Leave Pip visible in the normal idle face')
        if not status['haptics']['feedbackEnabled']:raise RuntimeError('Enable Purr before comparing patterns')
        saved=(args.state/'feedback.json').read_bytes() if (args.state/'feedback.json').exists() else None
        invalid=haptics(operation='preview',pulse_ms=1000,interval_ms=0,duration_ms=9000)
        report['checks']['unsafe_duration_rejected']=not invalid.get('ok')
        request('voice_state '+json.dumps({'state':'idle','message':'Purr comparison starts shortly'}));time.sleep(args.delay)
        for name,pulse,interval in [('A · spaced',8,150),('B · flutter',6,65),('C · fine buzz',5,45)]:
            request('voice_state '+json.dumps({'state':'idle','message':'Purr '+name}))
            values=[]
            for _ in range(3):
                start=time.monotonic();value=haptics(operation='preview',pulse_ms=pulse,interval_ms=interval,duration_ms=1200)
                if not value.get('ok') or not value.get('active'):raise RuntimeError('Pattern unavailable: '+str(value))
                time.sleep(1.45);end=haptics(operation='status')
                values.append({'start':value,'end':end,'bounded':not end.get('active'),'elapsed':time.monotonic()-start})
                time.sleep(.85)
            report['patterns'].append({'label':name,'pulse_ms':pulse,'interval_ms':interval,'trains':values})
            print(json.dumps({'completed':name}),flush=True);time.sleep(2)
        report['checks']['every_train_bounded']=all(t['bounded'] for p in report['patterns'] for t in p['trains'])
        current=(args.state/'feedback.json').read_bytes() if (args.state/'feedback.json').exists() else None
        report['checks']['saved_preference_unchanged']=saved==current
    except Exception as error:report['error']=str(error)
    finally:
        haptics(operation='stop');request('voice_state '+json.dumps({'state':'idle','message':'Hold to talk'}))
        client.close();local.unlink(missing_ok=True)
    report['passed']=not report.get('error') and all(report['checks'].values())
    args.output.write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)


if __name__=='__main__':main()
