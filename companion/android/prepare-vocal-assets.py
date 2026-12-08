#!/usr/bin/env python3
"""Verify and package the approved, unchanged local creature voice masters."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import wave

def prepare(destination):
    source=Path(__file__).resolve().parent.parent/'fairphone/vocal-assets'
    manifest=json.loads((source/'manifest.json').read_text())
    assert manifest['version']==1 and manifest['license']=='AGPL-3.0'
    entries=manifest['files']+manifest['derived_files']
    assert len(entries)==9 and len({entry['name'] for entry in entries})==9
    # Verify every asset before touching the build output.
    for entry in entries:
        name=entry['name'];assert Path(name).name==name and name.endswith('.wav')
        path=source/name;data=path.read_bytes()
        assert len(data)==entry['bytes'] and len(data)<=300000
        assert hashlib.sha256(data).hexdigest()==entry['sha256'],name+' checksum mismatch'
        with wave.open(str(path),'rb') as audio:
            assert (audio.getframerate(),audio.getnchannels(),audio.getsampwidth(),audio.getcomptype())==(44100,1,2,'NONE')
            duration=audio.getnframes()/audio.getframerate()
            assert 0<duration<=3 and abs(duration-entry['duration_s'])<1e-8
    folder=destination/'vocal';folder.mkdir(parents=True,exist_ok=True)
    for name in [entry['name'] for entry in entries]+['manifest.json','LICENSE.txt']:
        shutil.copyfile(source/name,folder/name)

if __name__=='__main__':prepare(Path(sys.argv[1]))
