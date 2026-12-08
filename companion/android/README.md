# Pip for Android — development

This is the native Android implementation of [ADR-4](../../docs/adr/adr-4.md).
Full Fairphone parity remains in progress; see the
[implementation ledger](../../docs/adr/adr-4-implementation.md).

Requires a JDK 21, Android SDK platform 36/build tools 36.0.0, NDK 28.2.13676358,
CMake 3.22 or later, Ninja, Python 3 and `dpkg-deb` on the Linux build host for asset preparation. Set `JAVA_HOME` and `ANDROID_HOME` to your local
installations. Gradle 9.4.1 and AGP 9.2.1 are pinned; AGP supplies built-in Kotlin.
Before the first build, cache the pinned official OpenCV/Vosk/ONNX Android runtimes,
native voice sources and unchanged reference model/data files (about 400 MB total). Normal builds verify cached bytes
and do not download:

```sh
python3 companion/android/prepare-vision-assets.py --download
python3 companion/android/prepare-speech-assets.py --download
python3 companion/android/prepare-tts-assets.py --download
python3 companion/android/prepare-web-assets.py --download
```

```sh
cd companion/android
./gradlew :app:assembleDebug
adb -s DEVICE_SERIAL install -r app/build/outputs/apk/debug/app-debug.apk
adb -s DEVICE_SERIAL shell am start -n org.pipcompanion.android.test/org.pipcompanion.android.MainActivity
```

The initial ABI is `arm64-v8a`, with minimum API 26 and target API 36. Only the
attached Android 13/API 33 OnePlus is the current physical validation target.
The test package has separate app-private storage. Camera access is optional and
requested by **Camera** or **Look around**. **Sound awareness** and deliberate
voice separately request microphone permission. Local recognition, Amy/eSpeak
speech, owned playback, configurable model replies and camera conversation with
automatic half-duplex follow-up listening, native bounded web search and source
presentation are implemented. Process-level web recovery, full tuning and
migration remain open.
No root, device shell runtime, Qt or
workstation connection is needed to run the app after installation.

Debug inspection (may expose future private context; keep output out of Git):

```sh
adb -s DEVICE_SERIAL shell run-as org.pipcompanion.android.test cat files/body-status.json
```

This replaceable diagnostic file includes character/development inspection but is
not a checkpoint. Portable profile/state are under app-private
`files/character/profile.json` and `files/character/state.json`, with a last-good
`state.json.bak`. Normal updates retain these files. Character migration remains
unfinished; keep the everyday Fairphone profile separate.

Host and device character checks:

```sh
python3 companion/test-core.py  # From the repository root; requires g++.
python3 companion/android/test-character-phone.py --serial DEVICE_SERIAL --storage-faults --output /tmp/pip-character-phone-report.json
```

The device runner only targets `org.pipcompanion.android.test`. It injects a
stroke, verifies persistence/restart, and optionally exercises reversible storage
faults and Unicode profile handling. The fault section restores the latest healthy
primary, backup and profile in a `finally` block. Use only the isolated development
profile; these are not everyday-character training or migration commands.

Independent firefly, pebble and ball activity now runs through the shared core
and native renderer. Objects occupy separate upper/lower strips. Android's draw
callback acknowledges submitted face/object frames; preparing pixels alone cannot
commit an action. Touch briefly suspends the world while keeping its objects
visible. Foreground loss abandons the transient world without offline work.

Touch the screen to reveal **Settings**, then choose **Independent play** or
**Keep screen awake**. Both choices persist separately from character learning.
Keep-screen-awake defaults off and is released when the Activity pauses; it does
not change Android's timeout or require a wake-lock service.

The device must be awake and unlocked for foreground tests. Use shorter stages
for command runners with execution limits (Pillow is needed for PNG validation):

```sh
python3 companion/android/test-play-phone.py --serial DEVICE_SERIAL --stage scenes --output /tmp/pip-play-scenes-report.json
python3 companion/android/test-play-phone.py --serial DEVICE_SERIAL --stage ordinary --output /tmp/pip-play-ordinary-report.json
```

The scene stage uses debug-only `pip_test_activity` launch fixtures, marks those
bouts simulated, and verifies that they do not train activity habits. The ordinary
stage waits for real pacing, native acknowledgement and durable learning. Both
restore prior keep-screen-awake and play choices through the ordinary controls
and leave the normal app running. Progress files are incomplete until the final
report and process exit establish success.

Touch purring uses the shared `core/purr.*` timing model on a separate Android
worker and finite vibrator pulses. It follows moving strokes, fades after release
or a 260ms stroke lease, and caps a continuous breathing bout at ten seconds.
Foreground loss, Settings and disable cancel output. Android's haptic feedback,
ringer and Do Not Disturb policy also gate requests. Motor feel still requires
physical evaluation on each device; a successful API call is not actuation proof.

**Touch purr** controls output. **Purr settings** exposes bounded breathing
parameters, motor strength, a 1.5-second preview and remembered apply/original
mode controls. These settings are separate from learned character state. The
full reference Motor Lab's hold/live-adjust workflow remains unfinished.

```sh
python3 companion/test-core-purr.py
python3 companion/android/test-haptics-phone.py --serial DEVICE_SERIAL --stage touch --output /tmp/pip-haptics-touch-report.json
python3 companion/android/test-haptics-phone.py --serial DEVICE_SERIAL --stage controls --output /tmp/pip-haptics-controls-report.json
python3 companion/android/test-haptics-phone.py --serial DEVICE_SERIAL --stage tuning --output /tmp/pip-haptics-tuning-report.json
```

The haptic device test uses injected touch on the isolated profile, temporarily
opens normal OnePlus Android13 **Haptics and tones** controls, and restores the
initial OS/app choices. The OEM UI selectors are device-specific. No protected
settings permission, root or microphone/camera access is used.

Nonverbal calls use the unchanged approved F-reference WAVs and two approved
surprise derivatives. **Nonverbal calls** starts off; **Call volume** remembers
a gain from zero (mute) to 50%, independently of Android's media volume. The
reference petting boost, softer activity/environment calls, quiet hours, duplicate
handling and global/source cooldowns live in `core/vocal.*`.

One Application-owned `AudioOutput` owns audio focus and static PCM playback.
It loads/verifies clips on its worker, checks current context before submission,
drops unavailable/stale/busy offers, and cancels on ownership loss. Focus gain
does not replay an old call. The native draw path supplies current activity
events; only the first real stroke of a held contact offers contentment. No
speech synthesis, automatic English or external model is used by this call path.
Environmental and visual-arrival producers share this owner. Optional sound
awareness now uses the same owner's microphone; deliberate speech remains open.

```sh
python3 companion/test-core-vocal.py
python3 companion/android/test-audio-phone.py --serial DEVICE_SERIAL --stage petting --output /tmp/pip-audio-petting-report.json
python3 companion/android/test-audio-phone.py --serial DEVICE_SERIAL --stage ownership --output /tmp/pip-audio-ownership-report.json
python3 companion/android/test-audio-phone.py --serial DEVICE_SERIAL --stage quiet --output /tmp/pip-audio-quiet-report.json
python3 companion/android/test-audio-phone.py --serial DEVICE_SERIAL --stage firefly --output /tmp/pip-audio-firefly-report.json
python3 companion/android/test-audio-phone.py --serial DEVICE_SERIAL --stage ordinary --output /tmp/pip-audio-ordinary-report.json
```

Activity stages also accept `pebbles` or `ball`, use isolated simulated scenes,
and verify that character habits do not learn from them. Each stage restores
the initial app preferences/profile. The `ordinary` stage waits for an unforced,
normally paced event and verifies durable native-acknowledged learning. Each leaves
the ordinary app running. The quiet stage temporarily exercises a calendar quiet
window in the test profile.
Global OS media volume is observed, never changed. Debug-only replaceable
`files/audio-status.json` records worker rendering/cancellation independently
of the Activity; it is not character memory. Playback-head/OS evidence does
not replace a physical listening check.

**Light and motion** defaults on, matching the Fairphone reference. Ordinary
`TYPE_LIGHT` and `TYPE_ACCELEROMETER` listeners run on a separate worker while
Pip is foreground, without a runtime permission. **Sensor status** shows unavailable,
learning or ready sources. Steady observations establish four robust baselines in
about 30 seconds; saved baselines need ten seconds of fresh steady revalidation.
Settings allows calibration to continue while blocking local reactions. Home,
disable and Activity loss unregister listeners and make facts unknown.

Real light/motion observations feed the shared perception/environment policies
and local face/call path. Pip's own purr masks dynamic motion evidence; room-light
changes and handling group into bounded episodes, with no character-learning hook.
The director consumes these same readings and factual episode wakes; it does not
capture or drain a second sensor stream.

Body-specific calibration lives in `files/body/calibration.json`, separately
file-locked and atomically checkpointed. A hardware-description signature prevents
transferring baselines to another body; corrupt/foreign calibration is preserved
before fresh calibration. No raw-sample history is persisted. Debug diagnostics
include bounded source/calibration/episode inspection.

Capture and receipt timestamps are distinct. Android can deliver the current
activation's last on-change value to a new listener; the first such old value is
explicitly cached. Later stale/duplicate captures are rejected. Observation order
uses receipt time, while `captured_at` and `capture_age_seconds` retain provenance.
An unchanged live light value may refresh cached health every two seconds; loss
of registered streams stops treating that cache as connected evidence.

```sh
python3 companion/test-core-environment.py
python3 companion/test-core-perception.py
python3 companion/test-core-sensors.py
# Requires the JDK and pinned Kotlin compiler cache from the Android build:
python3 companion/android/test-sensor-timing.py
python3 companion/android/test-sensors-phone.py --serial DEVICE_SERIAL --stage live --output /tmp/pip-sensors-live-report.json
python3 companion/android/test-sensors-phone.py --serial DEVICE_SERIAL --stage lifecycle --output /tmp/pip-sensors-lifecycle-report.json
python3 companion/android/test-sensors-phone.py --serial DEVICE_SERIAL --stage recovery --output /tmp/pip-sensors-recovery-report.json
```

Run device stages sequentially. They verify actual physical sensor delivery and
OS registration, calibration, source disable/Home/restart, independent purr masking,
and reversible body-store faults. They restore prior preferences; recovery also
restores the original calibration/policy. They never inject simulated sensor
readings into production or edit the character checkpoint. Physical room/handling
stimuli, sensor quality and sustained resource use remain separate checks.

**Look around** starts off and has separate informed opt-in and Android camera
permission gates. The front camera supplies bounded YUV frames near the reference
320-pixel scale. Local CPU YuNet face and MediaPipe palm detection share one
Application-owned Camera2 adapter; there is no preview, recording or external
inference. Rotation and front-camera mirroring are applied before normalized
geometry reaches the shared visual policy. Geometric tracks are anonymous and
transient, with no biometric identity or character-learning API.

Capture and inference use separate workers. Two ImageReader buffers, one newest
input and one newest result bound queues; analysis samples at most twice/second.
Late inference, old capture generations and pre-interaction frames cannot obtain
face ownership. Touch, Settings, foreground loss, disable and exclusive interaction
take priority. Local model failure releases camera capture. Re-enabling starts a
fresh capture generation, and unknown time never establishes arrival absence.
Approved arrival calls use the existing audio owner's default-off/quiet/cooldown
policy and need actual accepted face attention.

Detector failures revoke only the passive generation that produced them. A late
load/inference error cannot close a newer explicit preview or discard its photo.
Failed passive sensing becomes unavailable with its opt-in/permission retained;
explicit photos and local speech still work. Relaunch reloads the detector.
The dedicated failure proof uses real camera frames and native models, keeps
external inference off, and changes no saved preference:

```sh
# Both awareness choices and calls enabled; camera/microphone grants already present:
python3 companion/android/test-vision-failure-phone.py --serial DEVICE_SERIAL --case all --output /tmp/pip-vision-failure-report.json
```


The build verifies OpenCV 4.12.0's official AAR and extracts only ARM64 runtime
and headers; Java OpenCV classes and Linux Python wheels are unused. A single
pinned NDK shared libc++ runtime serves the face/OpenCV libraries. Vosk's official
runtime supplies its own statically linked dependencies behind a C API. Official SDK/model
licenses and runtime provenance are included in the APK. The reference's two
ONNX models are unchanged. The runtime difference from Fairphone OpenCV 4.11 is
covered by isolated execution fixtures, not assumed to prove equal live accuracy.

```sh
python3 companion/test-core-visual.py
# Public upstream fixtures only; Pillow and ffmpeg are required:
python3 companion/android/prepare-vision-fixtures.py --output /tmp/pip-vision-fixtures
python3 companion/android/test-vision-phone.py --serial DEVICE_SERIAL --stage fixtures --fixtures /tmp/pip-vision-fixtures --output /tmp/pip-vision-fixtures-report.json
python3 companion/android/test-vision-phone.py --serial DEVICE_SERIAL --stage live --output /tmp/pip-vision-live-report.json
python3 companion/android/test-vision-phone.py --serial DEVICE_SERIAL --stage lifecycle --output /tmp/pip-vision-lifecycle-report.json
```

Run device stages sequentially on the isolated development profile. The fixture
stage uses a debug-only entry point on the exact production detector; its results
cannot reach production attention, arrivals or learning. Live/lifecycle stages
enable the feature through consent/permission controls, check real local capture
and OS ownership, then restore preferences and initial camera permission through
normal Android Settings. OEM English UI labels are device-specific. No camera
image is saved, pulled or uploaded. Aggregate fixture reports and bounded debug
status contain counts/timing, never frames or landmarks. Physical gaze alignment,
reaching-hand behavior, arrival listening, competing-camera failures and sustained
resources remain separate evaluation requirements.

For a detector geometry/score comparison against the unchanged Fairphone Python
preprocessing, use isolated host reference wheels (they are not Android runtime
dependencies):

```sh
python3 -m venv /tmp/pip-vision-reference-env
/tmp/pip-vision-reference-env/bin/pip install opencv-python-headless==4.11.0.86 numpy==2.2.6
/tmp/pip-vision-reference-env/bin/python companion/android/compare-vision-reference.py --fixtures /tmp/pip-vision-fixtures --output /tmp/pip-vision-reference.json
python3 companion/android/test-vision-phone.py --serial DEVICE_SERIAL --stage fixtures --fixtures /tmp/pip-vision-fixtures --reference /tmp/pip-vision-reference.json --output /tmp/pip-vision-fixtures-report.json
```

Reference comparisons verify fixture hashes, target kinds/counts, normalized box
coordinates and scores. Only this isolated public-fixture report includes target
rectangles; production diagnostics omit them. Frames and landmarks are never
part of the report. This does not replace a physical gaze/hand evaluation.

## Local speech recognition foundation

The Android adapter uses official Vosk 0.3.75 ARM64 and the unchanged
`vosk-model-small-en-us-0.15` from the Fairphone manifest. The Android runtime has
16 KB ELF load alignment, unlike the older 0.3.47 AAR considered initially.
Only the stable C API is used; no JNA, Android speech service, network or Linux
binary is packaged. Runtime/header hashes and notices are pinned in
[`speech-runtime.json`](speech-runtime.json). Binary alignment is checked; actual
16 KB-device execution remains untested.

An independent speech worker lazily validates/extracts the public model into
replaceable app-private code cache. Every model file is hashed before reuse;
missing/corrupt cache is rebuilt from the verified packaged archive, separate
from character storage. Decoder input is mono 16 kHz s16le, bounded to 15 seconds
per utterance. Streaming accepts at most 250 ms per submission and decodes in
125 ms pieces, matching the reference. Results/partials are bounded to 1,000
Unicode codepoints. Monotonic tokens prevent cancellation from reviving an old
utterance; checks between native decoding blocks discard cancelled results.

The decoder foundation is now used by live push-to-talk through the existing
audio owner and conversation path described below, including automatic local
camera-session follow-up listening.
The current speech worker never acquires a microphone, plays output, applies a
face intent or changes character learning. Production transcript diagnostics
are absent. Only explicitly requested debug public-fixture reports contain text.

To compare against unchanged `fairphone/speech.py`, prepare a separate host Vosk
0.3.45 runtime containing `runtime/libvosk.so` and
`runtime/vosk-model-small-en-us-0.15/`. The host wheel must match the workstation
ABI; it is verification-only and is never packaged in the app. Use the same
verified model archive cached by `prepare-speech-assets.py`. Then run:

```sh
python3 companion/android/prepare-speech-fixture.py --download --output /tmp/pip-speech-fixtures
python3 companion/android/compare-speech-reference.py --runtime /tmp/pip-speech-reference --fixture /tmp/pip-speech-fixtures/test.wav --output /tmp/pip-speech-reference.json
python3 companion/android/test-speech-phone.py --serial DEVICE_SERIAL --fixtures /tmp/pip-speech-fixtures --reference /tmp/pip-speech-reference.json --output /tmp/pip-speech-report.json
```

Run device tests sequentially with both passive awareness opt-ins off. The proof
stages the pinned upstream public recording in app cache and never opens a
microphone or requests permission. Thirteen decoder cases cover batch/stream
agreement, partials, empty input, odd/oversized/cumulative limits, cancellation
before/during recognition and fresh-token recovery. The runner repeats the proof
after process restart and deliberate public-model cache corruption, verifies OS
microphone inactivity, preserves identity/preferences/permissions and removes
the fixture. This establishes the decoder path on the Android 13 OnePlus; it is
not a live microphone accuracy or full conversation test.

## Amy/Piper and eSpeak synthesis foundation

`LocalVoice` follows the Fairphone's bounded, offline voice path: the unchanged
Amy-low model/configuration, Piper 1.8.0 phonemization and per-sentence peak
normalization, single-threaded CPU ONNX Runtime 1.32.0, and eSpeak-ng 1.51 en-us at
155 WPM when the primary cannot load or synthesize. Input is limited to 400
Unicode codepoints, including supplementary characters. Primary PCM is mono
16 kHz; fallback PCM is mono 22.05 kHz. The adapter also bounds output to 300
seconds per utterance; the fallback retains its eight-second synthesis deadline.
Cancellation consumes an utterance token, drops cancelled output and never
selects the fallback to speak a cancelled request.

The two eSpeak versions are built from pinned source into separate native
libraries with private symbols: Piper uses its exact phonemizer commit and wheel
data, while the fallback uses 1.51 and the original compiled dictionaries.
The old SpeechPlayer dependency builds as C++11; Pip's adapters remain C++17.
The status-returning eSpeak initialization API avoids its default `exit(1)` path.
ONNX Runtime telemetry is explicitly disabled. The primary uses the official
Android AAR's native C/C++ API, without Java wrapper classes or Python. Linux
wheels/deb packages provide verified data/notices only. Build provenance and
upstream notices are in [`tts-runtime.json`](tts-runtime.json) and `licenses/tts/`.

Primary/fallback data caches are independently validated and repairable. The
engines return RAM PCM, with no microphone, AudioTrack, face or character access.
They now run in the separate `:speech` bound-service process through the broker
below. The live conversation path adds speaker/focus and turn ownership outside
these engines; the wider failure/resource matrix remains open. Neither engine uses Android's
TTS service or a network voice.

The explicit debug proof exports only fixed public synthesized speech. It checks
eight phoneme/ID vectors (punctuation, numbers, Unicode, raw phonemes and Python
whitespace behavior), normal/fallback output, simultaneous-library independence,
input limits, actual native-active cancellation/recovery, real missing-model
fallback and engine reopening. The runner repeats it across process restart and
corrupt-cache repair, preserves identity/preferences/permissions and removes the
public WAV files from the app. No device speaker or microphone is opened.

Prepare an isolated **host ABI** reference runtime shaped as expected by
`fairphone/speech.py`: `neural/python`, `neural/model` and `tts`. Use the exact
Fairphone Piper Python modules/data with the host 1.8.0 bridge, host ONNX Runtime
1.32.0 and matching wheels, and host eSpeak 1.51+dfsg-12build1 with the unchanged
compiled dictionary data. Host libraries are verification-only. Then run:

```sh
python3 companion/android/compare-voice-reference.py --runtime /tmp/pip-tts-reference --output /tmp/pip-voice-reference.json --audio-output /tmp/pip-voice-reference
python3 companion/android/test-voice-phone.py --serial DEVICE_SERIAL --reference /tmp/pip-voice-reference.json --output /tmp/pip-voice-report.json
# Optional additional comparison through unchanged Vosk 0.3.45:
python3 companion/android/test-voice-phone.py --serial DEVICE_SERIAL --reference /tmp/pip-voice-reference.json --reference-audio /tmp/pip-voice-reference --recognition-runtime /tmp/pip-speech-reference --output /tmp/pip-voice-report.json
```

Run device tests sequentially with passive camera, sound awareness and nonverbal
calls off. The runner verifies the installed APK fingerprint. Public reference/
Android transcripts are compared as recognizer outputs, including existing
fallback recognition errors; this is not a physical voice-quality rating.
The development APK is currently approximately 197 MB, with additional verified
model/data cache storage. Sustained memory, power, thermal and frame costs remain
part of the full-device evaluation.

## Speech process broker

The Application's `SpeechWorker` is now a main-thread client broker. An unexported
bound `SpeechEngineService` runs the native recognizer and voices in `:speech`.
The remote Application skips all character, checkpoint, calibration, hardware
and face owners. `libpip_recognizer` is separate from the renderer library;
Vosk/ORT/eSpeak are not loaded in the face process. Both processes share the app
UID for verified model-cache access; this is fault containment, not a separate
security sandbox.

The client supports prepare, bounded batch recognition, streaming begin/feed/end
and synthesis. One operation may be in flight; a streaming utterance keeps its
token across feed requests. Binder carries bounded input/metadata. Larger output
crosses a reliable RAM pipe, in atomic 4 KiB writes, capped at 300 seconds of mono
PCM. No speech file is created by production requests. Native engine work runs
on its own remote worker while a separate control thread handles leases.

Body ownership, request IDs, binding epochs and process-instance IDs gate results.
The main view supplies fresh foreground/focus/Settings authority every 100 ms;
500 ms source gaps revoke work. The service requires a lease no more than 750 ms
ahead, rejects expired renewals and terminates when its owner disappears. Clocks
include device suspend. Jobs also have finite client deadlines. Cancellation,
Settings/Home, binding death and timeout discard output and close the worker;
the next explicit request gets a fresh instance. Foreground return alone neither
rebinds nor replays a job. Idle unhandshaken startup is bounded to 1.5 seconds.

The debug broker proof uses only the pinned public Vosk recording and fixed
synthetic speech. It exercises real batch/streaming IPC, Amy output, more than
one megabyte of fallback PCM, a genuinely received reply held across cancellation,
a five-second native stall, independent service-lease expiry and native SIGABRT.
The face PID/body remain unchanged and real touch remains responsive. OS library
inspection uses executable APK offsets with the loaded face library as a positive
control; raw filename matching is insufficient for direct APK mappings.

```sh
python3 companion/android/prepare-speech-fixture.py --download --output /tmp/pip-speech-fixtures
# Prepare the unchanged host Vosk reference as described above:
python3 companion/android/compare-speech-reference.py --runtime /tmp/pip-speech-reference --fixture /tmp/pip-speech-fixtures/test.wav --output /tmp/pip-speech-reference.json
python3 companion/android/test-speech-broker-phone.py --serial DEVICE_SERIAL --fixtures /tmp/pip-speech-fixtures --reference /tmp/pip-speech-reference.json --output /tmp/pip-broker-report.json
```

The runner also checks Settings/Home teardown, no background restart/replay,
external service rejection, unchanged identity/preferences/permissions, and
removes public fixtures. Existing recognition/voice proof entry points use this
same remote process. Tests run sequentially on the isolated profile with passive
camera, sound awareness and nonverbal calls off. They do not open the microphone
or speaker. These injections establish the tested speech-worker failure paths;
memory pressure, whole-app/platform freezes, other native components and sustained
power/thermal/frame behavior remain separate work. The live audio slice below
uses this broker for model/director and camera turns, including automatic
camera-session listening.

**Sound awareness** is an independent default-off opt-in with Android microphone
permission. An amber indicator appears only while authorized capture is active.
It detects local sound changes, without speech/sound recognition, direction,
recording or model/network use. The shared acoustic policy retains the original
warm-up, adaptive floor, onset/hysteresis, cooldown and bounded habituation. The
local response is the original short curious expression, tilt and blink, preserving
gaze. Physical touch and higher-priority face behavior can reject it silently.

`AudioOutput` owns the only microphone-acquisition path as well as speaker output.
Its private `AcousticCapture` reads mono 16 kHz s16le nonblocking into bounded RAM
scratch buffers, discards delayed input and uses hardware timestamps when available.
The worker never writes PCM or a transcript. Settings, disable, foreground loss,
Android mute/silencing, explicit work and Pip's own output pause capture. Playback
starts only after recorder teardown succeeds; failed teardown prevents another
capture owner. The haptic worker publishes suppression before each motor request.
Settling is followed by fresh acoustic warm-up, with no queued sound replay.

A separate watchdog can stop that same recorder when its foreground/consent lease
or audio-worker renewal expires (500 ms, checked every 25 ms). It never opens a
second recorder or mutates the core. This proves worker-thread stall handling;
whole-process freeze and unresponsive platform-call behavior are separate failure
cases, not established by that proof. Main-thread reflex ownership rejects old
generations, interaction revisions, stale or simulated events. The Application
retains the local response interval across transient bodies. The main Activity
uses one launcher task, and old bodies cannot drain another audio owner's events.

```sh
python3 companion/test-core-acoustic.py
python3 companion/android/test-acoustic-phone.py --serial DEVICE_SERIAL --stage live --output /tmp/pip-acoustic-live-report.json
python3 companion/android/test-acoustic-phone.py --serial DEVICE_SERIAL --stage lifecycle --output /tmp/pip-acoustic-lifecycle-report.json
python3 companion/android/test-acoustic-phone.py --serial DEVICE_SERIAL --stage guard --output /tmp/pip-acoustic-guard-report.json
python3 companion/android/test-acoustic-phone.py --serial DEVICE_SERIAL --stage ownership --output /tmp/pip-acoustic-ownership-report.json
```

Run stages sequentially on the isolated development profile. They exercise actual
PCM delivery and OS microphone attribution, saved disable, Settings/Home release,
fresh return, independent worker-stall expiry and real touch-triggered playback
exclusion. The guard uses a debug-only package-scoped broadcast, with assertions
that the same foreground capture owner remains opted in during the stall. No
release receiver exists. These are hardware ownership checks, not a physical
room-onset/false-positive evaluation. Each stage restores original preferences and
microphone permission through ordinary OnePlus Settings. The playback stage
respects current quiet hours and never raises Android media volume.


## Live hold-to-talk and spoken output

Hold to talk deliberately captures an utterance; release submits it to local
Vosk. Cancel, face touch, Settings and leaving the app revoke the session. Android
microphone permission is requested separately from default-off sound awareness;
granted permission requires a fresh hold. Accessibility activation offers a
start/stop toggle, with the same automatic recording limit. Full TalkBack review
remains required.

The sole audio owner now handles both passive sensing and deliberate speech.
Utterances stay in RAM, mono 16 kHz s16le, bounded to 12 seconds/384000 bytes;
holds below 100 ms are discarded. Amy/eSpeak PCM returns from the remote speech
service to the same owned AudioTrack, using 0.75 gain and ordinary transient
media focus. System volume is never changed. Nonverbal calls may remain off.
Separate foreground/worker watchdogs can stop capture or pause speech when
renewal expires; whole-process and platform freezes are separate open risks.

Replies now use the shared attention actor and configurable model connection.
An unconfigured or failed connection uses the Fairphone's existing fallback.
Camera conversation uses the same reply and playback path, with automatic local
streaming recognition between replies. Web conversation remains unfinished.
This APK remains a fresh test character, not an everyday replacement.

```sh
python3 companion/android/test-conversation-phone.py --serial DEVICE_SERIAL --fixtures /tmp/pip-speech-fixtures --output /tmp/pip-conversation-report.json
```

Run tests sequentially with passive camera, sound awareness and nonverbal calls
off. Unlike the engine-only proofs, this test opens the real microphone during
deliberate holds and plays fixed public speech. Room PCM/text is never printed,
written or sent to a network. The public Vosk fixture exercises ASR, offline
reply, synthesis and actual output. The runner checks the installed APK hash,
short/normal/automatic release, Home cancellation/no replay and stalled audio
worker leases. It preserves identity/preferences, restores original microphone
permission through ordinary Android Settings, and removes its public fixture.


## Portable attention actor and JNI proof

The Android library now includes the shared attention actor and director contract.
The fixture entry point below exercises isolated actors; the application also
uses this core for live model scheduling and deliberate conversation.

```sh
python3 companion/test-core-attention.py
python3 companion/android/prepare-attention-fixtures.py --output /tmp/pip-attention-fixtures
python3 companion/android/test-attention-phone.py --serial DEVICE_SERIAL --fixtures /tmp/pip-attention-fixtures --output /tmp/pip-attention-report.json
```

The host suite compares 1008 full state snapshots with unchanged
Fairphone Python. The device runner compares 13 public timelines/212 snapshots
through the compiled ARM64 JNI bridge, including stale results, timeout/single
worker ownership, offline restoration, source facts, quiet refusal, temporary
history/camera sessions and web provenance/redaction. Standalone actors never own
the real character, face, microphone, camera, speaker or network. The runner checks
live face continuity, genuine app touch afterward, unchanged identity/preferences/
permissions and absence of sensing/output; it removes its public fixture.

`NativeAttention` handles are confined to their owner thread. Background workers
may use copied JSON with the pure contract functions, and must post completions
back to the actor. Input JSON is bounded, depth/duplicate-key checked and decoded
as real Unicode. Parser/type errors return a generic exception rather than
including private input in an exception message. Live transport and source/body/
checkpoint integration are described below.

## Explicit camera capture foundation

The same `VisionInput` camera owner now supports deliberate rear/front sessions,
separately from passive vision opt-in. Session/generation/frame IDs bind every
snapshot to a new frame captured after its request. I420 pixels and the encoded
JPEG stay in RAM. Encoding runs off main, rotates pixels upright without EXIF or
GPS metadata, and uses the reference's 1024-pixel/512 KiB/quality-75 bounds.
Only a requested snapshot enters this encoder; explicit frames do not enter
passive detection, arrival policy or learning.

A separate guard closes the actual leased CameraDevice when foreground or
camera-worker renewal exceeds 500 ms. Revoked generations reject callbacks and
clear pending work. Reopening waits for CameraDevice.onClosed and coalesces to
the newest configuration. Ordinary permission and foreground checks apply to
both camera modes. Whole-process freezes and unresponsive platform calls remain
separate failure cases.

```sh
python3 companion/android/test-camera-capture-phone.py --serial DEVICE_SERIAL --output /tmp/pip-camera-capture-report.json
python3 companion/android/test-vision-phone.py --serial DEVICE_SERIAL --stage lifecycle --output /tmp/pip-camera-lifecycle-report.json
```

The first runner exercises public synthetic JPEG rotation/bounds, real fresh
rear/front captures, camera-worker stall expiry and recovery. Physical JPEGs are
cleared in RAM; only dimensions, byte counts and status are reported. The second
checks passive-camera regression, including Home while the camera worker is
stalled. Both use ordinary Android permission controls and restore the original
choice and preferences. This proof tests the capture adapter independently from
the complete manual conversation path below.

## Camera conversation

Tap **Camera** and grant camera permission if requested, then tap it again to
start a session. The native preview has **Look again**, **Switch camera** and
**Close camera** controls. With microphone permission already granted, it starts
listening between replies. **Pause microphone** cancels a live listen;
**Resume microphone** starts a fresh segment. During capture, reply preparation
or playback, the control becomes **Interrupt**, cancelling the current turn and
starting a fresh listen. Cancelled capture errors cannot end that later listen.
Without microphone permission, preview and the fresh-look control still work;
Resume requests permission, after which a fresh camera gesture is required. Hold
to talk remains available. The reference visual-intent phrases, including “what
is this” and “look again”, also open a session or request a fresh frame.

The session keeps one RAM photo for ordinary follow-ups; fresh-look requests
capture another. Switching clears the old photo and generation. A busy switch
can retry the current utterance once; another switch cancels it. The actor keeps
the session's temporary dialogue and restores its prior interest on close.
Settings, Home, process restart and lost foreground authority close the session
without replay. Camera permission does not grant microphone permission or enable
passive vision. An existing microphone grant permits deliberate session listening.
The preview uses a secure window, and Android 13+ Back closes it through
the platform Back callback; the Close control works throughout the supported API
range. Face layout transitions cancel old gestures before changing coordinates.

Session listening uses the existing sole AudioRecord owner and Vosk speech
worker. One PCM ring holds at most the reference 12-second utterance and feeds
at most 250 ms per request. Fresh capture may wait for a slow local decoder;
hardware input older than 400 ms and revoked generations are discarded. The
whole segment has the existing 12-second capture plus 15-second recognition
budget. Segmented text stops capture and closes recognition before
reasoning or playback. Empty 12-second segments restart after 50 ms without a
model turn; successful playback resumes after 300 ms. Capture/recognition failure
pauses the microphone until another gesture. Home, session close and cancelled
generations cannot restart it. No microphone PCM is saved or sent to the model.

Requested photos reach only the configured model, through the existing single
HTTP worker. Image metadata must match the selected RAM buffer's session,
generation, frame, facing and timestamp. Paths and unmatched metadata cannot
select a file or another photo. JPEG size/dimensions are checked, image requests
use the reference one-megabyte/25-second bounds, and cancelled worker copies are
cleared independently of the session's cached photo. No image payload joins a
character checkpoint or diagnostic report.

```sh
python3 companion/android/test-model-image-phone.py --serial DEVICE_SERIAL --output /tmp/pip-model-image-report.json
python3 companion/android/test-camera-conversation-phone.py --serial DEVICE_SERIAL --output /tmp/pip-camera-conversation-report.json
python3 companion/android/test-camera-listening-phone.py --serial DEVICE_SERIAL --fixtures /tmp/pip-speech-fixtures --output /tmp/pip-camera-listening-report.json
JAVA_HOME=/path/to/jdk python3 companion/android/test-voice-stream.py
# With both awareness choices and calls already enabled, model connection off:
python3 companion/android/test-camera-coexistence-phone.py --serial DEVICE_SERIAL --output /tmp/pip-camera-coexistence-report.json
python3 companion/android/test-model-live-image-phone.py --serial DEVICE_SERIAL --config companion/fairphone/config.local.json --output /tmp/pip-live-image-report.json
```

The image matrix sends only generated public pixels to a controlled server. The
UI test uses real RAM photos with the model connection off and exercises local
spoken fallback, cached/fresh follow-ups, preview, switching, Back and restart,
with the session microphone explicitly paused. The listening proof separately
checks actual microphone ownership and local incremental decoding, public
streaming speech, generated silent segments, half-duplex playback, pause/resume,
worker-stall discard and foreground cancellation. It requires existing camera
and microphone grants and never enables the external model.
The direct Wi-Fi probe sends a generated public text card to the configured
server and checks its code was read correctly; normal awareness preferences can
remain enabled. No physical image is used by either network proof. Isolated
hardware/fault runners require passive camera/sound and calls off; the test-scope
helper can save and restore the exact settings around those runs. The separate
coexistence proof observes enabled passive camera/audio handing off to explicit
camera listening and returning after close; it changes no saved preference.
Each fresh RAM photo receives the reference 200 ms photo-overlay fade; cached
follow-ups do not repeat it. Decoding reuses the existing image worker and keeps
one UI result pending. Session/generation/frame checks reject a late result;
close and switching clear the displayed drawable. Displayed bitmaps are detached
without unsafe manual recycling; stale never-displayed bitmaps are recycled.
When Android disables animations, the brief acknowledgement remains visible
without fading. Broader fault coverage and physical presentation review remain
open.

## Live model connection and director

Open **Settings → Model connection**, enter an OpenAI-compatible base URL, model
ID and timeout, then Apply. Both address and model blank disables the connection.
The URL is configuration, not a bundled credential or build-time endpoint.
HTTP supports the reference LAN server and is unencrypted; HTTPS uses normal
system certificate validation. The dialog explains that submitted words and
selected character/sensor context reach the configured server. Connection settings
are stored atomically, separately from character identity and body preferences.

One application-owned HTTP worker takes copied request JSON from the main-thread
attention actor. There is one active slot and no retry queue. Requests use the
unchanged Fairphone prompt, dynamic strict schema and model parameters. Bounded
responses require valid UTF-8, a complete structured decision and the exact
current turn ID. A separate 500 ms foreground lease cancels stale exchanges;
touch, Settings, Home and body changes retain their existing authority. Ambient
decisions cannot speak English. Explicit replies use the existing local speech
broker and owned audio output.

The actor receives actual Android touch, shared environmental observations and
episode wakes, and fresh anonymous face/hand counts for explicit conversation.
Actions use the existing low-priority face arbiter with actual acceptance results.
Foreground gaps cancel work, discard observations and pause timers without
inventing offline progress. Ordinary dialogue history is temporary, capped at
eight messages and retained across transient bodies in the same app process.
Compact attention checkpoints use the existing character writer and exclude
dialogue, images and web state. Camera availability follows ordinary camera
permission. Explicit turns can request native bounded web search; ambient
decisions have no web authority.

```sh
python3 companion/android/test-model-http-phone.py --serial DEVICE_SERIAL --output /tmp/pip-model-http-report.json
python3 companion/android/test-model-flow-phone.py --serial DEVICE_SERIAL --output /tmp/pip-model-flow-report.json
python3 companion/android/test-model-live-phone.py --serial DEVICE_SERIAL --config companion/fairphone/config.local.json --output /tmp/pip-model-live-report.json
```

Run these sequentially. HTTP/flow fixtures create and remove a temporary ADB
route and prove software behavior. The direct live test adds no ADB route and
requires the phone's own Wi-Fi to reach the server. Only fixed public text is
submitted; live replies remain ephemeral. The flow/live tests play local speech
without opening microphone or camera and restore exact original connection files.
The controlled flow also injects a bounded debug-only main-thread stall while a
public response is delayed, checking cancellation and recovery without late speech.
Run the microphone regression above with the model connection off.

## Native web search and source presentation

Hold **Talk** and ask Pip to “search the web for …”, “look up …” or “look online
for …”. These explicit phrases go directly to the same attention actor's web
handoff. The configured model can also request one search while answering an
ordinary deliberate question. Each turn permits one search and then a final
reply. Search does not require the model connection to be enabled; without a
model, the existing offline reply remains honest about its connection/evidence.

The native in-window panel shows the query, searching/reading/thinking phases,
up to four source links, and whether each source is a search snippet or a page
actually read. Pip remains visible above it. Dismiss or Back closes the panel;
source taps explicitly open the Android browser. Lookup itself uses no WebView,
browser, Python interpreter, rooted device or shell helper.

The Java/Kotlin adapter uses the reference's four providers (DuckDuckGo, Yahoo,
Mojeek and Startpage), two bounded provider workers and one Yahoo retry. Provider
templates come from pinned DDGS 9.16.1, including the canonical Yahoo URL and
first-title/snippet compatibility adapter. Provider responses are bounded at
2 MiB, eight redirect attempts and an 8 KiB URL allowance so a full 256-codepoint
query can be percent-encoded. A provider attempt has a private bounded cookie
session (32 cookies, 16 KiB aggregate); its cookies never enter page reads or
persist between searches. The Yahoo request uses a desktop Chrome user-agent, matching the reference
adapter's chosen browser family. Provider rejection/challenge responses are unavailable
evidence, not search results.

Page reads retain the reference limits: four redirect attempts, four-second
socket/DNS waits, 512 KiB per response, text MIME types only, at most two pages
and 5,000 codepoints per page. The normalized UTF-8 result is at most 30,000
bytes; titles/snippets are capped at 160/400 codepoints. HTML parsing skips
scripts, styles and navigation/forms, prefers the first main/article, limits
nesting to 256 and checks cancellation while reading parser input. It executes
no scripts and loads no subresources or cookies.

Every fetch resolves once, rejects mixed/private/reserved DNS answers, pins the
chosen public IP to the socket, and revalidates redirects. HTTPS retains Android
system trust and original-hostname verification/SNI. A bounded DNS pool caps
stalled lookups. The whole tool has an 18-second deadline and a separately
guarded 500 ms foreground lease. Home, Settings, interruption, a new turn or a
missed lease cancel its sockets and fence stale results. Queries, evidence and
source text stay outside character checkpoints and content-free diagnostics.

The HTML parser is hash-pinned jsoup 1.24.1, packaged from its Java 8 base classes
for the application's API 26 floor. The JDK 11 multi-release HTTP client is
excluded. jsoup performs parsing only; Pip owns all network access. The manifest
and both jsoup/DDGS MIT licenses are packaged in APK assets. For a new cache:

```sh
python3 companion/android/prepare-web-assets.py --download --output companion/android/app/build
JAVA_HOME=/path/to/jdk python3 companion/android/test-web-contracts.py
python3 companion/android/test-web-fixture-phone.py --serial DEVICE_SERIAL --output /tmp/pip-web-fixture-report.json
python3 companion/android/test-web-live-phone.py --serial DEVICE_SERIAL --output /tmp/pip-web-live-report.json
```

Run phone proofs sequentially, idle with the normal model connection off. The
controlled proof creates/removes fixed loopback ADB routes on ports 31865/31866
and a one-shot private-cache plan. Its hash-pinned public test certificate is
scoped to the debug fixture client; it changes no system trust, DNS or saved
model setting. No Activity intent can arm this route or provide a destination,
certificate or arbitrary query. The direct-Internet proof creates no ADB route
and submits only the fixed public query about Saturn's rings. Both preserve the
exact saved preferences, identity and ordinary camera/microphone permissions.
