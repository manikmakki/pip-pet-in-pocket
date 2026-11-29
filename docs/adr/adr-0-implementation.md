# ADR-0 implementation record

**Date:** 2026-11-28  
**State:** Installed; current-build hands-on acceptance complete on 2026-11-29. Face/hand responses and transitions into petting, thinking and talking are accepted; technical measurement closeout remains.

[ADR-0](adr-0.md) · [Behavior and controls](../PERCEPTION.md) · [Validation](../VALIDATION.md)

## 1. Reused functionality

The existing Qt face, procedural renderer, touch recognizer, purr preferences,
camera bridge, voice/microphone owner, supervisor, asynchronous director,
continuity store, activity suspension/resumption and replay runner remain the
integration baseline. No character replacement or new identity mechanism was
introduced. Tests use temporary profiles and preserve production character data.

## 2. Decisions and phase status

| Phase | Implemented slice | Verification limit |
| --- | --- | --- |
| A — assessment | Repository/ownership mapping, pinned CPU detector evaluation, fresh device baseline, state backup | Longer unplugged power/thermal work remains |
| B — presence | Persistent settings, foreground front camera, local anonymous face/palm detections, short-lived geometric tracks, local gaze lease | User accepted current face/hand responses; broader detection coverage and precise gaze alignment remain follow-ups |
| C — social attention | Novelty, movement, dwell, habituation, gaze breaks and return glances; offline comparison of the five ADR conditions | Current face behavior accepted after orientation/mirror fixes and longer dwell; live comparison did not establish a policy ranking; mutual gaze not inferred |
| D — anticipation | Continuous hand following until fresh detection loss or deliberate interaction; apparent growth/retreat and physical/session precedence | User accepted following-to-petting, thinking and talking transitions; separate hold/pickup validation remains a coverage follow-up |
| E — expression/sound | Smooth tilt primitive and optional separate local onset policy in the voice owner; independent capture lease and sound-status expiry | 33 isolated phone checks cover real recorder ownership and synthetic onset presentation; threshold/self-noise quality remains open |
| F — refinement | Bounded sampling, stale-generation rejection, worker watchdog, camera retry and overlay redraw tuning | Hands-on tuning accepted; paired short frame pacing, ten-minute resources and ordinary-use Qt touch counters measured; paired touch/power closeout remains |

The initial placement is a portrait Fairphone cradle. Camera orientation metadata
is used for portrait/mirror mapping; rotation-responsive UI is deferred.

The local inference path uses pinned OpenCV 4.11/NumPy wheels, YuNet faces and
MediaPipe palms, with one CPU inference thread. Frames are downsampled to a
320-pixel longest edge at no more than two frames per second and sent in bounded
in-memory Unix datagrams. No hardware ML acceleration is assumed.

Passive visual behavior never wakes the model. An explicit conversation may use
fresh anonymous face/hand counts and attention context; that summary is excluded
from durable activity episodes. Raw passive images, PCM and individual tracking
IDs are not sent to the model or stored. The user's clarified context allowance
is recorded in ADR-0.

Settings live separately from character learning. Both passive sensors start
disabled and remember opt-in. A touch reveals the bottom-right gear for eight
seconds; its overlay includes purr controls. Camera and sound activity indicators
are independent of gear visibility. Failed preference writes cannot prevent
stopping capture in the current session.

## 3. Files changed

- Shared behavior: `visual_attention.py`, `visual_replay.py`, `acoustic.py`,
  `activity.py`, `mind.py`, visual scenarios and associated tests.
- Face: `native/face.hpp`, `native/face.cpp`, native interruption/tilt tests.
- Phone: `camera-bridge.hpp`, `camera-view.qml`, `settings-panel.hpp`,
  `phone-face.cpp`, `vision.py`, `voice.py`, `phone-app.py`, runtime assembly and
  capability/protocol/ownership/device test runners.
- Assets: pinned vision manifest, model licenses and runtime provenance.
- Documentation: README, build/interaction/architecture/validation guides,
  acknowledgements, foreground-awareness guide and this implementation record.

## 4. Tests executed

- Full workstation runner: 16 suites, 188 Python checks, both Node suites and
  both native executables passed.
- Ten deterministic replay scenarios, including shared desk, hand approach/touch,
  aborted reach and lifecycle/ownership transitions.
- Expanded portable runtime checker: deterministic replays plus isolated service,
  persistence and identity checks passed.
- Real ARM64 offline detector checks: public face/palm fixtures detected their
  expected classes on every repeated pass. This is not an accuracy benchmark.
- Isolated physical-phone checks: opt-in default/persistence, gear visibility,
  menu presentation, local sampling, no microphone/conversation from vision,
  model independence, foreground cleanup, explicit camera preemption/resumption,
  failed-save opt-out and production character preservation. The final run passed
  all 26 checks, including a suspended detector's recovery and explicit JPEG
  still capture. Passive acoustic capture stayed off throughout.
- Acoustic signal and ownership tests use synthetic PCM/mocked recorders only.

Raw device reports and settings screenshots are kept in ignored
`local-artifacts/evidence/adr0-perception/`. They are not publication artifacts.

## 5. Measurements

| Workload | Result |
| --- | --- |
| Fresh camera-off comparison | 59.9986 fps; frame p95 16.9257 ms |
| Two-minute passive-camera run | 60.0001 fps; frame p95 17.1196 ms |
| Local face/palm inference | 389–399 ms/frame; 68.3 MiB RSS; approximately 66.6% of one core |
| Face/camera process | 123.8 MiB RSS |
| ARM64 public fixtures | Face confidence 0.92; palm confidence 0.8664; approximately 401 ms warm combined inference |
| Battery telemetry during charging run | 3%; battery temperature 24.9°C → 25.5°C |

CPU percentages are process tick deltas relative to one core. ADB test processes
were restricted to the six lower-capacity CPU cores; an affinity comparison on
the two higher-capacity cores was unavailable. No system power settings changed.
Battery telemetry during charging cannot establish battery-life or power cost.
No physical-touch latency samples or live-person detection benchmark were taken.

## 6. Observed behavior

Simulations demonstrate brief face attention followed by comfortable disengagement
and occasional return glances. A hand can interrupt face interest and keep gaze
until a fresh observation loses it or deliberate interaction ends the reach.
The continuous-hand correction below supersedes the initial occlusion/dwell
policy. Retreating hands produce no fabricated physical interaction, voice
session or model request. These are simulated behavioral observations.

In the initial automated phone checks, camera frames reached local CPU inference
while rendering continued near 60 fps. Camera sessions and foreground changes
correctly released/resumed passive ownership. Real detector execution was
separately verified on public fixture images. Those checks did not observe a
live person/hand sequence; subsequent hands-on reports are recorded below.

## 7. Regressions and limitations

An initial full-screen settings redraw at 4 Hz degraded frame pacing. Event-driven
redraws restored the measured baseline. Final screenshots were checked at
1080×2340: the ordinary face is visible with the idle gear hidden, and the
settings overlay leaves Pip and the voice controls visible below it.

Palm detection is a hand-presence approximation: close hands, fingertips,
occlusion and unusual angles may fail. Proximity uses apparent size change,
not measured depth. Head-pose/mutual-attention estimation is not implemented.
Broader acoustic threshold and self-noise quality remain coverage follow-ups;
real microphone ownership/handoff has isolated phone coverage.

## 8. Hands-on acceptance and remaining follow-ups

On **29 November 2026**, the user accepted appropriate hand/face responses and
good transitions from following into petting, thinking and talking. This closes
the current build's hands-on tuning review. Earlier requests for further gaze
tuning in the chronological notes below are superseded by this acceptance.

Technical measurement closeout still requires paired sensor-on/off touch-response
measurements and sustained unplugged power/thermal comparisons. The ten-minute
foreground observation, short paired frame-pacing runs and ordinary-use Qt touch
counters provide partial evidence, with their limits documented below.

Further coverage can extend detection across lighting, people, hand angles and
distance; physical pickup/hold, aborted-reach and repeated tap/rearm trials;
other room-noise and purr/self-noise conditions; and comfort after novelty fades.
These are documented follow-ups to the accepted hands-on build. Precise gaze
calibration and rotation-responsive UI remain deferred.

| Acceptance area | Evidence and accepted behavior | Remaining coverage or follow-up |
| --- | --- | --- |
| Model-independent behavior and bounded observations | Host/replay checks and isolated phone tests with an unreachable model endpoint | Live scene reliability, including lighting and hand angles |
| Remembered opt-in, hidden gear, portrait overlay and immediate opt-out | Isolated phone checks, reviewed screenshots and user opt-in during cradle use | Rotation-responsive UI deferred |
| Face interest, habituation and return glances | Deterministic policy/replay coverage; user accepted current face responses after camera corrections and longer dwell | Longer shared-desk comfort; the earlier live comparison cannot rank policies |
| Continuous hand following and deliberate-interaction priority | User accepted face/hand responses and following-to-petting, thinking and talking transitions; policy/native and synthetic phone checks | Separate hold/pickup and repeated tap/rearm trials; broader detection conditions; precise pupil alignment deferred |
| Camera ownership, stale data and detector failure | Actual camera preemption, foreground cleanup, stalled-worker recovery and freshness checks | Longer everyday operation |
| Separate acoustic awareness | User found sound responses snappy and appropriate during quiet hours; purr feel accepted; synthetic PCM checks and 33 isolated phone checks cover microphone ownership and failures | Other room-noise conditions, controlled self-noise trials and separate physical PTT gesture coverage |
| Existing character and preferences | Isolated test profiles, runtime identity/activity checks and deployment checksum verification; user accepted petting/thinking/talking transitions | Continuing personality and activities over longer everyday use |
| Responsiveness and cost | Paired short frame pacing, longer foreground observation and 775 real Qt touch-event samples at 33.06 ms p95 | Paired touch-response and power measurements; full input-to-photon latency unmeasured |

## 9. Deployment and follow-up record

The candidate was initially installed with passive sensors disabled. The user
subsequently opted in to both sensors, reviewed hand/face and sound behavior,
and accepted the current build's hands-on tuning on 29 November 2026. Remaining
technical measurements and coverage follow-ups are listed in section 8; no
further behavior tuning is requested for this build.

**Final deployment/visual QA:** completed. The first two full-upload attempts lost
USB before replacing the installed runtime. After reconnection, all 3,628 files
in the staged archive were verified against the tested candidate and the runtime
was swapped with the previous version retained. Existing model configuration,
character profile and environmental policy were preserved. Character, master
feedback and purr-profile files matched their pre-install checksums exactly.

The installed application started successfully with face, voice and local vision
services available. Foreground/visibility were confirmed, speech recognition was
ready, the tuned breathing purr remained selected, and both passive sensor toggles
and captures were off. Startup presentation measured approximately 59.63 fps /
17.39 ms p95; this short startup observation is separate from the paired
two-minute workload above. Experiential acceptance was still open at that stage.

During the subsequent hands-on review, the user enabled both passive sensors
through settings. Live status confirmed an available visual observation feeding
local gaze, and idle sound capture became active with local onset events. This
confirmed the real capture paths after user opt-in; gaze, sound responses and
physical microphone handoff had not yet received the later review recorded below.

### Gaze pacing follow-up

The user's first observation was that hand tracking appeared correct, but eye
movement was too rapid. The follow-up update slows and speed-limits ambient gaze,
lengthens fixation/return-glance pauses, and delays the first idle glance after
visual release. Deliberate touch keeps its fast response.

The worker now retains an early-arriving newest frame until inference is due;
confirmed targets stay present through processing latency, and the visual lease
bridges the next inference without exceeding the one-second capture-age bound.
This prevents timing gaps from generating an idle glance followed by reacquisition.

Validation: 16 visual-attention tests, 15 worker tests, 10 replay tests, both native
executables, ARM64 build and the ten-scenario runtime smoke check passed. The
three changed runtime files were installed with rollback copies, and sensor/purr
settings checksums stayed unchanged. A short live check measured about 59.82 fps /
16.99 ms p95, with all 120 sampled observations fresh. That sample contained no
active target pursuit; the calmer hand-tracking feel still needs user review.

### Continuous hand-follow correction

The user clarified that animation speed was acceptable; the problem was too many
competing animations. The slower damping/speed limit was removed and the original
quick gaze restored. A detected hand now owns attention continuously, without a
dwell timeout, habituation breaks, return glances or changing approach expression.
Hand focus preempts an old ambient offer and suppresses new ambient expressions,
remarks and acoustic reactions. Deliberate touch/voice/UI interaction still wins.

A fresh frame losing the hand ends following, with a quiet pause before unrelated
attention. Contact ends that reach until a subsequent hand-absent observation
rearms it. A monotonically increasing interaction revision handles short taps
that fall between worker polls and rejects results captured before that action.
The ADR's current-build hand policy records this user-requested exception to
stationary-hand habituation.

The update passed 195 Python checks across the full host runner, both Node suites,
both native executables, the ARM64 build and all eleven deterministic scenarios.
An isolated phone run passed 31 checks. Five of those use explicitly synthetic
hand/timestamp inputs to verify ownership, short-tap cancellation and display
counter arithmetic; they are not real detection-latency measurements. Character
data was unchanged, and installed sensor/purr settings matched their checksums.

Metadata-only timing counters and `measure-tracking.py` are installed for the
later hands-on study. They distinguish capture-to-detection from accepted
detection-to-prepared-frameSwapped and total capture-to-frameSwapped latency.
No compositor/panel latency or true physical hand-entry MTTD is claimed. The
collector smoke check completed without an active hand, so real trial statistics
remain open. Post-update presentation was approximately 59.70 fps / 17.07 ms p95.

### Timing-observer validation

The metadata-only collector now records distinct detector observations separately
from accepted/presented hand updates, joins them by capture time, and retains
touch, interaction revision, settings and voice context for unmatched detections.
It reports skipped detector/native samples instead of assuming full coverage.
Latency distributions remain conditional on accepted updates and cannot establish
hand-detection recall or true scene-entry MTTD.

All 19 transport/observer checks passed, including three added checks for delayed
presentation joins, deduplication, suppressed hands, observer gaps and pre-window
exclusion. A 15-second live smoke check recorded 27 distinct detector frames,
no observer gaps and no detected hand; no hand-response latency was inferred.
Only the standalone collector changed on the phone; Pip stayed running with
the user's existing sensor and purr settings.

### Ten-minute foreground resource observation

A read-only observer sampled the already running production profile every two
seconds for 600 seconds (300 observations, 598.07 seconds between first and last
samples). Both sensors were already opted in by the user. Settings and behavior
were unchanged, and no images, audio or conversation content were recorded.

| Measurement | Observation |
| --- | --- |
| Foreground, visible, active camera, fresh visual data, active sound capture | All 300 samples; no status-query failures |
| Application cumulative FPS counter | 59.990–59.991 |
| Sampled rolling frame-interval p95 | 16.98–17.75 ms |
| Sampled capture-to-detection latency | Mean 154.77 ms; p95 179.19 ms |
| Sampled combined face/palm inference | Mean 131.90 ms; p95 141.41 ms |
| Camera / detector counter rate | 1.903 / 1.904 frames per second |
| Vision worker | 25.52% of one core; 69.50 MiB RSS throughout |
| Face/camera process | 76.86% of one core; 143.81–143.88 MiB RSS |
| Voice / mind processes | 4.66% / 3.13% of one core; 291.86 / 22.39 MiB RSS throughout |
| Reported CPU thermal channels | 47.9–62.1°C across sampled channels |
| Reported modem-skin / battery temperature | 41–42°C / 30.7–31.3°C |
| Battery telemetry | 31% → 30%; reported Charging throughout |

The four observed process PIDs stayed unchanged. These are sampled measurements
of an uncontrolled desk scene with the existing profile, not a paired sensor-cost
experiment. FPS is cumulative since the application's metric reset; each frame
p95 covers its rolling window, rather than a pooled ten-minute distribution.
Detector timings cover the latest processed frames at observation time, not all
frames or specifically hand-positive frames. CPU percentages are relative to one
core. The vendor thermal field named `soc` was excluded because its units were
not established and its values coincided with charge percentage.

The observer saw hand-follow ownership in 13 samples but had no synchronized
physical hand labels. This cannot establish gaze alignment, hand-detection
accuracy or true scene-entry MTTD. At the nominal two-Hz sampling limit, entry
can precede the next sampled frame by roughly half a second; capture-to-detection
does not include that wait. Charging telemetry cannot isolate application power
or establish battery life. The raw metadata and derived summary are retained in
ignored `local-artifacts/evidence/adr0-perception/foreground-performance-10m*.json`.

The [timing procedure](../PERCEPTION.md) remains available for a synchronized
study. The following user report provides qualitative hand-interaction evidence.

### User hand-tracking review — 28 November 2026

The user reported unreliable apparent hand detection in poor lighting. Turning
on a desk lamp made Pip appear to see and actively track the hand. They confirmed
that transitions from following to petting and disengagement look good. This
accepts the hand-following and petting criteria in the observed setup; it does
not establish reliability across lighting conditions or measured MTTD/MTTR.

The pupils appeared slightly misaligned with the target. The user accepts that
for the current build and defers adjustment. Current gaze uses normalized target
position directly; there is no camera-to-display gaze calibration. Camera/eye
separation can contribute to the apparent offset, and the image-position to
rendered-gaze scale/center also needs calibration before attributing the cause.
No runtime tuning was made in response to this report.

### Acoustic ownership and failure follow-up

The existing voice owner, local PCM onset policy, procedural tilt/blink and
`pip-guard` were reused. Isolated testing found that freezing voice could leave
its passive recorder running after opt-out: the same frozen event loop was
responsible for closing it. Passive capture now requires an independent guard
with absolute monotonic permission deadlines. A grant is required before the
recorder starts; renewals cannot outlive the last confirmed foreground/consent
sample plus 500 ms. Expiry, pipe closure or parent death ends capture. Normal
recording/playback retain the original direct-exec guard. Native sound status
and the activity indicator expire after two seconds without a heartbeat.

Changed files are `process-guard.cpp`, `voice.py`, `phone-face.cpp`,
`test-process-guard.py`, `test-voice.py`, `test-acoustic-phone.py`, the aggregate
test runner and the architecture/interaction/perception/validation guides.
The ARM64 build and all 207 Python checks across 17 suites passed, alongside both
Node suites and both native face executables. Eight checks exercise the real
host guard; 39 exercise voice behavior with synthetic PCM/mocked recorders.

The final isolated phone run passed all 33 checks. It used a fresh test character,
separate consent, disabled camera/haptics and an unreachable model endpoint.
Real microphone capture was handed to push-to-talk three times, cancelled before
transcription, and excluded during actual playback of a short synthetic utterance.
Foreground cleanup, remembered opt-in/out, failed-save opt-out, frozen-owner
release, voice-crash cleanup and stale sound status were verified. Synthetic
onset metadata exercised the existing procedural tilt, rate limit, stale-event
rejection and overlay suppression, with response verified again after closure.
These synthetic onsets are not real acoustic detection-quality evidence.

| Final phone measurement | Result |
| --- | --- |
| Three push-to-talk begin command responses | 20.73, 24.06, 36.80 ms |
| Cancel to resumed passive recorder | 293.13, 303.06, 318.76 ms |
| Background / healthy opt-out to released recorder | 59.81 / 55.90 ms |
| Opt-out with voice deliberately frozen to released recorder | 382.42 ms |
| Additional guard process, one-minute foreground observation | 1.55 MiB RSS; 0.43% of one core |
| Rolling frame p95 during that observation | 17.01–17.07 ms |

The timings above use control commands and polling, not physical touch or first
audio-sample latency. The resource observation sampled every two seconds; both
captures stayed active, with one guard and one recorder at all 30 samples. This
does not isolate application power or establish sustained battery cost.

Production character, sensor/purr preferences and calibration matched their
pre-test and pre-install checksums. The three installed runtime files match the
tested candidate, with rollback copies retained. Normal Pip was restored with
the user's two sensors enabled, the tuned breathing purr selected, speech ready
and foreground camera/sound capture healthy. A short post-start check reported
59.69 cumulative fps and 17.08 ms rolling frame p95.

Detailed reports remain in ignored `local-artifacts/evidence/adr0-perception/`:
`acoustic-stalled-owner-before.json`, `acoustic-phone-final.json`,
`lease-guard-observation.json`, and `acoustic-installed-status.json`.

The remaining acceptance needs human observation: responses across other desk-noise
conditions, purr/residual self-noise, physical hold-to-talk/pickup transitions,
comfortable face attention over ordinary desk work and enjoyment over time.
Precise gaze calibration remains deferred at the user's request. No further
automatic threshold or expression changes are justified by these checks alone.

### User sound and purr review — 28 November 2026

With Pip in quiet hours, the user reported that sound responses seem snappy and
appropriate, and that purring still feels good. This provides positive human
review of acoustic responsiveness/appropriateness and retained purr feel in the
observed setting. It does not separately test whether Pip rejects its own purr
noise, or establish behavior across other noise conditions. No quiet-hours,
threshold, purr or expression settings were changed in response.

### Ordinary-use touch timing and policy comparison

A read-only status inspection found 775 physical Qt input events and 775 retained
latency samples, with no synthetic control events. Input receipt to frame swap
was 33.06 ms p95. The ordinary installed session reported 59.93 cumulative fps
and 17.59 ms rolling frame-interval p95, with camera/sound capture active at
inspection. The earlier breathing-purr exercise had 4,096 retained touch samples
at 32.66 ms p95 and 17.59 ms frame p95. This supports consistency at the existing
application timing boundary, without establishing a paired comparison or full
hardware input-to-photon latency. Touch events are not independent gestures;
aggregate counters do not label the sensor/gesture condition of every event.

The existing `visual_replay.py` now supports offline comparison of all five ADR
evaluation conditions against identical idealized detections and controls. It
reuses production anonymous geometric association for the reference conditions
and the unchanged production policy for anticipatory behavior. Baseline has no
visual ownership, reactive acknowledges a new face for 0.6 seconds, tracking
continuously selects the largest apparent face, and social runs the face policy
without hand detections. Apparent area is not measured distance. None of these
references adds a production mode or changes the installed phone.

| Condition, 20-second shared-desk fixture | Face ownership | Longest fixation | Released visual control |
| --- | --- | --- | --- |
| Baseline | 0 s | 0 s | 20 s |
| Reactive | 0.6 s | 0.6 s | 19.4 s |
| Tracking | 20 s | 20 s | 0 s |
| Social | 4.8 s | 1.6 s | 10.8 s |
| Anticipatory, no hand in this scene | 4.8 s | 1.6 s | 10.8 s |

The remaining 4.4 seconds in social/anticipatory are gaze aversion, not released
control. In the continuous-hand fixture, anticipatory attention follows for
4.7 seconds without a break until contact, then rearms only after withdrawal;
the second episode lasts 2.1 seconds. The face-only references never follow a
hand. These time-weighted ownership metrics do not count animations or establish
detection accuracy, latency, comfort or naturalness.

The 21 visual-attention checks passed, including three new comparison/metric
checks. All five production visual fixtures passed comparison execution; all
eleven default replays and the portable runtime checker passed. Their eleven
trace hashes exactly match the earlier hand-follow build. Changes are limited
to `visual_replay.py`, its host checks and documentation. No phone restart,
sensor setting change or character-state mutation was needed.

Local evidence is `physical-touch-observation.json`, `continued-status.json`
and `policy-comparison.json` under ignored
`local-artifacts/evidence/adr0-perception/`. The physical five-condition
comparison and longer shared-desk judgment still need a person; the offline
comparison does not replace them. Paired power testing also requires an
appropriate charging/unplugged setup. Gaze calibration remains deferred.

### Live comparison, camera normalization and face dwell follow-up

The isolated phone runner reuses the existing vision policy factory, renderer
and camera owner. Reference policies gained the live tick/interrupt interface;
each condition uses a fresh test character, saved purr configuration, sound and
motion/light inputs off, and an unreachable model endpoint. The smoke run passed
38 readiness/lifecycle checks across all five conditions. The expanded host suite
passed 214 Python checks across 17 suites, both Node suites and both native face
executables; the portable checker passed all eleven deterministic replays.

The user then completed five one-minute conditions (26 readiness checks passed)
and reported no obvious difference until the hand-enabled fifth condition. Face
detections were intermittent, so this was not accepted as a policy ranking.
They confirmed their whole face was clearly visible in a local front preview.
No preview image was captured or retained.

A local four-orientation probe found only 2/41 original frames above the existing
0.75 face threshold; rotating those frames 180 degrees yielded 40/41. The native
adapter now distinguishes the libhybris/OES rotation convention from generic Qt
frames. The upright candidate had 34/42 frames above threshold at zero diagnostic
rotation, and no above-threshold faces at the other three rotations. Its live
worker reported faces/visual attention at 64/76 status polls, versus 4/76 before.
These numeric probes contain no images and do not establish recognition accuracy.
The candidate's start cue was late, so its pose/timing was not a controlled trial.

The user subsequently isolated a horizontal-only gaze reversal. The adapter now
uses the OES producer's existing horizontal mirror rather than applying it twice;
generic frame handling keeps its original correction. Both axes were then
confirmed correct by the user. The ARM64 build passed with warnings as errors;
31 camera/device regressions and nine mirror/generation readiness checks passed.
The normal installed runtime reports applied rotation 90 and no extra horizontal
mirror. Character, sensor/purr preferences and calibration were preserved.

This backend distinction is supported by the different coordinate conventions
documented in [Qt's camera orientation source](https://raw.githubusercontent.com/qt/qtmultimedia/5.15/src/multimedia/camera/qcamerainfo.cpp)
and [Android's image-coordinate specification](https://developer.android.com/media/camera/camera2/Dynamic-depth-v1.0.pdf).
The particular OES correction is established by the device probe, not by assuming
that every backend behaves identically. Other placements/backends remain unverified.

The user clarified that face tracking is definite, but disengagement is too quick.
First face looks now target 2.6 seconds instead of 1.6; return glances target 1.2
instead of 0.8. The shared attention policy retains bounded gaze breaks,
habituation, source expiry and immediate hand/touch precedence. Its 26 visual
checks and all eleven replays passed, including new coverage for longer looks
at two-Hz input and interruption during the extended fixation. In the updated
20-second desk replay, face ownership is 7.7 seconds, the longest look is 2.6,
and released visual control is 7.9 seconds. Earlier replay numbers above describe
the previous timing. This intentionally changes visual traces.

The timing module was installed with a rollback copy and protected-state hashes
unchanged. The larger ADR goal remained paused during this specific follow-up
for longer face attention. The user's subsequent acceptance below closes the
current pacing review; measurement and coverage follow-ups remain in section 8.

Evidence is retained locally under ignored `local-artifacts/evidence/adr0-perception/`:
`live-comparison-review.json`, `live-comparison-review-summary.json`,
`face-orientation-comparison.json`, `face-upright-session.json`,
`upright-device-proof.json`, `mirror-smoke.json` and the installed-status records.

### Hands-on acceptance — 29 November 2026

The user confirmed that Pip reacts appropriately to hands and faces, and that
transitions from following to petting, thinking and talking all feel good. They
consider ADR-0 ready to close from a hands-on fine-tuning perspective. This
accepts the installed portrait-cradle build, including the longer face dwell;
no further behavior changes or phone experiments were made for this sign-off.
Paired touch-response and unplugged power/thermal measurements remain technical
closeout items. Broader physical coverage and deferred calibration/rotation work
are tracked in section 8.
