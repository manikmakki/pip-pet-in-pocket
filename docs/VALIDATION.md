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
presentation/audio/device integration and suitable dependencies. Android/iOS need
platform frontends; none is included. GPU graphics capability does not establish
available DSP/NPU inference. STT/TTS are CPU-based and no ML accelerator path was
validated. Model inference remains external in the current app.

Battery life, sustained thermals, cellular use, background/screen-off behavior,
full-duplex audio, wake words, face identity, background camera monitoring,
separate object detection, durable visual/conversation memory, and general
external tools are unproven or deferred. Current operation is foreground only;
model answers and web evidence can be wrong. No signed store package or
production support commitment is implied.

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
