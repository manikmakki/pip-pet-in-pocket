# Validation and limitations

[README](../README.md) · [Build](BUILD.md) · [Architecture](ARCHITECTURE.md)

## Evidence and tested platform

Development measurements below were collected on **27 November 2026** using a
Fairphone 4 with Ubuntu Touch **24.04-1.6**, ARM64, Python 3.12.3. The system-image
tag was 24.04-1.6/build 7; `/etc/os-release` reported the underlying Ubuntu
24.04.5 LTS rootfs. This distinction avoids confusing the Ubuntu base with the
Ubuntu Touch release. It is not a claim of latest-version support.

Audio, both camera previews/capture, accelerometer/light callbacks, physical
touch, TTS/STT, local web retrieval, and remote model/vision transport worked on
that installation. Recognition and reasoning were demonstrated with real objects,
including a useful pantry/dinner suggestion; no accuracy benchmark was performed.

Raw reports, screenshots, diagnostic logs, original false assertions, and device
inventories remain local ignored artifacts. They can contain transcripts,
character IDs, host addresses, and device metadata. This guide preserves the
public measurement summary rather than publishing those records.

## Workstation regression checks

```sh
python3 companion/test-all.py
# Optional private report:
python3 companion/test-all.py --output local-artifacts/host-tests.json
python3 companion/replay.py all --output /tmp/pip-replays.json
python3 companion/fairphone/check-runtime.py --output /tmp/pip-smoke.json
```

The aggregate runner uses Python 3, Node.js, a host C++ compiler, and local Unix/
loopback sockets. It does not contact a phone/model or open a microphone. Its
Python suites cover continuity/storage, perception, activity/replay, environmental
episodes, model contracts/transport, web evidence, voice cancellation, and instance
locks. Node tests cover both purr generators. Native tests cover face behavior,
rendering, clipping, and phone contrast; address/undefined-behavior sanitizers are
used by the core test. LeakSanitizer is disabled for the original supervised
execution environment. Isolated simulation never trains a production character.

Replay scenarios are desk, wearable, repetition, touch, quiet, and recovery.
They have a controllable clock, explicit calibration, labelled simulated results,
and repeatable causal traces. They exercise selective attention, interruptions,
resumption, deadlines, unavailable/stale results, reconnection, and restart.
The former Pi-only display-handover tests were retired with that implementation;
shared service and phone behavior tests remain. After repository cleanup, all
**144 Python checks, 26 breathing-purr checks, 10 manual-pattern checks, and both
native test executables passed**. Both ARM64 targets also compiled from a clean
source-only snapshot using the prepared workstation toolchain/target libraries.

Optional visual preview generation uses Pillow:

```sh
python3 companion/preview-face.py
```

It creates ignored `companion/previews/` images and a GIF, using the shared face
core without accessing a device.

## Device tests

Hardware suites under `companion/fairphone/test-*.py` are not automatically run
by the host runner. They require the assembled ARM64 runtime and a working,
unlocked phone. Some open cameras/microphones, play synthesized speech, contact
the model, or vibrate. Read each runner's options before using it.

Stop installed Pip first (`pip-phone.py stop`), stage the runner and required
runtime beside one another under a private temporary directory, and use isolated
state/profile targets. Collect reports locally, delete the temporary staging,
and restore installed Pip (`pip-phone.py start`). Some runners restore the
installed app themselves; the shared instance lock prevents a second owner.
Do not use the production character directory for a simulated test.

Useful suites include `test-camera-session.py` (ten-minute camera/audio proof),
`test-camera-failures.py`, `test-haptics-failures-phone.py`, `test-web-phone.py`,
`test-interactions-phone.py`, and the Motor Lab's phone tests. A narrowly filtered
HFD system-bus trace measured real motor calls separately from Qt API counters.
The stock app and ordinary tests require no sudo; tracing may need administrator
access. No password or device serial is embedded in the repository.

## Recorded results

These describe different feature milestones; they are not a benchmark rerun of
every subsequent tuning change. Qt touch timing ends at `frameSwapped` and
excludes compositor/panel latency. Preview frame delivery is a separate metric.

| Workload | App presentation | p95 frame interval | Physical-touch p95 | Camera preview |
| --- | --- | --- | --- | --- |
| Camera/voice/vision, 600.3 s | 59.30 fps | 17.11 ms | 32.66 ms, 238 samples | Rear ~16–17 fps; front ~19 fps |
| Mixed web/camera/speech, ~90 s | 59.58 fps by frame-count delta | 16.98 ms final metric | No physical samples | Not separately established in this run |
| Breathing-purr face/rear/front exercise, 120.55 s | 59.75 fps | 17.59 ms | 32.66 ms, 4,096 retained samples | Rear 9.97 fps; front 19.64 fps at phase end |

The ten-minute camera run completed ten controlled microphone exchanges without
extra playback-triggered replies. It recorded 50 intervals over 25 ms, including
capture/switching hitches. Image reuse and autofocus selection were checked in
later targeted refinements. Continuous focus is enabled in software; sharpness
at every distance/light level is not guaranteed.

Search plus page reading took **2.58–3.34 s** in a completed three-lookup run.
Full spoken turns took **19.8–33.2 s**, including server generation and playback.
Cancellation returned in 12.9 ms in that run. Model/server latency is not tuned
by this project. Camera workload snapshots were approximately 286 MiB RSS for
speech, 86 MiB for face/camera, and 27 MiB for mind.

A steady real-service motor trace measured requested/observed onset rates of
10/9.99, 15/15.00, 20/20.00, 25/25.02, and 30/29.31 Hz. All means were within 5%;
p95 absolute interval error was 2.39–2.84 ms at 10–20 Hz and 13.44–14.23 ms at
25–30 Hz. The API is not a real-time waveform generator.

After changing breathing from width to cadence, a 100%-depth eight-second trial
issued its first motor request after 9.85 ms and all 121 pulses were 9 ms. Mean
onset spacing was 94.6 ms in an early rising/trough window versus 41.6 ms near
the peak. Physical motor onset, amplitude, and spin-down were not measured.
The user preferred 24.5 Hz peak, 3.7 s, 100% depth, then explicitly applied that
profile. Disabled-feedback handling, reversion, selected values, saved learning,
and separate master preferences were verified.

## Portability and remaining limits

The tested frontend uses Qt Quick, QtMultimedia, QtSensors, QtFeedback/HFD,
Lomiri/Mir (`ubuntumirclient`), PulseAudio command-line tools, UPower D-Bus,
Python 3.12 ARM64 wheels, and `phablet` home paths. These dependencies are why a
working build is not automatically a supported port to another Ubuntu Touch
phone or release. The [UBports device page](https://devices.ubuntu-touch.io/device/fp4/)
is an upstream hardware reference, not evidence that Pip has been tested there.

Shared Python logic, replay fixtures, the C++ face core, and the pure purr
generator are reusable on other systems. postmarketOS/desktop Linux need new
presentation/audio/device integration and suitable dependencies. Android/iOS need
platform frontends; none is included. GPU graphics capability does not establish
available DSP/NPU inference. STT/TTS are CPU-based and no ML accelerator path was
validated. Model inference remains external in the current app.

Battery life, sustained thermals, cellular use, background/screen-off behavior,
full-duplex audio, wake words, face identity, autonomous camera monitoring,
separate object detection, durable visual/conversation memory, and general
external tools are unproven or deferred. Current operation is foreground only;
model answers and web evidence can be wrong. No signed store package or
production support commitment is implied.
