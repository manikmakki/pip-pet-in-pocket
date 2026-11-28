# Acknowledgements and provenance

[README](../README.md) · [Architecture](ARCHITECTURE.md) · [Build](BUILD.md)

## Ideas that shaped Pip

| Influence | What we took from it |
| --- | --- |
| Anki's Vector and Cozmo | Expressive eye silhouettes, gaze, blinks, smooth parameter-driven transitions, and the feeling of a reactive character |
| rabbit r1 | A compact voice-first interaction with an explicit camera mode for asking about the world; useful actions remain behind Pip's companion surface |
| Tamagotchi | The pleasure of a small persistent digital companion; Pip deliberately avoids maintenance pressure and punishment for absence |
| [TamAGI](https://github.com/manikmakki/TamAGI) | Continuity/agency experiments and the World Thread idea: opportunities can lead to action, observation, silence, or rest rather than waiting only for a user prompt |

Vector's public [procedural-face implementation](https://github.com/digital-dream-labs/vector/blob/main/cannedAnimLib/proceduralFace/proceduralFace.cpp)
and [animation tooling](https://github.com/digital-dream-labs/vector-animations-build)
were consulted during exploration. Pip's renderer, expressions, and greeting
track are authored here; no stock Vector animation, downloaded upstream face
source, or asset importer is part of the repository/build. Those upstream
materials have their own terms, linked from their repositories. Attribution does
not grant permission to reuse their assets.

Rabbit's [interaction guide](https://dlam.rabbit.tech/support/article/use-rabbit-r1)
provides context for push-to-talk and an explicit vision mode. Pip does not use
Rabbit software, APIs, branding, or its action-model implementation. TamAGI's
[World Thread design](https://github.com/manikmakki/TamAGI/blob/main/docs/household-world-thread.md)
is a conceptual reference; Pip's sensor episodes, attention runtime, and
relationship learning are implemented in this project. These acknowledgements do
not imply affiliation or endorsement by the referenced projects or companies.

## Platform guidance

- [UBports](https://docs.ubports.com/) and the [Fairphone 4 device port](https://devices.ubuntu-touch.io/device/fp4/)
  provide the phone OS and hardware integration on which this proof depends.
- Qt's [Quick window lifecycle](https://doc.qt.io/archives/qt-5.15/qquickwindow.html)
  and [painted-item API](https://doc.qt.io/archives/qt-5.15/qquickpainteditem.html)
  informed animation/presentation timing and its measurement boundary.
- The [QtFeedback actuator API](https://ubports.gitlab.io/docs/api-docs/qtfeedback/qfeedbackactuator.html)
  and the installed [HFD feedback backend source](https://gitlab.com/ubports/development/core/hfd-service/-/blob/e26cfb/qt/feedback-plugin/hfd_feedback.cpp)
  informed capability probing and bounded duration requests. Capability flags do
  not establish perceptible amplitude control on this device.

## Runtime dependencies and models

These are dependencies, rather than design inspiration. The source repository
contains manifests/download references, not the extracted binaries or weights.

| Component | Use / upstream |
| --- | --- |
| Qt 5 / QtMultimedia / QtSensors / QtFeedback | Native window, camera, sensing, vibration; supplied by the tested OS |
| [Vosk](https://github.com/alphacep/vosk-api), small English 0.15 model | On-device CPU speech recognition; pinned runtime 0.3.45 |
| [Piper](https://github.com/OHF-Voice/piper1-gpl), Amy-low voice | Local neural speech; pinned Piper 1.8.0, model card retained in the assembled runtime |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) and NumPy | CPU neural voice dependencies |
| [eSpeak NG](https://github.com/espeak-ng/espeak-ng) | Local fallback synthesis |
| [DDGS](https://github.com/deedy5/ddgs), primp, lxml, click | Device-local retrieval and bounded HTML reading |
| Python, PulseAudio tools, UPower, Lomiri/libhybris | Existing OS runtime/services |

The complete pinned downloaded set and SHA-256 values are in
[foundation-manifest.json](../companion/fairphone/speech-assets/foundation-manifest.json)
and [web-manifest.json](../companion/fairphone/speech-assets/web-manifest.json).
Wheel metadata/license files remain in extracted runtimes, Debian packages carry
copyright notices, and the Amy-low MODEL_CARD is included. The public
[Vosk audio fixture](https://github.com/alphacep/vosk-api/blob/master/python/example/test.wav)
is for development verification and is excluded from phone installation.

## Licensing

Pip's original source is licensed under the **GNU Affero General Public License
v3.0 (AGPL-3.0)**. This project license does not replace the licenses of its
dependencies, models, or referenced upstream materials.

Dependency/model licenses remain independent: notably this pinned Piper package
identifies GPL-3.0-or-later, and the voice has its own model-card terms. Runtime
or model redistribution needs those component notices/requirements considered;
this source cleanup is not a bundled-binary distribution or a licensing audit.
