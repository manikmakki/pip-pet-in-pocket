# Local visual perception assets

`manifest.json` pins every downloaded byte by SHA-256. `prepare-foundation.py`
extracts the ARM64 Python wheels into `assets/vision/python` and copies models
into `assets/vision/models`; it does not install packages on the workstation or
phone. Wheel license notices remain with their extracted `.dist-info` trees.
The provenance directory and model licenses are copied into the runtime too.

## Runtime

- [opencv-python-headless 4.11.0.86](https://pypi.org/project/opencv-python-headless/4.11.0.86/):
  CPython 3.7+ stable ABI, Linux ARM64/glibc 2.17+. OpenCV's Apache-2.0
  license, wrapper MIT license, and bundled third-party notices are included in
  the wheel. Headless avoids GUI/Qt dependencies and camera ownership conflicts.
- [NumPy 2.2.6](https://pypi.org/project/numpy/2.2.6/): CPython 3.12 ARM64,
  Linux/glibc 2.17+, BSD-3-Clause with bundled library notices in the wheel.
  Vision uses its own interpreter process and dependency path; voice/TTS's
  separately pinned NumPy is unchanged.

## Detectors

Both models are from OpenCV Zoo commit
`48b10fa505aeb51fbd127fc60a5c660040e823b7`. Immutable download URLs, sizes, and
checksums are in the manifest.

- [YuNet 2023mar](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet)
  detects anonymous faces. The 232,589-byte ONNX is MIT licensed; see
  `YUNET-LICENSE`. The 2023 model is intentionally used with OpenCV 4.x;
  the newer 2026 export targets OpenCV 5.x's different engine.
- [MediaPipe palm detector 2023feb](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/palm_detection_mediapipe)
  detects palms as anonymous hand targets. The 3,905,734-byte ONNX and upstream
  preprocessing/SSD decoding example are Apache-2.0 licensed; see
  `PALM-LICENSE`. `vision.py` adapts the example, generates its 2,016 fixed SSD
  anchors procedurally, uses xywh boxes for OpenCV NMS, and discards landmarks.
  This is palm detection, not comprehensive gesture or full-hand-pose recognition.

Inference explicitly uses one OpenCV CPU thread, OpenCV DNN CPU, and no OpenCL.
Camera sampling and inference are capped at two frames/second, with a
latest-frame queue. Source JPEGs are limited to 60 KiB and 640 pixels per dimension, decoded
only in memory, and never sent to a model endpoint. Face boxes are scored at
0.75; palms at 0.65, followed by nonmaximum suppression.

Both models have run with isolated x86_64 wheels and on the Fairphone's ARM64
Python 3.12 runtime. Offline public face/palm fixtures passed on ARM64 with
confidence 0.92/0.8664 and approximately 401 ms CPU inference; this is execution
evidence, not a live-human accuracy benchmark. An isolated 120-second foreground
camera proof retained approximately 60 fps app presentation, with sampled
inference around 389–399 ms, worker RSS about 68.3 MiB, and worker CPU about
66.6% of one core. See [Perception](../../../docs/PERCEPTION.md) for the paired
baseline and limitations. Actual gaze alignment and reaching-hand behavior,
sustained thermal impact, and battery consumption remain unverified.
