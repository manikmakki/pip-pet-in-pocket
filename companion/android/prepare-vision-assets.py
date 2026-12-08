#!/usr/bin/env python3
"""Pinned official Android OpenCV headers/runtime and unchanged reference models.

Run with --download once to populate .asset-cache. Normal builds never download.
Only build inputs/models are written; camera frames never enter this script.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT.parent/'fairphone/vision-assets'
CACHE=ROOT/'.asset-cache'
def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verified(entry,download):
    path=CACHE/entry['name']
    if not path.exists() and download:
        CACHE.mkdir(parents=True,exist_ok=True)
        partial=path.with_suffix(path.suffix+'.partial')
        urllib.request.urlretrieve(entry['url'],partial)
        if partial.stat().st_size!=entry['bytes'] or digest(partial)!=entry['sha256']:raise ValueError('Download checksum mismatch: '+path.name)
        partial.replace(path)
    if not path.exists():raise FileNotFoundError('Run python3 companion/android/prepare-vision-assets.py --download first: '+path.name)
    if path.stat().st_size!=entry['bytes'] or digest(path)!=entry['sha256']:raise ValueError('Asset checksum mismatch: '+path.name)
    return path
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download',action='store_true');parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    runtime=json.loads((ROOT/'opencv-runtime.json').read_text());manifest=json.loads((SOURCE/'manifest.json').read_text())
    archive=verified(runtime,args.download)
    models=[entry for entry in manifest['files'] if entry['kind']=='vision-model'];assert len(models)==2
    paths=[verified(entry,args.download) for entry in models]
    if args.output is None:return
    sdk=Path(os.environ.get('ANDROID_SDK_ROOT',os.environ.get('ANDROID_HOME',Path.home()/'Android/Sdk')))
    ndk=sdk/'ndk/28.2.13676358';shared=ndk/'toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib/aarch64-linux-android/libc++_shared.so'
    if not shared.is_file():raise FileNotFoundError('Pinned NDK shared C++ runtime missing')
    output=args.output;headers=output/'opencv/include';libs=output/'opencv/lib';assets=output/'pip-vision-assets'
    with zipfile.ZipFile(archive) as z:
        binary=z.read('jni/arm64-v8a/libopencv_java4.so')
        assert hashlib.sha256(binary).hexdigest()==runtime['arm64_library_sha256']
        prefix='prefab/modules/opencv_java4/include/'
        for name in z.namelist():
            if name.startswith(prefix) and not name.endswith('/'):
                relative=Path(name.removeprefix(prefix));assert not relative.is_absolute() and '..' not in relative.parts
                dest=headers/relative;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(name))
        libs.mkdir(parents=True,exist_ok=True);(libs/'libopencv_java4.so').write_bytes(binary)
    shutil.copyfile(shared,libs/'libc++_shared.so')
    folder=assets/'vision';folder.mkdir(parents=True,exist_ok=True)
    for entry,path in zip(models,paths):shutil.copyfile(path,folder/entry['name'])
    (folder/'manifest.json').write_text(json.dumps(dict(version=1,models=models,opencv=runtime),indent=2)+'\n')
    for name in ['YUNET-LICENSE','PALM-LICENSE']:shutil.copyfile(SOURCE/name,folder/name)
    shutil.copytree(ROOT/'licenses/opencv-4.12.0',assets/'licenses/opencv-4.12.0',dirs_exist_ok=True)
    shutil.copyfile(ndk/'NOTICE.toolchain',assets/'licenses/NDK-28.2-toolchain-NOTICE')
if __name__=='__main__':main()
