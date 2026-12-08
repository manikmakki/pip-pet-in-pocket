#!/usr/bin/env python3
"""Pin Android Vosk and the unchanged Fairphone English recognition model.

Normal builds use verified local bytes; --download explicitly fills the cache.
Only the C API/runtime is used, without a Java speech service or JNA dependency.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile
from prepare_asset_support import verified

ROOT=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download',action='store_true')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    spec=json.loads((ROOT/'speech-runtime.json').read_text())
    source=json.loads((ROOT.parent/'fairphone/speech-assets/foundation-manifest.json').read_text())
    model=next(e for e in source['files'] if e['kind']=='vosk-model')
    inputs={key:verified(spec[key],ROOT/'.asset-cache',args.download) for key in ['runtime','header','license']}
    archive=verified(model,ROOT/'.asset-cache',args.download)
    if args.output is None:return
    output=args.output/'speech';libs=output/'lib';headers=output/'include'
    libs.mkdir(parents=True,exist_ok=True);headers.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(inputs['runtime']) as z:
        binary=z.read('jni/arm64-v8a/libvosk.so')
        if hashlib.sha256(binary).hexdigest()!=spec['arm64_library_sha256']:raise ValueError('Unexpected Vosk ARM64 library')
        (libs/'libvosk.so').write_bytes(binary)
    shutil.copyfile(inputs['header'],headers/'vosk_api.h')
    assets=args.output/'pip-speech-assets';folder=assets/'speech';folder.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(archive,folder/model['name'])
    # Every extracted model file is checked on the device, including a reused cache.
    files=[]
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if name.endswith('/'):continue
            relative=Path(name)
            if relative.is_absolute() or '..' in relative.parts or len(relative.parts)<2:raise ValueError('Unsafe model path')
            data=z.read(name)
            files.append(dict(path=str(relative),bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
    (folder/'manifest.json').write_text(json.dumps(dict(version=1,runtime=spec,model=model,files=files),indent=2)+'\n')
    shutil.copytree(ROOT/'licenses/vosk',assets/'licenses/vosk',dirs_exist_ok=True)

if __name__=='__main__':main()
