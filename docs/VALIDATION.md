# Validation and limitations

[README](../README.md) · [Build](BUILD.md) · [Architecture](ARCHITECTURE.md)

## ADR-4 Android model integration — 7 December 2026

The current native-web APK passes **348 same-APK device checks** and **27 JVM
contract groups**. These include 75 controlled web checks over ten cases,
16 direct-Internet checks, 11 source-link handoff checks, 23 model-flow checks and
223 detector/camera/listening/awareness regressions. The phone
returns four live results and reads a public page; the controlled path verifies
explicit and model-selected search, actual model/voice completion, source/read
provenance, private/wrong-hostname rejection, oversized evidence, cancellation,
UI stall and whole-tool deadlines. Exact original choices and identity are
preserved. See the [web implementation record](adr/adr-4-implementation.md#native-bounded-web-search--7-december-2026)
for build attribution, the retained earlier interrupted speech turn and remaining
resource/physical/migration work.

The preceding detector-isolation APK passes **223 same-APK device checks**,
including 72 real-frame load/inference failure checks, public fixture/reference
comparison, normal camera lifecycle/capture and photo/streaming/Interrupt/handoff
regressions. Late passive failures leave a newer explicit preview healthy;
current passive failures release the OS camera without losing its opt-in.
Explicit photos and local speech remain usable, and relaunch restores detection.
Exact identity, settings and permissions are preserved. See the
[detector-failure record](adr/adr-4-implementation.md#generation-scoped-passive-detector-failures--7-december-2026)
for build attribution and remaining work.

The preceding camera-control build passes **105 focused device checks**: 43 photo
UI, 47 streaming/Interrupt and 15 normal awareness handoffs. The preceding
integration build passes 223 broader checks, including speech and actual
camera/microphone worker stalls. Interrupt cancels preparation/playback and
resumes listening; selected photos actually draw and fade; cancelled capture
errors and late decoded images cannot revive closed work. Final settings,
permissions and character identity are preserved. See the
[camera-controls record](adr/adr-4-implementation.md#camera-interrupt-control-and-captured-photo-feedback--7-december-2026)
for separate build attribution, bitmap ownership and remaining work.

The earlier automatic-listening checkpoint passes **201 same-APK device checks**
and **11 JVM groups** on the unrooted OnePlus. It covers streaming camera
follow-ups, microphone pause/resume, empty segments, half-duplex playback, normal
passive-awareness handoffs, manual photos and actual camera/audio worker stalls.
A deterministic regression also rejects the clock/heartbeat read ordering that
caused false lease expiry; the guard bounds remain 500 ms. Exact identity,
preferences and permission choices are preserved, with normal awareness restored.
See the [listening record](adr/adr-4-implementation.md#automatic-camera-follow-up-listening--7-december-2026)
for build hashes, retained failures and the remaining camera UI/fault, web,
resource and migration work.

The preceding manual-camera checkpoint implements native rear/front preview, RAM-only
photos, cached and fresh follow-ups, bounded switch/retry, and actual local spoken
replies. Its controlled transport passes 15 image cases; a separate ten-check
direct Wi-Fi proof correctly reads a generated public text card through the
configured model. No physical camera image is used by the network proofs.
The final same-APK checkpoint passes **193 device checks** across manual camera,
image/model transport, speech broker, deliberate microphone and camera lifecycle
runs. Camera closure is verified at the OS before an injected worker stall ends;
the earlier premature inactivity assertion is retained with the evidence. Exact
original preferences and permissions are restored after isolation, including the
owner's enabled awareness and call choices. Assembly/lint, APK signature and
16 KiB alignment pass; lint has zero errors and eight documented warnings.
Automatic camera follow-up listening and microphone pause/resume are now
implemented; the newer [listening record](adr/adr-4-implementation.md#automatic-camera-follow-up-listening--7-december-2026)
records their final device evidence and the diagnosed camera lease race.
See the [manual camera record](adr/adr-4-implementation.md#native-manual-camera-conversation-and-image-inference--7-december-2026)
for build-specific results, the consecutive-speech pipe fix and remaining work.

The earlier camera-capture foundation passes **109 same-APK device checks**:
14 explicit rear/front RAM-capture checks, 26 passive-camera lifecycle checks,
23 controlled model-flow checks and 46 microphone/speech regressions. Rotation,
fresh frames, close-before-reopen, worker-stall camera release and recovery are
tested locally without saving or transmitting a physical image. Camera-session
UI and image model delivery were still unfinished in that earlier build.
See the [camera adapter record](adr/adr-4-implementation.md#explicit-camera-capture-adapter--7-december-2026)
for the final build, evidence and scope.

The unrooted OnePlus IN2017, Android 13, now runs the shared live attention actor,
configurable model transport and local spoken replies. The same final debug APK
passes 19 direct Wi-Fi conversation checks, 23 controlled model/history/UI/speech
checks, 12 HTTP checks covering 17 internal cases, and all 46 deliberate-microphone
and speech regressions. The full host runner passes 33 suites. Controlled network
routes and genuine phone Wi-Fi results are recorded separately. Assembly/lint,
signature and 16 KiB alignment pass; lint has zero errors, six existing warnings
and one intentional cleartext-LAN warning.

Two fixed public model turns complete local speech with no explicit-turn fallback;
history survives Home/return. A bounded main-thread stall cancels a delayed turn,
releases the thinking UI and cannot replay late speech. Tests preserve identity
and preferences, restore connection files and microphone permission, and leave
Pip idle. They do not establish full parity, whole-process freeze handling,
sustained resource budgets or migration readiness. See the
[implementation record](adr/adr-4-implementation.md#live-android-director-and-model-transport--7-december-2026)
for the APK hash, retained evidence and remaining work.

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
python3 companion/visual_replay.py all --compare --output /tmp/pip-policy-comparison.json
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

### ADR-1 nonverbal voice — 29 November 2026

The installed experiment maps petting/contentment, sustained brightening/curiosity,
anonymous face arrival/recognition and validated dynamic movement/surprise. All
automatic English outside explicit conversation is suppressed. Fresh profiles
start with voice off; quiet, foreground and capture/session priority apply.
Seven unchanged F masters and two owner-approved offline surprise derivatives
are bundled with verified hashes, source and AGPL-3.0 provenance.

Final workstation validation passes **20 suites / 261 Python checks**, including
25 vocal checks and 39 voice IPC checks, both Node suites and both native
executables. All eleven deterministic portable replays/service checks and the
ARM64 build with warnings treated as errors pass.

The last full isolated Fairphone candidate passed **35 checks** with the model
unreachable and protected production state unchanged. These cover actual audio,
variant integrity, defaults/persistence, cooldowns, microphone exclusion and
PTT/quiet/disable/background/camera priorities. The later contentment-only gain
boost passed 25 vocal/39 voice IPC checks and real petting review; it did not
repeat the full device suite. Clear now produces contentment gain 0.50, and the
owner confirmed comfortable volume and appropriate reactions.

A controlled docked arrival produced exactly one accepted recognition call;
one calibrated movement produced one surprise, with no carrying/settling repeat.
The owner heard both. Short audio frame-pacing checks met the stated tolerance.
These observations do not measure physical acoustic onset or establish long-term
resource cost. Physical microphone interruption/leading-word review, acoustic
measurements and longer desk listening remain open. The
[ADR-1 implementation record](adr/adr1/IMPLEMENTATION.md) gives final tuning,
measurement boundaries, reproduction commands and remaining checklist items.

### ADR-0 hands-on acceptance — 29 November 2026

The user accepted appropriate hand/face responses and good transitions from
following into petting, thinking and talking on the installed portrait-cradle
build. This closes hands-on behavior tuning, including the longer face dwell.
Paired touch-response and sustained unplugged power/thermal measurements remain
technical closeout items. Broader physical coverage, precise gaze calibration
and rotation-responsive UI are tracked in the
[implementation record](adr/adr-0-implementation.md#8-hands-on-acceptance-and-remaining-follow-ups).
The earlier results below describe successive stages before this acceptance.

### Perceptive companion build — 28 November 2026

The expanded host runner passed **188 Python checks**, both Node suites, and
both native executables across **16 suites**. All ten activity/visual replay
scenarios passed deterministic execution. Acoustic tests used synthetic PCM and
mocked recorder pipes; these automated tests did not open a passive microphone
on the phone. The user subsequently enabled sound awareness during hands-on
review, and live capture/onset status was observed; physical acceptance is open.

An isolated Fairphone run with the model deliberately unreachable passed 23
settings/capture/lifecycle checks and preserved the production character file
byte for byte. The two-minute passive-camera workload measured **60.00 fps** and
**17.12 ms p95** frame interval; its fresh camera-off comparison measured
**60.00 fps / 16.93 ms**. There were no physical-touch samples in this run.
The final failure/recovery/still-capture regression passed all 26 checks;
installation and startup were also verified. Details are recorded in
[the implementation report](adr/adr-0-implementation.md).

Local inference took approximately **389–399 ms/frame** with one OpenCV CPU
thread; the worker used **68.3 MiB RSS** and approximately **66.6% of one CPU
core**. Face/camera RSS was 123.8 MiB. Two public upstream face/palm fixtures also
passed real ARM64 model execution. These are execution smoke tests, not a
recognition-accuracy benchmark or a live-person behavior evaluation.

The phone reported 3% battery and Charging during measurement; battery temperature
rose from 24.9°C to 25.5°C. This short charging run does not establish battery
life, sustained SoC thermals, or power cost. Gaze alignment, approaching-hand
continuity, human judgments of naturalness, and actual acoustic performance
remain open. See [foreground awareness](PERCEPTION.md).

After the continuous-hand correction, a read-only ten-minute foreground
observation sampled fresh camera data throughout, with unchanged process PIDs
and stable sampled RSS. Capture-to-detection averaged **154.77 ms** (sampled p95
**179.19 ms**); the vision worker used **25.52% of one core / 69.50 MiB RSS**.
Rolling application frame-interval p95 values ranged **16.98–17.75 ms**. This was
an uncontrolled charging observation with both user-enabled sensors, not a
paired sensor-cost or hand-entry latency benchmark. See the
[measurement scope and full resource summary](adr/adr-0-implementation.md#ten-minute-foreground-resource-observation).

In subsequent hands-on review, the user confirmed active hand tracking under
desk-lamp lighting and good transitions into petting or disengagement. Detection
had appeared unreliable in poorer lighting. Slight pupil/target misalignment is
accepted for the current build, with calibration deferred. This is a qualitative
observation in one setup, rather than a detection benchmark or synchronized
MTTD/MTTR trial; hold/pickup and broader lighting conditions remain open.

The subsequent audio-lease build passed **207 Python checks across 17 suites**,
both Node suites and both native face executables. Eight of the Python checks
compile and exercise the real process guard with disposable host children;
39 voice checks use synthetic audio and mocked capture. The ARM64 build passed
with warnings treated as errors.

The isolated acoustic phone runner opens a real microphone with separate test
settings, cancels every push-to-talk trial before transcription, and plays one
short locally synthesized utterance. It uses an unreachable model endpoint and
preserves production character, calibration and sensor/purr settings. Synthetic
onset metadata exercises the tilt/response gate independently of detection.
All **33 phone checks passed**. They found and now cover a stalled-owner opt-out
bug: passive capture requires an expiring lease rather than relying solely on
the voice event loop. Native sound status also expires instead of leaving its
activity indicator stale.

The user subsequently reported snappy, appropriate sound responses while Pip
was in quiet hours, and confirmed that purring still feels good. This is positive
qualitative review in that setting; purr feel does not separately validate
rejection of Pip's own vibration noise.

Later ordinary use supplied **775 physical Qt touch-event samples**, with zero
control events: input-receipt-to-frameSwapped p95 was **33.06 ms**, versus
**32.66 ms** in the older breathing-purr exercise. Both passive captures were
active at inspection. These are aggregate observations with different gesture
mixes, not a paired sensor-cost test or full input-to-photon latency measurement.
The events are not 775 independent gestures.

The offline visual comparison passed all five fixture checks for the production
policy. All 21 visual-attention checks and eleven default replays passed; the
portable runtime checker passed, and all eleven trace hashes matched the earlier
hand-follow build. The new baseline/reactive/tracking/social references are
simulation tools; the installed phone's policy and tuning were not changed.

The references also support an isolated live phone trial through
[`compare-attention-phone.py`](../companion/fairphone/compare-attention-phone.py).
All five conditions passed **38 device readiness/lifecycle checks**, including
real camera delivery, factory retention after generation changes, background
release and opt-out. The smoke report leaves human judgments empty. It preserves
production character/calibration/sensor/purr files and restores normal Pip.
The latest host runner passed **214 Python checks across 17 suites**, both Node
suites and both native face executables. This includes 24 visual checks and 20
vision transport/observer/factory checks. All eleven default trace hashes still
matched the earlier hand-follow build before the later face-dwell adjustment.
That adjustment intentionally changes visual replay timing. See the
[live trial procedure](PERCEPTION.md#verification-and-outstanding-evaluation).

The participant completed all five one-minute conditions, but initially found
only the hand-enabled condition clearly reactive. A local numeric probe exposed
upside-down passive input: only 2/41 original frames met the 0.75 face threshold,
versus 40/41 after a 180-degree diagnostic rotation. The corrected candidate had
34/42 frames meet that threshold without a diagnostic rotation. No sensor images
were saved. A subsequent horizontal-mirror correction addressed the user's
left/right reversal; the user confirmed both axes, then confirmed face tracking
and requested longer looks. These are observations in one setup, not an accuracy
benchmark or a valid ranking of the original five conditions.

The corrected camera passed 31 device regression checks and nine additional
mirror/generation readiness checks. The face-timing follow-up passed 26 visual
checks and all eleven replays: first looks target 2.6 seconds (formerly 1.6),
return glances 1.2 seconds (formerly 0.8). Hand/touch priority remains covered.

Stop normal Pip first, then run on the phone:

```sh
python3 test-acoustic-phone.py --root /home/phablet/.local/share/pip-companion \
  --output /tmp/pip-acoustic-proof.json --restore-installed
```

The restore option launches the installed profile after cleanup even if a check
fails. No captured sensor audio or transcript is written. Broader room-noise
conditions, physical purr rejection and longer-term acoustic comfort remain open.

Run the isolated visual proof on the phone with the candidate runtime:

```sh
python3 test-perceptive-phone.py --root /path/to/runtime \
  --output /tmp/pip-perceptive-proof.json --duration 120
```

It opens cameras, temporarily suspends the isolated vision worker to test
recovery, and captures an explicit still into the temporary runtime. It leaves
passive acoustic capture disabled and does not use the production character.

### Existing device suites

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
| Passive vision/sound, ordinary-use snapshot | 59.93 cumulative fps | 17.59 ms | 33.06 ms, 775 samples | Passive capture; no preview |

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
presentation/audio/device integration and suitable dependencies. A native Android
development frontend and shared character core now run on the OnePlus IN2017;
full Fairphone parity remains open under [ADR-4](adr/adr-4-implementation.md).
iOS still needs a platform frontend. GPU graphics capability does not establish
available DSP/NPU inference. STT/TTS are CPU-based and no ML accelerator path was
validated. Model inference remains external in the current app.

Battery life, sustained thermals, cellular use, background/screen-off behavior,
full-duplex audio, wake words, face identity, background camera monitoring,
separate object detection, durable visual/conversation memory, and general
external tools are unproven or deferred. Current operation is foreground only;
model answers and web evidence can be wrong. No signed store package or
production support commitment is implied.

## ADR-4 Android character slice — 5 December 2026

The ARM64 APK builds with the pinned Android tools and passes lint with zero
errors and six advisories. The shared C++ character/development core has nine
cross-language comparison groups against the existing Python policies; the
host regression runner passed 23 suites. The OnePlus Android 13/API 33 runner
passed 15 controlled character/checkpoint checks, including a native stroke,
process restart, backup recovery, schema/size/depth/key guards and Unicode.
Its fault section restores the healthy development primary, backup and profile.
App-private checkpoint modes were inspected as directory 0700 and files 0600.

These results do not establish physical touch quality, reboot/update behavior,
complete Fairphone parity or sustained performance. The device tests inject
gestures into the isolated development package; no everyday Fairphone state was
imported. See the [implementation record](adr/adr-4-implementation.md) for the
parity ledger, reproducible commands and exact APK fingerprint.

## ADR-4 Android independent play — 5 December 2026

The shared C++ activity controller and native object/face adapter pass seven new
test groups, including cross-language comparisons against the Python policies and
native draw/receipt integration. The complete host runner passes 24 suites.

On the OnePlus, the scene/control stage passes 26 checks and the ordinary stage
passes nine. All three families render in their expected strips; ball state stays
visible and frozen during injected touch, then resumes. Forced scenes cannot teach
activity habits. A separate normally paced, native-acknowledged bout updates
durable habit evidence. Saved disable survives process restart, and the test
stages restore prior play/keep-screen-awake choices. Screenshots of all three
families were visually inspected.

These are controlled slice checks, not sustained resource or companionship-quality
results. Audio offers exist but Android playback, physical perception, haptics,
conversation and web integration remain open. See the
[implementation record](adr/adr-4-implementation.md#independent-play-and-draw-acknowledgement--5-december-2026)
for the APK fingerprint, evidence limits and shorter reproducible test stages.

## ADR-4 Android purr — 5 December 2026

All 25 host suites pass, including four C++/Node purr comparison groups for
cadence/legacy pulse commands, complete breaths, release, renewal, hard caps,
live changes, stalls and rejection. Android assembly and lint pass with zero
errors and six existing advisories. Separate OnePlus stages pass nine touch,
eighteen controls and fifteen tuning checks. They cover real MotionEvent input,
request timing/caps, saved disable, public OS haptic suppression/restoration,
Home cancellation, bounded preview, Apply and original-mode persistence. Initial
OS/app choices are restored. The tuning layout was visually inspected.

These establish requests reaching the ordinary vibrator API, not physical motor
actuation or subjective feel. This firmware exposes no useful completed-output
attribution. Motor feel, integrated sensor/audio self-noise, sustained overhead
and the full reference Motor Lab workflow remain open. See the
[purr implementation record](adr/adr-4-implementation.md#breathing-purr-and-android-haptics--5-december-2026).

## ADR-4 Android nonverbal output — 5 December 2026

All 26 host suites pass, including five shared-policy comparisons against the
Fairphone audio owner. The nine approved WAVs and license are packaged unchanged
and checked against manifest hashes. Android assembly/lint pass with zero errors
and six existing advisories.

Seven separate OnePlus audio stages pass 106 checks: default-off and explicit
enable, original contentment rendering/gain, cooldown without a queue, Home and
Settings cancellation, Application cooldown across new bodies, saved zero gain,
real profile quiet hours, all three simulated activity families, and an ordinary
unforced activity with retained durable learning. Android reports Pip's started
AudioTrack/focus; the complete 108,045-frame contentment buffer renders. Initial
profile/preferences are restored and OS media volume is never changed.

Physical speaker sound/comfort, environmental/arrival producers, integrated
microphone/speech/camera ownership, competing-app focus and route changes, and
sustained resources remain open. The [implementation record](adr/adr-4-implementation.md#approved-nonverbal-output--5-december-2026)
contains the installed fingerprint and evidence boundaries.

## ADR-4 Android environmental sensing — 5 December 2026

All **29 host suites** pass. New shared-core comparisons cover environmental
calibration/episodes, typed perception/habituation and the original raw conditioning
formulas. Native adapter checks cover accepted-expression priority, one-shot calls,
self-haptics, frozen visible play, stale draw rejection and production simulation
isolation. A separate JVM check exercises Android's initial on-change cache,
capture/receipt ordering, duplicate/stale/future rejection and clock changes.

The unrooted OnePlus delivers actual light and accelerometer observations. Android's
sensor service attributes registration to Pip, and measured acceleration delivery
is approximately 20 Hz. Four robust baselines calibrate and persist separately
from the character checkpoint. Native Settings exposes source enable/status.
Device stages cover real delivery/calibration, current status, purr self-vibration
masking, disable/process persistence, OS-confirmed Home unregistration, fresh
revalidation, foreign/corrupt body-calibration recovery and invalid-policy fallback
while retaining character identity. The stages restore preferences and optional
body-store fixtures; no simulated sensor readings enter production.

The standard OPLUS light source reports 0 lux; physical lighting range/change and
handling-response behavior remain unverified. Registration/calibration success
does not establish those physical responses, motor feel, speaker comfort or
sustained resource costs. Director and vision/acoustic integration remain open.
See the [environmental implementation record](adr/adr-4-implementation.md#environmental-facts-calibration-and-local-reactions--5-december-2026)
for exact fingerprints, stage counts and source contracts.

## ADR-4 Android passive vision — 5 December 2026

All **30 host suites** pass, including eight portable visual-policy/native-adapter
groups. Reference comparisons cover anonymous geometry association, dwell/return,
hand anticipation and priority, controls/rearm, stale observations and arrival
absence/confirmation/cooldowns. Native checks additionally verify generation and
interaction revision, physical provenance and frozen visible play with stale draw
receipts rejected.

The exact packaged CPU YuNet/palm models execute on ARM64 with public JPEG and
I420 fixtures. Separate live-camera checks establish actual foreground capture,
320×240 input, 270° front rotation/mirroring, REALTIME timestamp mapping, local
inference near 1.9 Hz, the one-second deadline and OS camera-client attribution.
Settings/Home release, remembered disable and fresh foreground return are checked
with original preferences and camera permission restored. An ordinary petting
audio regression also passes with the new shared native runtime present.

These establish execution and bounded ownership, not physical gaze direction,
reaching-hand accuracy, arrival listening quality or sustained resource behavior.
The full competing-camera/permission matrix, director integration and explicit
camera conversation remain open. The [visual implementation record](adr/adr-4-implementation.md#passive-visual-awareness-and-anonymous-arrivals--5-december-2026)
contains exact stage counts, fingerprints, reference-model comparisons and limits.

## ADR-4 Android local sound awareness — 5 December 2026

All **31 host suites** pass. Six new shared/native groups compare the original
acoustic model's complete state/events and exercise accepted local face response,
fresh physical ownership, touch/output priority and frozen visible play. Real
OnePlus capture supplies mono 16 kHz samples with hardware timestamps; observed
delivery is approximately 16,000 samples/second in 50 ms model blocks.
No PCM/transcript is written or transferred. The amber indicator was visually
inspected on the native face.

Separate device stages cover default-off consent, native Android permission,
actual PCM delivery, OS microphone attribution, Settings/Home release, remembered
disable, one launcher task and fresh foreground return. A two-second audio-worker
stall keeps the same foreground capture owner opted in; the independent lease
watchdog stops its recorder, OS app-ops confirms access has ended, and recovery
opens a fresh recorder. Real touch/purr requests publish self-noise suppression;
the approved petting clip renders normally with the microphone excluded and
capture resumes after settling. Original preferences, character identity and
microphone permission are retained/restored.

Physical room-onset/reflex quality and false-positive rates, competing-app/route/
silencing cases, whole-process/unresponsive-platform failures and sustained
resources remain open. The worker-thread proof does not establish those broader
cases. Speech recognition/synthesis is still unfinished. The
[sound implementation record](adr/adr-4-implementation.md#local-sound-awareness-and-microphone-ownership--5-december-2026)
contains exact stage counts, installed fingerprint and reproducible commands.

## ADR-4 Android offline recognition foundation — 5 December 2026

Official Android Vosk 0.3.75, the unchanged English 0.15 model and a bounded native
C API adapter run on the unrooted OnePlus. Batch and streaming results match the
unchanged Fairphone Vosk 0.3.45 code for the pinned public recording. Thirteen
decoder cases cover partials, input/session limits, cancellation and recovery;
the runner repeats them across restart and corrupt-model-cache recovery and
passes 23 checks. OS app-ops confirms no microphone use, and identity, preferences
and permissions remain unchanged. The build/lint and 16 KB APK alignment check
pass; actual 16 KB-device execution is untested.

Existing vision fixture/reference (9 checks), microphone watchdog (14) and native
play (22) regressions pass for the recognition code. The
[implementation record](adr/adr-4-implementation.md#offline-recognition-decoder--5-december-2026)
records exact build fingerprints and scope. Recognition is an engine foundation;
live push-to-talk, synthesis and conversation remain unfinished.

## ADR-4 Android local voice foundation — 5 December 2026

The OnePlus runs the unchanged Amy model/data through a native Piper-compatible
adapter, with CPU ONNX Runtime 1.32.0 and a separately built original eSpeak 1.51
fallback. Eight phoneme/ID vectors match the unchanged Fairphone Python pipeline.
Seventeen engine cases pass across three process/cache-recovery runs; the device
runner passes 28 checks, including native-active cancellation/recovery, actual
model-load fallback, cache reuse/repair and unchanged identity/preferences/
permissions. Both engines produce the same public reference transcripts through
the unchanged recognizer. The first fallback PCM is byte-identical for this
fixed phrase. No microphone or device speaker is opened.

Assembly/lint and 16 KB binary/APK alignment checks pass, with six unchanged lint
advisories. The exact build also passes recognition (23 checks) and detector/
reference (9) regressions. The
[implementation record](adr/adr-4-implementation.md#amypiper-synthesis-and-espeak-fallback--5-december-2026)
records build fingerprint, measured fixture timings and limits. Speech ownership,
playback, worker-process crash isolation, live conversation, physical voice review
and sustained resource evaluation remain unfinished.

## ADR-4 Android remote speech broker — 6 December 2026

The unrooted OnePlus passes 17 internal broker cases and 26 device checks for
separate-process batch/streaming recognition, voice output over bounded IPC,
actual delayed-reply rejection, native stall timeout, independent service-lease
expiry and native SIGABRT recovery. The face PID/body keep running and drawing;
real touch remains available. Executable APK-offset mapping verifies speech
libraries only in the worker and includes the loaded face library as a positive
control. Settings/Home teardown, no background restart/replay, external service
rejection and preserved identity/preferences/permissions also pass.

The same APK passes assembly/lint (zero errors, six unchanged advisories), 16 KiB
ZIP alignment, and the existing recognition (23), voice (28) and detector/reference
(9) suites. The [implementation record](adr/adr-4-implementation.md#remote-speech-process-and-bounded-ipc--6-december-2026)
contains the exact fingerprint, PID-specific signal evidence and reproducible
commands. This proves the tested speech-worker failure paths; live capture/
playback/conversation, broader failures and sustained costs remain unfinished.


## ADR-4 Android deliberate speech — 6 December 2026

Native Hold to talk now exercises real microphone capture, release/automatic
release, local ASR, the reference offline reply, local synthesis and owned speech
output on the unrooted OnePlus. The final APK passes 46 conversation checks,
23 existing recognition checks and 21 passive-microphone/nonverbal ownership
checks, plus assembly/lint (zero errors, six unchanged advisories) and 16 KiB
ZIP alignment. Ordinary permission grant does not enable passive
sound awareness or begin recording automatically. Short taps are discarded, the
Fairphone's 12-second/384000-byte bounds apply, and Home cancels recording/replies
without replay on return. Room PCM/transcripts remain in RAM; the output proof
uses only a pinned public recording and fixed public response.

Separate microphone/playback watchdogs are tested with the audio worker blocked
for two seconds. The OS microphone stops during the stall; the actual speech
AudioTrack becomes paused while the face keeps drawing. Resumption discards the
old utterance/output. The test reads track state separately from worker snapshots;
a worker-published token field is deliberately stale during the stall and cannot
be used as a live guard observation. Identity/preferences and original microphone
permission are preserved. See the [implementation record](adr/adr-4-implementation.md#live-hold-to-talk-and-owned-speech-playback--6-december-2026)
for exact build evidence and remaining work. This remains the audio interaction
slice: external-model/director decisions, camera/web tools, physical voice quality,
route/focus matrices, whole-process/platform freezes and sustained costs are open.


## ADR-4 portable director contract — 6 December 2026

Eleven new differential test groups compare 177 C++ contract vectors against
unchanged `activity.py`/`llm.py`: normalized choices, schema/tool authority,
reply binding, bounds, current-activity guards and exact scripted/offline
fallbacks. The full shared host runner passes 32 suites; five existing suites
need permission for isolated local test sockets and pass on that rerun. Original
sandbox-denial and final reports are retained in the implementation evidence.
This contract owns no network or runtime/action authority and is not yet wired
into the installed Android app. Android transport and attention/director
integration remain open in the [parity ledger](adr/adr-4-implementation.md).


## ADR-4 portable attention actor and Android JNI — 6 December 2026

Twenty-four differential groups compare 1008 full attention snapshots and invalid
persistent-state boundaries against unchanged `activity.py`. The Android JNI
bridge matches 13 fixed public timelines/212 snapshots on the OnePlus, with 12
device ownership/continuity checks. The same APK passes the 46 live conversation
regression checks, assembly/lint and 16 KiB ZIP alignment. The full shared host
runner passes 33 suites, including the targeted final episode-provenance case.

The proof uses standalone actors, not live character or hardware authority;
actual identity/preferences/permissions and live face continuity remain intact.
The [implementation record](adr/adr-4-implementation.md#portable-attention-actor-and-android-jni--6-december-2026)
records exact artifact/evidence and boundaries. Application network transport,
source/body/checkpoint integration and foreground scheduling remain open. Existing
server preflight checked only its model list, not an Android model-backed turn.

## ADR-2 firefly slice — 29 November 2026

The first firefly slice passed 21 host suites (275 Python tests, JavaScript and
native checks), 14 deterministic scenarios, the existing five-policy visual
comparison, portable runtime smoke checks and the ARM64 build. An isolated
Fairphone trial passed 28 feature checks with the director disabled and passive
sensors off, including old-settings migration, resumption, lease/stale-output
handling and real playfulness playback. The normal review build is installed;
character identity/learning, configuration and preferences were preserved.

Short activity rendering measured 59.99 fps / 16.944 ms frame p95, compared with
60.00 fps / 17.305 ms with play off. Sustained resource and subjective quality
acceptance remain open. A signal-11 Qt shutdown exit was reproduced in both the
candidate and unchanged installed baseline; it is recorded as an unresolved
cleanup limitation. See [the implementation record](adr/adr-2-implementation.md)
for measurement boundaries, reproduction, source decisions and remaining review.

## ADR-2 three-activity continuation — 29 November 2026

Pebble tidying, ball play and contextual F calls now join firefly pursuit.
Validation passed 21 suites / 282 Python tests plus JavaScript/native checks,
17 deterministic scenarios, the portable smoke check and ARM64 compilation.
The isolated Fairphone runner passed 39 feature checks with `--objects`, including
actual-gaze clearing/nudging/bounces and voice surviving asynchronous diagnostic
captures. The short activity window measured 60.02 fps / 16.928 ms frame p95.
The installed profile retains the owner's temporary quiet-hours suspension and
0.35 voice setting; normal-session nonverbal playback completed successfully.

The earlier Qt shutdown fault and extended physical/subjective/resource reviews
remain open. See the [continuation record](adr/adr-2-implementation.md) for boundaries,
protected-state checks, retained backups and the next owner review.

## ADR-2 object layout follow-up — 30 November 2026

Ball and pebble play now uses larger shapes in the lower third of the phone
display, with downward gaze. The firefly retains its existing position and
appearance. Validation passed 21 suites / 283 Python tests, JavaScript/native
checks, 17 deterministic scenarios, portable smoke and ARM64 compilation. The
three firefly-only replays match the previous build exactly.

The focused isolated phone proof passed 33 checks with
`--contracts-only --objects --restore-installed`. Full-window captures confirmed
the layout; actual-gaze trials cleared three pebbles and produced four ball
nudges/four bounces. Pebbles measured 59.91 fps / 16.955 ms frame p95, and ball
59.94 fps / 17.062 ms, in short windows including a diagnostic capture. The
play-off baseline was 60.00 fps / 16.929 ms. This does not repeat the earlier
natural-start trial or establish sustained resource performance.

The two-file update is installed with matching hashes, protected state and
configuration preserved, and normal foreground readiness confirmed. Voice is
still enabled at 0.35 and quiet hours remain suspended. The owner's observed
object disappearance during petting/attention transitions is recorded and
explicitly deferred. See the [layout record](adr/adr-2-implementation.md) for
scope, test timing correction and retained rollback details.

## ADR-2 firefly placement and object continuity — 30 November 2026

The firefly is approximately twice its previous size in an upper-third painted
layer. All objects now have visibility independent of gaze/expression ownership.
Brief environmental/physical attention and petting pause visible play; valid
pursuits resume with the same object state. Quiet, opt-out, backgrounding and
expiry clear the scene. Visibility-only snapshots cannot commit outcomes or offer
activity sounds, and still require fresh messages under a 350 ms native lease.

Validation passed 21 suites / 286 Python tests plus JavaScript/native checks,
17 deterministic scenarios, portable smoke and the ARM64 build. The final full
isolated phone proof passed 53 feature checks, including natural startup,
controlled touch and per-family reaction continuity, same-world resumption,
Quiet clearing, stale/expired ownership and paused audio/action exclusion.
Activity and reaction captures were visually inspected for all three styles.
Short per-family samples stayed near 60 fps, with frame p95 between 16.988 and
17.050 ms versus a 16.926 ms play-off baseline.

The verified update is installed with protected state, preferences and
configuration preserved; normal runtime readiness passed. Controlled native
reaction offers are not physical microphone or touchscreen-latency measurements.
Owner transition review and sustained resource/physical coexistence closeout
remain open. See the [follow-up record](adr/adr-2-implementation.md) for scope,
initial test failures/corrections and rollback evidence.

## ADR-2 owner closeout — 4 December 2026

The owner approved closing ADR-2 after ordinary use: Pip is not disruptive,
vocalizations are contextually relevant, and responses to sound and vision work
well. This accepts the installed three-activity milestone. Earlier pending
owner-review statements above are historical and superseded by this acceptance.

The latest test evidence remains 21 host suites / 286 Python tests, JavaScript/
native checks, 17 deterministic scenarios, portable smoke, ARM64 compilation and
53 isolated phone feature checks. This documentation-only closeout adds no new
device measurements or runtime changes.

Integrated physical camera/voice/touch/haptic regression coverage, the physical
touch baseline comparison, sustained CPU/memory/power/thermal measurements and
the intermittent native Qt shutdown investigation remain nonblocking follow-ups.
Unperformed measurements retain unchecked status. See the
[final closeout record](adr/adr-2-implementation.md#final-closeout--4-december-2026)
for the acceptance decision and evidence boundaries.

## ADR-3 developmental validation

`test-development.py` adds experience eligibility, bounded learning, duplicate
handling, context separation, isolated reset, actual weighted selection,
no-human controller replay, checkpoint migration/recovery and offline-neutrality
checks. `development_replay.py --output FILE` compares five isolated deterministic
profiles. These validate mechanism behavior; physical gentle-touch adaptation and
longitudinal individuality still need observation. See
[ADR-3 implementation](adr/adr-3-implementation.md) for signal definitions,
reproduction, device evidence and limitations.
