#!/usr/bin/env python3
"""Read-only Ubuntu Touch hardware inventory; redact to relevant platform facts."""
import glob
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess


def command(args):
    try:
        result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=8)
        return {'returncode': result.returncode, 'output': result.stdout.strip()}
    except (OSError, subprocess.TimeoutExpired) as error:
        return {'error': str(error)}


def read(path):
    try:
        return Path(path).read_text().replace('\0', ' ').strip()
    except OSError:
        return None


result = {'platform': {path: read(path) for path in
    ['/etc/os-release', '/etc/system-image/channel.ini', '/proc/device-tree/model',
     '/sys/devices/soc0/machine', '/proc/meminfo']}}
result['tools'] = {name: shutil.which(name) for name in
    ['python3', 'qmlscene', 'qdbus', 'gdbus', 'busctl', 'qmake', 'gcc', 'g++',
     'gst-launch-1.0', 'gst-inspect-1.0', 'pactl', 'parecord', 'paplay', 'arecord',
     'aplay', 'test_sensors', 'test_camera', 'test_egl', 'test_egl_config']}
result['python'] = {name: importlib.util.find_spec(name) is not None
                    for name in ['dbus', 'gi', 'numpy', 'PyQt5', 'PySide2']}
packages = command(['dpkg-query', '-W', '-f=${Package} ${Version}\n'])['output']
result['packages'] = [line for line in packages.splitlines() if
    any(key in line for key in ['sensorfw', 'qtsensors', 'libhybris', 'cameraplugin', 'gst-hybris',
        'gst-droid', 'multimedia', 'python3-dbus', 'python3-gi', 'gir1.2-gst', 'libegl', 'libgles',
        'libvulkan', 'pulseaudio', 'qtubuntu', 'libqt5core', 'qml-module-qtsensors', 'texttospeech'])]
result['sensor_manager'] = command(['gdbus', 'introspect', '--system', '--dest',
    'com.nokia.SensorService', '--object-path', '/SensorManager'])
result['audio'] = {kind: command(['pactl', '--format=json', 'list', kind])
                   for kind in ['sources', 'sinks', 'cards']}
result['audio_info'] = command(['pactl', 'info'])
result['video_nodes'] = {str(path): read(path/'name')
                         for path in Path('/sys/class/video4linux').glob('*')}
result['iio'] = {str(path): read(path/'name') for path in Path('/sys/bus/iio/devices').glob('*')}
result['power'] = {str(path): {key: read(path/key) for key in
    ['type', 'status', 'capacity', 'voltage_now', 'current_now', 'temp', 'charge_full', 'charge_full_design']}
    for path in Path('/sys/class/power_supply').glob('*')}
result['gpu_nodes'] = {path: oct(Path(path).stat().st_mode & 0o777) for path in
                        ['/dev/kgsl-3d0', '/dev/dri/renderD128'] if Path(path).exists()}
result['libraries'] = {pattern: glob.glob(pattern) for pattern in
    ['/usr/lib/aarch64-linux-gnu/libEGL*', '/usr/lib/aarch64-linux-gnu/libGLESv2*',
     '/usr/lib/aarch64-linux-gnu/qt5/plugins/mediaservice/*', '/vendor/lib64/*Qnn*',
     '/vendor/lib64/*SNPE*', '/vendor/lib64/*neural*', '/vendor/lib64/*OpenCL*']}
result['session'] = {k: os.environ[k] for k in ['XDG_RUNTIME_DIR', 'DBUS_SESSION_BUS_ADDRESS'] if k in os.environ}
for path in Path('/proc').glob('[0-9]*/comm'):
    if read(path) == 'lomiri':
        try:
            environment = dict(item.split(b'=', 1) for item in (path.parent/'environ').read_bytes().split(b'\0') if b'=' in item)
            result['display_environment'] = {key: environment[key.encode()].decode() for key in
                ['QT_QPA_PLATFORM', 'WAYLAND_DISPLAY', 'DISPLAY', 'MIR_SOCKET', 'XDG_RUNTIME_DIR',
                 'QT_IM_MODULE', 'QT_SELECT', 'HYBRIS_EGLPLATFORM'] if key.encode() in environment}
        except OSError:
            pass
print(json.dumps(result, indent=2))
