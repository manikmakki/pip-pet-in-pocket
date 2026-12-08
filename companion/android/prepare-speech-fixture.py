#!/usr/bin/env python3
"""Copy the pinned public Vosk recording for isolated device verification."""
import argparse
import json
from pathlib import Path
import shutil
from prepare_asset_support import verified

ROOT=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--download',action='store_true');p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();manifest=json.loads((ROOT.parent/'fairphone/speech-assets/foundation-manifest.json').read_text())
    entry=next(e for e in manifest['files'] if e['name']=='test.wav')
    source=verified(entry,ROOT/'.asset-cache',a.download);a.output.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source,a.output/'test.wav');(a.output/'provenance.json').write_text(json.dumps(entry,indent=2)+'\n')
if __name__=='__main__':main()
