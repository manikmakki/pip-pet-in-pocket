# Build and deployment

[README](../README.md) · [Architecture](ARCHITECTURE.md) · [Validation](VALIDATION.md)

## Tested setup

The app was exercised on a Fairphone 4 with Ubuntu Touch **24.04-1.6**, stable
`24.04-1.x/arm64/android9plus`, build 7. Its root filesystem reported Ubuntu
24.04.5 LTS, with Python 3.12.3. This records the tested installation, not a claim
that it is the latest release. The phone must already have working OS camera,
microphone, speakers, sensors, and haptic services.

Build on an x86_64 Ubuntu 24.04-compatible workstation with `python3`, `adb`,
`apt-get`, `dpkg-deb`, and `tar`. Native host tests additionally need `g++`; purr
unit tests need Node.js. Vocal gain regressions also need the system `libpulse0`
library (already supplied by the phone's PulseAudio stack). Pillow and DejaVu Sans are optional for local visual
previews. Keep the phone unlocked, enable developer mode, authorize ADB, and
check `adb devices` before starting. If several devices are attached, select one
with `ANDROID_SERIAL` for preparation, and `--serial DEVICE_SERIAL` for the
installer/control commands.

The preparation scripts download/extract packages on the workstation, under
`/tmp`; they do not install a toolchain on the phone. Qt libraries are read back
from the connected phone, so the native build depends on that target runtime.
Downloading arbitrary current distribution packages is not a hermetic build;
Qt/ABI changes on another release need fresh verification.

## Model configuration

```sh
cp companion/fairphone/config.example.json companion/fairphone/config.local.json
```

Edit `llm_base_url` and `llm_model`. The URL must end at the server's compatible
API base, usually `/v1`, and be reachable **from the phone**. The example's
`127.0.0.1` means the phone itself after installation; replace it with your
reachable server address when hosting elsewhere. Set the exact model ID exposed
by your server. The director requests structured JSON-schema chat output; the
server/model must support that contract. Explicit camera conversations also
require an image-capable model and compatible multimodal chat input. Passive
face/hand perception runs locally and has no LLM requirement. The tested transport has no
API-key/authentication configuration.

`config.local.json` is ignored by Git. The assembler requires it unless an
explicit `--config FILE` is supplied, and copies it into the assembled runtime as
`config.json`. Runtime bundles therefore contain deployment settings even though
the public source tree does not. The ordinary request timeout is configurable;
vision requests have their own 25-second bound. There is no bundled LLM. An optional `"director": "none"` config setting disables
cognitive direction for local-behavior trials; the default is `"llm"`. Firefly
play remains available with the director disabled.

Character name, timezone, quiet hours, and temperament are in
[`personality.json`](../companion/personality.json). Environmental thresholds are
in [`environment-policy.json`](../companion/environment-policy.json).

## Build and assemble

Run from the repository root:

```sh
sh companion/fairphone/prepare-phone-build.sh
sh companion/fairphone/build-phone.sh
python3 companion/fairphone/prepare-foundation.py
```

The compiler extraction is controlled by `COMPANION_TOOLCHAIN_BASE` (default
`/tmp/companion-toolchain`); build scripts use `COMPANION_TOOLCHAIN` (default its
`root/` subdirectory). `PIP_QT_TOOLCHAIN` defaults to `/tmp/pip-qt-toolchain`.
Build output is `companion/build/phone-face` and `pip-guard`.

The assembler defaults to cache `/tmp/pip-foundation-cache` and output
`/tmp/pip-foundation-app`; `--cache`, `--output`, and `--config` override those.
It verifies pinned asset SHA-256 values from
[the speech manifest](../companion/fairphone/speech-assets/foundation-manifest.json)
and [the web manifest](../companion/fairphone/speech-assets/web-manifest.json), plus
[the vision manifest](../companion/fairphone/vision-assets/manifest.json),
extracts dependencies locally, and compiles the original greeting JSON track.
Vision's ARM64 OpenCV/NumPy wheels are extracted into `assets/vision/python`,
separate from neural voice dependencies. YuNet face and MediaPipe palm ONNX
models go into `assets/vision/models`; licenses and source provenance go into
`assets/vision/provenance`. The assembler includes `vision.py`, the shared
`visual_attention.py`, `acoustic.py`, and the local `independent.py` controller; the supervisor starts the vision worker
independently. Optional sound awareness uses the existing voice service and
PulseAudio recorder; it adds no downloaded recognition model.
Models, extracted packages, and compiled clips do not belong in Git.

The seven original F nonverbal WAVs are checked in under
[`vocal-assets/`](../companion/fairphone/vocal-assets/README.md). The assembler
verifies their supplied hashes and PCM format, then copies them unchanged to
`assets/vocal/` with their manifest, AGPL-3.0 license and offline DSP source.
Two separately recorded surprise derivatives (−0.5/+0.5 semitones) are also
verified against hashes, PCM metadata and the original master's provenance.
`vocal-assets/source/surprise_variants.py` regenerates these with Python's
standard library offline; pitch and duration change together. Phone playback
adds no synthesis dependencies.
They require no download, conversion or phone-side regeneration dependencies.
`asset-manifest.json` records these bundled masters separately as `local_files`.

## Install and operate

```sh
python3 companion/fairphone/pip-phone.py install --runtime /tmp/pip-foundation-app
python3 companion/fairphone/pip-phone.py start
python3 companion/fairphone/pip-phone.py status
python3 companion/fairphone/pip-phone.py text "Hello Pip"
python3 companion/fairphone/pip-phone.py stop
```

For a particular device, put `--serial DEVICE_SERIAL` before the subcommand.
Installation stops the existing app, uploads a staged replacement, retains one
previous runtime, and creates the **Pip** desktop launcher. It does not install a
boot service, Click package, system package, or compiler. The public speech
fixture is excluded from installation. Character data is separate and survives
runtime replacement. A first full runtime transfer is large; keep USB connected.

The launcher and audio/Qt platform paths currently assume the Ubuntu Touch
`phablet` user. Closing the window ends the session; reopening starts a new one.
The supervisor's shared lock prevents multiple active Pip/Motor Lab sessions.

Passive vision and sound awareness start disabled on a fresh profile. Touch the face to
reveal the settings gear, open **Pip settings**, and choose **Passive vision**.
Independent play defaults on; its `independent_enabled` toggle and the
`passive_vision` and `passive_acoustic` preferences persist in
`preferences.json` beside the haptics settings, not
in the character's learned state. Runtime replacement preserves these settings.
A green camera-awareness indicator remains visible while passive camera capture
is active; an amber sound-awareness indicator identifies optional microphone
capture. Capture pauses when Pip leaves the foreground or an explicit session
owns the relevant sensor. Sound awareness yields to push-to-talk and playback,
uses local onset detection without speech recognition, and retains no passive
recording. Its actual phone thresholds/self-noise rejection and microphone
handover still require separately opted-in validation; no passive microphone
was opened during the visual proof. See [Perception](PERCEPTION.md) for placement, controls, and
the distinction between local detection and optional conversation context.

## Motor Lab

```sh
sh companion/fairphone/build-motor-lab.sh
python3 companion/fairphone/install-motor-lab.py
```

Open **Pip Motor Lab** from the app drawer. It pauses normal Pip, owns the same
exclusive foreground lock, and restores Pip on exit. See
[Interaction and tuning](INTERACTIONS.md) before applying a profile. Tests with a
custom state directory cannot apply to production unless given an explicit
profile target. Applying or reverting is atomic and preserves disabled feedback.

## Phone files and recovery

| Location | Purpose |
| --- | --- |
| `~/.local/share/pip-companion/` | Replaceable runtime, models, configuration |
| `~/.local/share/pip-companion.previous/` | Previous installed runtime |
| `~/.local/share/applications/pip-companion.desktop` | App-drawer launcher |
| `~/.local/state/pip-phone/character/` | Character identity, learning, bounded activity state |
| `~/.local/state/pip-phone/calibration.json` | Sensor calibration, revalidated after restart |
| `~/.local/state/pip-phone/feedback.json` | Master haptics enabled/strength preferences |
| `~/.local/state/pip-phone/preferences.json` | Independent passive-vision/acoustic opt-ins and settings schema version |
| `~/.local/state/pip-phone/purr-profile.json` | Explicit breathing/original purr selection |
| `~/.local/share/pip-motor-lab/` | Optional lab runtime |
| `~/.local/state/pip-motor-lab/` | Separate manual settings and saved lab profile |
| `/run/user/<uid>/pip-live-*/` | Temporary sockets, captures, generated speech |
| `/tmp/pip-phone-app.log` | Supervisor output |

Restart Pip after editing the installed configuration. On a failed update,
stop Pip and restore the `.previous` runtime through ADB, or reinstall a known
working build; retain `~/.local/state/pip-phone/` to preserve learning. The last
session diagnostics are in `~/.local/state/pip-phone/last-session.json`.
A dead speech worker leaves the face available; restarting the app recovers it.
A missing or failed vision dependency similarly leaves ordinary companion
behavior available and reports detection as unavailable in settings.
No OS driver or audio-policy repair is part of this installer.

## Native Android development (ADR-4)

The Android build has a separate [build and testing guide](../companion/android/README.md).
It uses the Android SDK/NDK, Kotlin host and shared C++ core; the Ubuntu Touch
toolchain and installer above remain specific to the Fairphone reference.
The isolated Android development package currently provides character/face/touch,
atomic checkpoints, three independent activities, breathing-purr, nonverbal
output, foreground environmental light/motion sensing and opt-in local face/palm
and sound awareness. Offline recognition and Amy/eSpeak synthesis engines are
implemented and isolated-fixture tested. Live hold-to-talk and owned speech
playback share the existing audio owner. Model connection controls, a single
asynchronous HTTP worker and the live shared attention actor now supply validated
replies. Native camera sessions deliver requested RAM photos through that same
model worker and use local half-duplex follow-up listening through the sole
microphone/speech owners. State-dependent Interrupt and transient captured-photo
feedback are implemented. Native bounded web search/page reading, source links
and search presentation share the same deliberate conversation actor and speech
owners. Search-provider templates and the hash-pinned Java HTML parser are
packaged with their licenses; no Python or browser runtime is needed for lookup.
Approved audio assets, detector/recognition/voice models and official OpenCV/Vosk/ONNX Android
runtimes are verified/packaged by the build. The Android guide includes a one-time pinned
asset-cache bootstrap; subsequent offline builds do not download.
Follow the [parity ledger](adr/adr-4-implementation.md)
for the remaining work before everyday character migration.
