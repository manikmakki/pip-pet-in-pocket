#!/usr/bin/env python3
"""Package the unchanged reference prompt/schema; no network or model download."""
import argparse,hashlib,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from llm import DIRECTOR_PROMPT,DECISION_SCHEMA
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
    destination=a.output/'director';destination.mkdir(parents=True,exist_ok=True)
    value=dict(version=1,prompt=DIRECTOR_PROMPT,schema=DECISION_SCHEMA,sources={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ['llm.py','activity.py']})
    (destination/'contract.json').write_text(json.dumps(value,ensure_ascii=True,separators=(',',':'))+'\n')
if __name__=='__main__':main()
