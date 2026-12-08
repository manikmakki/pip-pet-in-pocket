# Pip

An experimental pocket companion: expressive eyes, responsive touch, a breathing
purr, and small reactions to the world around it. Conversation and practical
help live behind the companion's face, rather than replacing it.

**The Fairphone 4 running Ubuntu Touch 24.04-1.6 remains the full reference implementation.** This is a
foreground prototype, installed as user-owned files and an app-drawer launcher.
It is not a production release or a Click package. A native Android development
app now builds and runs on the OnePlus IN2017; full Fairphone parity remains
in progress under [ADR-4](docs/adr/adr-4-implementation.md).
The earlier Raspberry Pi implementation is no longer included.

![Pip’s original procedural expressions](docs/images/face-demo.gif)

## What works

- A procedural face with smooth gaze, blinks, expressions, and immediate petting,
  tap, hold, and double-tap reactions. Physical touch takes priority over the model.
- Persistent character identity and learned touch preferences, without needs
  meters or penalties for leaving Pip alone. Experience-shaped activity habits
  and contextual gentle-touch timing are installed for evaluation; see
  [ADR-3 implementation](docs/adr/adr-3-implementation.md).
- Sensor-driven light/movement episodes with calibration, quiet controls, and
  bounded local reactions. A settled room need not produce any commentary.
- Tunable petting haptics, with a separate Motor Lab. The preferred breathing
  defaults are **24.5 Hz peak, 3.7-second breaths, and 100% depth**.
- An experimental, default-off nonverbal voice with original local F utterances
  for petting, sustained brightening, unusual movement and occasional anonymous face arrival.
  Automatic English lines are silent;
  hold-to-talk and camera conversations retain speech. See
  [voice controls and trial defaults](docs/INTERACTIONS.md#experimental-nonverbal-voice).
- A touch-revealed settings overlay with persistent passive-vision opt-in and
  existing purr controls. Local face/palm detection drives contextual gaze,
  face habituation/return glances and continuous hand attention until contact or
  detection loss. Live capture and lifecycle checks are verified. The user has
  accepted face/hand responses and transitions into petting, thinking and talking;
  precise gaze calibration remains deferred.
- Occasional local firefly catching, pebble tidying and ball play, with actual
  object state, geometric actions and interruption/resumption. Independent play
  defaults on with a remembered off switch. Contextual F calls accompany some
  discoveries, misses, bounces and completions. No model or sensor access is
  required; pacing and listening comfort remain under physical review.
- Push-to-talk with local Vosk recognition and Piper/eSpeak synthesis, connected
  to a configurable OpenAI-compatible model server.
- Explicit camera conversations: “What's this?” opens the rear camera; follow-up
  conversation can listen hands-free until the view closes. Fresh images are
  requested by intent, rather than captured on every conversational turn.
- Device-local DDGS web search and bounded page reading, with visible source links
  and a thought-bubble transition. Provider availability is best effort.

The face, touch, sensing, recognition, synthesis, and local fallback behavior run
on the phone. The LLM/vision model currently runs on a separate reachable server.
Model or network failure leaves the local companion available.

## Build and try

Use an Ubuntu 24.04-compatible x86_64 workstation and an unlocked, developer-mode
phone connected through ADB. See [Build and deployment](docs/BUILD.md) for
workstation prerequisites, configuration, paths, and recovery.

The checked-in [example configuration](companion/fairphone/config.example.json)
lives under `companion/fairphone/`. Copy it to the ignored `config.local.json`
in that directory and set your model URL/ID.

```sh
cp companion/fairphone/config.example.json companion/fairphone/config.local.json
# Edit the model URL and model ID in config.local.json first.
sh companion/fairphone/prepare-phone-build.sh
sh companion/fairphone/build-phone.sh
python3 companion/fairphone/prepare-foundation.py
python3 companion/fairphone/pip-phone.py install
python3 companion/fairphone/pip-phone.py start
```

Open **Pip** from the phone's app drawer. Pet the face, or hold **Hold to talk**.
For Motor Lab, build and install it separately using the same guide. No compiler
or development packages are installed on the phone.

## Scope and compatibility

| Environment | Current status |
| --- | --- |
| Fairphone 4, Ubuntu Touch 24.04-1.6, ARM64 | Tested app target; Python 3.12.3, working camera/audio/sensors |
| Other Ubuntu Touch phones or releases | Untested; Qt camera, audio, feedback, and sensor behavior may differ |
| postmarketOS / desktop Linux | Shared behavior code is reusable; frontend, audio, and device integration need adaptation |
| Android | [Native development build](companion/android/README.md): face/touch, shared learning, atomic checkpoints, three independent activities, purr, nonverbal output, environmental sensing and opt-in local face/palm/sound awareness run on OnePlus IN2017, Android 13; offline recognition and Amy/eSpeak synthesis also support live hold-to-talk and owned speech playback; model/director conversation, physical evaluation and full parity remain in progress under [ADR-4](docs/adr/adr-4.md) |
| iOS | No native app or supported build path included |
| Background / locked-screen operation | Out of scope; camera/listening ends when the app loses foreground activity |

Presentation has measured near 60 fps on the tested phone. Camera preview timing
is lower and reported separately. These are experimental measurements, not
portability, battery-life, thermal, or recognition-accuracy guarantees. See
[Validation and limitations](docs/VALIDATION.md).

The experimental [visual-awareness build](docs/PERCEPTION.md) targets a portrait
phone cradle. Passive vision and sound awareness each start disabled. Optional
sound awareness has synthetic and mocked ownership coverage; its real microphone
thresholds and self-noise handling remain unverified.

## Documentation

| Guide | Contents |
| --- | --- |
| [Build and deployment](docs/BUILD.md) | Prerequisites, model configuration, runtime assembly, installation, recovery |
| [Interaction and tuning](docs/INTERACTIONS.md) | Touch, camera, search, environmental reactions, purr controls and backend limits |
| [Architecture and data](docs/ARCHITECTURE.md) | Face/mind/voice ownership, attention, cancellation, IPC, persistence and privacy |
| [Validation and limitations](docs/VALIDATION.md) | Reproducible tests, measured results, platform evidence, remaining work |
| [Foreground visual awareness](docs/PERCEPTION.md) | Settings, local detectors, contextual gaze, privacy, and remaining physical review |
| [Android and embodiment independence (ADR-4)](docs/adr/adr-4.md) | Proposed native Android architecture, OnePlus IN2017 inventory, staged parity and character migration |
| [Acknowledgements](docs/ACKNOWLEDGEMENTS.md) | Design influences, upstream guidance, runtime/model provenance and licensing |

Source lives in `companion/`: shared behavior and the face core, plus the Ubuntu
Touch app in `companion/fairphone/`. Tests and replay fixtures stay with source;
binaries, downloaded models, device captures, private configuration, and raw
experimental reports are excluded from Git.

## Acknowledgements

Pip's design draws on Vector/Cozmo's expressive face behavior, rabbit r1's
voice-and-camera interactions, Tamagotchi's companion premise, and
[TamAGI](https://github.com/manikmakki/TamAGI)'s continuity and agency experiments.
Pip uses its own face renderer, expressions, and animation track; no stock Vector
animations or Rabbit software are bundled. [Credits and source links](docs/ACKNOWLEDGEMENTS.md)
distinguish inspiration from runtime dependencies.

## License

Pip's original source is licensed under the **GNU Affero General Public License
v3.0 (AGPL-3.0)**. Dependencies and models retain their own licenses; see
[Acknowledgements and provenance](docs/ACKNOWLEDGEMENTS.md) for details.
