#!/usr/bin/env python3
"""Offline real-model verification; use public face/palm JPEG fixtures.

No camera, microphone, model endpoint, character state, or image output is used.
Input images stay outside the repository. Reports contain aggregate detections
and execution timings only, never images, boxes, landmarks, or track identities.
"""
import argparse
import json
from pathlib import Path
import platform
import statistics
import sys
import time

from vision import Detectors, MAX_PACKET, jpeg_dimensions


def verify(detectors, path, expected):
    payload = path.read_bytes()
    if len(payload) > MAX_PACKET - 1024:
        raise ValueError('Fixture JPEG exceeds bounded frame transport')
    width, height = jpeg_dimensions(payload)
    if min(width, height) < 16 or max(width, height) > 640:
        raise ValueError('Fixture dimensions exceed bounded decoder input')
    metadata = dict(width=width, height=height, rotation=0, mirrored=False)
    started = time.monotonic()
    image = detectors.decode(metadata, payload)
    decode_ms = (time.monotonic() - started) * 1000
    runs, timings = [], []
    for _ in range(4):
        started = time.monotonic()
        runs.append(detectors.detect(image))
        timings.append((time.monotonic() - started) * 1000)
    targets = runs[-1]
    counts = {kind: sum(target['kind'] == kind for target in targets) for kind in ('face', 'hand')}
    confidence = {kind: [round(target['confidence'], 4) for target in targets if target['kind'] == kind]
                  for kind in ('face', 'hand')}
    return dict(passed=all(any(target['kind'] == expected for target in run) for run in runs),
                expected=expected, counts=counts, confidence=confidence,
                decode_ms=round(decode_ms, 3), inference_first_ms=round(timings[0], 3),
                inference_warm_mean_ms=round(statistics.mean(timings[1:]), 3),
                inference_warm_max_ms=round(max(timings[1:]), 3), iterations=len(runs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assets', required=True, type=Path)
    parser.add_argument('--face-image', required=True, type=Path)
    parser.add_argument('--hand-image', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    report = dict(passed=False, architecture=platform.machine(), python=platform.python_version(),
                  execution='offline CPU; public fixtures; no device sensors', tests={})
    try:
        started = time.monotonic()
        detectors = Detectors(args.assets)
        report.update(load_ms=round((time.monotonic()-started)*1000, 3),
                      opencv=detectors.cv.__version__, numpy=detectors.np.__version__,
                      opencv_threads=detectors.cv.getNumThreads(),
                      opencl=bool(detectors.cv.ocl.useOpenCL()))
        for label, path, expected in [('face_fixture', args.face_image, 'face'),
                                      ('palm_fixture', args.hand_image, 'hand')]:
            report['tests'][label] = verify(detectors, path, expected)
        report['passed'] = all(test['passed'] for test in report['tests'].values())
    except Exception as error:
        # Third-party errors can contain filenames/data; record only the class.
        report['error'] = type(error).__name__
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, separators=(',', ':')))
    return 0 if report['passed'] else 1


if __name__ == '__main__': sys.exit(main())
