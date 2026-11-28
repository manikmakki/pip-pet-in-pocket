#!/usr/bin/env python3
"""Compile original JSON parameter tracks into the dependency-free native format."""
import argparse
import copy
import json
import math
from pathlib import Path

POSE_FIELDS = ('x', 'y', 'angle', 'scale')
EYE_FIELDS = ('x', 'y', 'width', 'height', 'angle', 'radius', 'top', 'bottom', 'slope', 'curve')
DEFAULT_EYE = dict(x=0, y=0, width=93, height=112, angle=0, radius=21, top=0, bottom=0, slope=0, curve=0)
DEFAULT_POSE = dict(x=0, y=0, angle=0, scale=1)


def compile_clip(source, destination):
    data = json.loads(Path(source).read_text())
    name = data['name']
    if not name or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in name):
        raise ValueError('Clip name must contain only letters, numbers, hyphen, or underscore')
    rows = ['COMPANION_CLIP_V1', name]
    previous = -1
    for key in data['keyframes']:
        if key.get('reset') or previous < 0:
            pose = dict(DEFAULT_POSE)
            eyes = [dict(DEFAULT_EYE, x=-85), dict(DEFAULT_EYE, x=85)]
        else:
            pose, eyes = copy.deepcopy((pose, eyes))
        time = float(key['time'])
        if not math.isfinite(time) or time < 0 or time <= previous:
            raise ValueError('Keyframe times must be finite, nonnegative, and strictly increasing')
        changes = key.get('pose', {})
        if set(changes) - set(POSE_FIELDS):
            raise ValueError('Unknown whole-face field')
        pose.update(changes)
        eye_changes = key.get('eyes', [{}, {}])
        if len(eye_changes) != 2:
            raise ValueError('Expected two eyes')
        for eye, changes in zip(eyes, eye_changes):
            if set(changes) - set(EYE_FIELDS):
                raise ValueError('Unknown eye field')
            eye.update(changes)
        values = [time] + [pose[k] for k in POSE_FIELDS]
        values += [eye[k] for eye in eyes for k in EYE_FIELDS]
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values):
            raise ValueError('All track values must be finite numbers')
        rows.append(' '.join(f'{v:.7g}' for v in values))
        previous = time
    if len(rows) < 4 or previous <= 0:
        raise ValueError('Expected at least two keyframes and a positive duration')
    Path(destination).write_text('\n'.join(rows) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    compile_clip(args.source, args.destination)
