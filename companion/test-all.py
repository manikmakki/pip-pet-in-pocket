#!/usr/bin/env python3
"""Workstation-only regression checks; no device, model, microphone, or production state."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,help='Optional local JSON report')
    args=parser.parse_args();root=Path(__file__).resolve().parent
    suites=[[sys.executable,str(root/name)] for name in [
        'test-core.py','test-core-independent.py','test-core-purr.py','test-core-vocal.py','test-core-environment.py','test-core-perception.py','test-core-sensors.py','test-core-visual.py','test-core-acoustic.py','test-core-director.py','test-core-attention.py','test-development.py','test-continuity.py','test-perception.py','test-visual-attention.py','test-arrival-voice.py','test-acoustic.py','test-activity.py','test-independent.py','test-replay.py',
        'test-environment.py','test-environment-service.py','test-llm.py','test-web.py',
        'fairphone/test-voice.py','fairphone/test-vocal.py','fairphone/test-vocal-assets.py',
        'fairphone/test-instance.py','fairphone/test-process-guard.py','fairphone/test-vision.py']]
    suites += [['node',str(root/'fairphone/test-purr.js')],
               ['node',str(root/'fairphone/motor-lab/test-pattern.js')],
               ['sh',str(root/'test-face.sh')]]
    report={}
    for command in suites:
        started=time.monotonic()
        try:
            result=subprocess.run(command,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            value={'exit_code':result.returncode,'output':result.stdout}
        except OSError as error:value={'exit_code':127,'output':str(error)}
        value['seconds']=round(time.monotonic()-started,2);name=Path(command[1]).name;report[name]=value
        print(('PASS' if value['exit_code']==0 else 'FAIL')+' '+name,flush=True)
        if value['exit_code']:print(value['output'],flush=True)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2)+'\n')
    return int(any(value['exit_code'] for value in report.values()))


if __name__=='__main__':raise SystemExit(main())
