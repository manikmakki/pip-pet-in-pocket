#!/usr/bin/env python3
"""Install the standalone motor lab as a user-owned app, without system packages."""
import argparse
import shlex
from pathlib import Path
import subprocess
import tarfile
import tempfile


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--serial');args=parser.parse_args()
    source=Path(__file__).resolve().parent;adb=['adb']+(['-s',args.serial] if args.serial else []);target='/home/phablet/.local/share/pip-motor-lab'
    stop="""import json,os,signal,time
from pathlib import Path
file=Path.home()/'.local/state/pip-motor-lab/runtime.json'
if file.exists():
 data=json.loads(file.read_text());pid=int(data['pid']);proc=Path('/proc')/str(pid)
 try:args=(proc/'cmdline').read_bytes().split(b'\\0')
 except FileNotFoundError:args=[]
 if b'/home/phablet/.local/share/pip-motor-lab/motor-lab.py' in args and proc.stat().st_uid==os.getuid():
  os.kill(pid,signal.SIGTERM)
  for _ in range(120):
   try:status=(proc/'stat').read_text().split(') ',1)[1].split()[0]
   except FileNotFoundError:break
   if status=='Z':break
   time.sleep(.1)
  else:raise RuntimeError('Lab has not stopped; installation unchanged')
"""
    subprocess.run([*adb,'shell','-T',shlex.join(['python3','-c',stop])],check=True)
    with tempfile.TemporaryDirectory(prefix='pip-motor-lab-install-') as directory:
        archive=Path(directory)/'lab.tar'
        with tarfile.open(archive,'w') as output:
            for name in ['motor-lab.py','motor-lab.qml','pattern.js','Knob.qml']:output.add(source/'motor-lab'/name,arcname=name)
            output.add(source/'purr.js',arcname='purr.js')
            output.add(source.parent/'build/pip-motor-lab',arcname='pip-motor-lab')
            output.add(source.parent/'build/pip-guard',arcname='pip-guard')
            output.add(source/'pip.svg',arcname='pip.svg')
        subprocess.run([*adb,'push',str(archive),'/tmp/pip-motor-lab-install.tar'],check=True)
        subprocess.run([*adb,'shell','-T',f'mkdir -p {target} /home/phablet/.local/share/applications && tar -xf /tmp/pip-motor-lab-install.tar -C {target} && rm /tmp/pip-motor-lab-install.tar'],check=True)
        desktop=Path(directory)/'pip-motor-lab.desktop'
        desktop.write_text('[Desktop Entry]\nName=Pip Motor Lab\nComment=Press and hold to explore vibration patterns\nType=Application\n'
            f'Exec=python3 {target}/motor-lab.py\nIcon={target}/pip.svg\nTerminal=false\nX-Ubuntu-Touch=true\nX-Ubuntu-Supported-Orientations=portrait\n')
        subprocess.run([*adb,'push',str(desktop),'/home/phablet/.local/share/applications/pip-motor-lab.desktop'],check=True)
    print('Pip Motor Lab installed. Open it from the app drawer; closing it restores Pip.')


if __name__=='__main__':main()
