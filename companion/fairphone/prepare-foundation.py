#!/usr/bin/env python3
"""Assemble pinned phone runtime assets locally. No package installation."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import subprocess
import tempfile
import urllib.request
import wave
import zipfile


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare_vocal_assets(source,assets):
    """Verify F masters and declared offline derivatives before copying the bundle."""
    directory=Path(source)/'vocal-assets'
    manifest=json.loads((directory/'manifest.json').read_text())
    entries=manifest['files']+manifest.get('derived_files',[])
    for entry in entries:
        file=directory/entry['name']
        if entry.get('derived_from') and sha(directory/entry['derived_from'])!=entry['master_sha256']:
            raise ValueError('Vocal derivative provenance mismatch: '+file.name)
        if sha(file)!=entry['sha256']:raise ValueError('Vocal master checksum mismatch: '+file.name)
        with wave.open(str(file)) as audio:
            actual=(audio.getframerate(),audio.getnchannels(),audio.getsampwidth()*8,audio.getcomptype())
            expected=(entry['sample_rate'],entry['channels'],entry['bits'],'NONE')
            if actual!=expected or abs(audio.getnframes()/audio.getframerate()-entry['duration_s'])>1/audio.getframerate():
                raise ValueError('Vocal master format mismatch: '+file.name)
    shutil.copytree(directory,Path(assets)/'vocal',dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    return [{**entry,'kind':'vocal-derived' if 'derived_from' in entry else 'vocal-master',
             'destination':'vocal/'+entry['name']} for entry in entries]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,help='Local model configuration; defaults to config.local.json beside this script')
    parser.add_argument('--cache',type=Path,default=Path('/tmp/pip-foundation-cache'))
    parser.add_argument('--output',type=Path,default=Path('/tmp/pip-foundation-app'))
    args=parser.parse_args();source=Path(__file__).resolve().parent;root=source.parent
    config_path=args.config or source/'config.local.json'
    if not config_path.is_file():
        parser.error('Create companion/fairphone/config.local.json from config.example.json, edit the model URL/ID, or pass --config FILE')
    configuration=json.loads(config_path.read_text())
    if not all(isinstance(configuration.get(k),str) and configuration[k].strip() for k in ['llm_base_url','llm_model']):
        parser.error('Configuration requires llm_base_url and llm_model strings')
    args.cache.mkdir(parents=True,exist_ok=True);args.output.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((source/'speech-assets/foundation-manifest.json').read_text())
    manifest['files']+=json.loads((source/'speech-assets/web-manifest.json').read_text())['files']
    manifest['files']+=json.loads((source/'vision-assets/manifest.json').read_text())['files']
    assets=args.output/'assets';assets.mkdir(exist_ok=True)
    manifest['local_files']=prepare_vocal_assets(source,assets)
    for entry in manifest['files']:
        file=args.cache/entry['name']
        if not file.exists():
            temporary=file.with_suffix(file.suffix+'.download')
            print('Downloading',entry['name'],flush=True)
            urllib.request.urlretrieve(entry['url'],temporary)
            if sha(temporary)!=entry['sha256']:temporary.unlink();raise ValueError('Asset checksum mismatch')
            temporary.replace(file)
        if sha(file)!=entry['sha256']:raise ValueError('Cached asset checksum mismatch: '+file.name)
        kind=entry['kind']
        if kind=='tts-deb':
            subprocess.run(['dpkg-deb','-x',str(file),str(assets/'tts')],check=True)
        elif kind=='atomic-deb':
            with tempfile.TemporaryDirectory(prefix='pip-atomic-') as directory:
                subprocess.run(['dpkg-deb','-x',str(file),directory],check=True)
                library=next(Path(directory).rglob('libatomic.so.1'))
                (assets/'runtime').mkdir(exist_ok=True);shutil.copyfile(library,assets/'runtime/libatomic.so.1')
        elif kind=='vosk-wheel':
            with zipfile.ZipFile(file) as archive:
                name=next(n for n in archive.namelist() if n.endswith('/libvosk.so'))
                (assets/'runtime').mkdir(exist_ok=True);(assets/'runtime/libvosk.so').write_bytes(archive.read(name))
        elif kind in ('web-wheel','vision-wheel'):
            destination=assets/('vision/python' if kind=='vision-wheel' else 'web/python');destination.mkdir(parents=True,exist_ok=True)
            with zipfile.ZipFile(file) as archive:archive.extractall(destination)
        elif kind in ('vosk-model','neural-wheel'):
            destination=assets/('runtime' if kind=='vosk-model' else 'neural/python')
            destination.mkdir(parents=True,exist_ok=True)
            with zipfile.ZipFile(file) as archive:archive.extractall(destination)
        elif kind in ('neural-model','vision-model'):
            target=assets/entry['destination'];target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(file,target)
        elif kind=='fixture':shutil.copyfile(file,args.output/entry['destination'])
        else:raise ValueError('Unknown asset kind')
    for name in ['mind.py','development.py','continuity.py','activity.py','independent.py','perception.py','visual_attention.py','acoustic.py','llm.py','web_tool.py','environment.py','environment-policy.json','personality.json']:
        shutil.copyfile(root/name,args.output/name)
    for name in ['phone-app.py','voice.py','vision.py','measure-tracking.py','speech.py','pip.svg','camera-view.qml','haptics.qml','purr.js']:
        shutil.copyfile(source/name,args.output/name)
    shutil.copytree(source/'vision-assets',assets/'vision/provenance',dirs_exist_ok=True)
    for name in ['phone-face','pip-guard']:shutil.copy2(root/'build'/name,args.output/name)
    shutil.copyfile(config_path,args.output/'config.json')
    subprocess.run([sys.executable,str(root/'compile-clip.py'),str(root/'clips/hello.json'),str(args.output/'hello.faceclip')],check=True)
    (args.output/'asset-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'runtime':str(args.output),'assets':len(manifest['files'])+len(manifest['local_files']),'packages_installed':False}))


if __name__=='__main__':main()
