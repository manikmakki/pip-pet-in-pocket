#!/usr/bin/env python3
"""Verified native voice sources, Android ORT and unchanged Fairphone voice data.

Linux wheels/deb packages supply data/notices only, never executable Android code.
Normal builds are offline; --download explicitly fills the pinned cache.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import zipfile
from prepare_asset_support import verified

ROOT=Path(__file__).resolve().parent
def write(path,data):
    if path.is_file() and path.read_bytes()==data:return
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
def sources(archive,destination):
    with tarfile.open(archive) as t:
        prefix=t.getmembers()[0].name+'/'
        for entry in t.getmembers():
            if not entry.isfile():continue
            path=Path(entry.name.removeprefix(prefix))
            if path.is_absolute() or '..' in path.parts:raise ValueError('Unsafe source archive path')
            write(destination/path,t.extractfile(entry).read())
def bundle(folder,name,files):
    entries=[];archive=folder/(name+'.zip');temporary=archive.with_suffix('.new')
    with zipfile.ZipFile(temporary,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for path,data in sorted(files.items()):
            info=zipfile.ZipInfo(path,date_time=(2026,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o644<<16
            z.writestr(info,data)
            entries.append(dict(path=path,bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
    if not archive.exists() or archive.read_bytes()!=temporary.read_bytes():temporary.replace(archive)
    else:temporary.unlink()
    manifest=dict(version=1,part=name,archive=archive.name,bytes=archive.stat().st_size,
        sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),files=entries)
    write(folder/(name+'.json'),(json.dumps(manifest,indent=2)+'\n').encode())
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--download',action='store_true');p.add_argument('--output',type=Path)
    a=p.parse_args();spec=json.loads((ROOT/'tts-runtime.json').read_text())
    inputs={k:verified(spec[k],ROOT/'.asset-cache',a.download) for k in ['ort','neural_source','fallback_source','sonic']}
    reference={e['name']:verified(e,ROOT/'.asset-cache',a.download) for e in spec['reference_files']}
    if a.output is None:return
    output=a.output/'tts';assets=a.output/'pip-tts-assets';folder=assets/'tts';folder.mkdir(parents=True,exist_ok=True)
    for key,kind in [('neural_source','neural'),('fallback_source','fallback'),('sonic','sonic')]:sources(inputs[key],output/'sources'/kind)
    with zipfile.ZipFile(inputs['ort']) as z:
        binary=z.read('jni/arm64-v8a/libonnxruntime.so')
        if hashlib.sha256(binary).hexdigest()!=spec['arm64_ort_sha256']:raise ValueError('Unexpected ORT ARM64 library')
        write(output/'lib/libonnxruntime.so',binary)
        for name in z.namelist():
            if name.startswith('headers/') and not name.endswith('/'):
                path=Path(name.removeprefix('headers/'));assert '..' not in path.parts and not path.is_absolute()
                write(output/'include'/path,z.read(name))
    wheel=next(path for name,path in reference.items() if name.startswith('piper_tts-'))
    with zipfile.ZipFile(wheel) as z:
        files={n.removeprefix('piper/'):z.read(n) for n in z.namelist() if n.startswith('piper/espeak-ng-data/') and not n.endswith('/')}
    assert len(files)==373
    for name in ['en_US-amy-low.onnx','en_US-amy-low.onnx.json','MODEL_CARD']:files[name]=reference[name].read_bytes()
    bundle(folder,'amy',files)
    data=next(path for name,path in reference.items() if name.startswith('espeak-ng-data'))
    with tempfile.TemporaryDirectory(prefix='pip-espeak-data-') as temporary:
        subprocess.run(['dpkg-deb','-x',str(data),temporary],check=True)
        root=Path(temporary)/'usr/lib/aarch64-linux-gnu';directory=root/'espeak-ng-data'
        assert directory.is_dir()
        files={str(path.relative_to(root)):path.read_bytes() for path in directory.rglob('*') if path.is_file()}
    bundle(folder,'fallback',files)
    shutil.copytree(ROOT/'licenses/tts',assets/'licenses/tts',dirs_exist_ok=True)
    write(folder/'runtime.json',(json.dumps(spec,indent=2)+'\n').encode())
if __name__=='__main__':main()
