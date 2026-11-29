# Foreground perception

[README](../README.md) · [ADR-0](adr/adr-0.md) · [Architecture](ARCHITECTURE.md) · [Build](BUILD.md)

Pip can use its front camera to notice anonymous faces and palms, select a
temporary visual target, and direct its existing procedural face toward it.
Detection and attention run locally without a model endpoint. The implementation
extends the existing companion, touch, voice, camera, and activity systems.
An independent, optional sound-awareness control enables local acoustic onset
cues; it has not yet been exercised with the phone microphone.

## Controls and placement

Passive vision and sound awareness are off for a fresh profile. Touching Pip reveals a settings gear
for eight seconds; open **Pip settings** and toggle **Passive vision**. The same
panel provides separate **Sound awareness** and purr controls. Both perception preferences persist across restarts in
`~/.local/state/pip-phone/preferences.json`, independently of character learning.
Invalid or unreadable preferences default vision to off. Disabling vision stops
capture even if saving the preference fails; a failed save is shown in settings.

A green **Camera awareness** indicator remains visible while passive capture is
active. Settings distinguish a paused/unavailable camera from unavailable local
detection. The preference can remain enabled while capture is paused: Pip must
be visible and active, and an explicit camera session takes priority. Background
or lock-screen monitoring is not supported. Opening settings releases visual
gaze so the panel can be operated normally.

Place the Fairphone upright in portrait orientation, with its front camera
unobstructed and facing the shared workspace. The adapter uses the camera's
reported sensor orientation and normalizes samples into portrait display-facing
coordinates before detection. The validated libhybris/OES path uses the Android
rotation convention and the producer's existing horizontal mirror. Applying the
generic Qt correction and an extra mirror caused inverted input/reversed gaze;
the generic mapped-frame path retains its separate correction. A hand moving on one side of the
display should draw Pip's gaze to that side. Physical verification is still
needed for this mapping; landscape, upside-down placement, other camera backends,
and automatic orientation adaptation are not established capabilities.

## Local behavior and reuse

[`visual_attention.py`](../companion/visual_attention.py) associates detections
using geometry and short-lived track IDs. It selects targets using novelty,
motion, approximate apparent growth, and accumulated attention. Brief fixation,
disengagement, return glances, and hand priority are selected locally; gaze does
not continuously follow the nearest face. Once a hand is selected, it keeps
attention until a fresh observation loses it or a deliberate interaction ends
that reach. It has no timed gaze breaks, return-glance sequence or changing
approach expression. Competing ambient expressions, remarks and sound reactions
yield to hand following. After contact, the hand must leave detection before
another reach can start. Geometric tracks remain briefly for association, but a
missing hand no longer owns gaze. Stale observations expire; new capture
generations clear previous tracks and attention.

Eye animation retains its original quick response; calmer behavior comes from
fewer competing changes of attention. Initial face looks last about 2.6 seconds
and return glances about 1.2 seconds, giving each look time to settle. Hands and
deliberate interaction still take priority. A confirmed target remains
present while the next frame is processed; a newer frame missing it establishes
occlusion. The worker retains the newest frame until inference is due, avoiding
capture/inference timing gaps that would otherwise cause idle glances.

For timing experiments, `measure-tracking.py` collects metadata only, without
enabling sensors or recording images/audio. It reports capture-to-detection,
detection-to-first-prepared-frameSwapped, and total capture-to-frameSwapped
means/percentiles for accepted hand updates. It also distinguishes raw hand
detections from actual hand-follow ownership and records touch/revision changes.
The report joins observed detector frames to presented updates by capture time,
lists unmatched positive frames with their interaction context, and counts gaps
in the observer. A detected hand suppressed by touch or another deliberate
interaction is not automatically a tracking failure. Latency percentiles describe
accepted updates; they do not measure detection recall or success rate.
Compositor/panel latency is excluded. Capture-to-detection does not include the
wait before a sampled frame, so true hand-entry MTTD needs a synchronized external
entry cue. No actual hand-entry latency claim is made by the built-in counters.

Run on the phone after enabling passive vision:

```sh
python3 measure-tracking.py --duration 60 --output /tmp/pip-tracking.json
```

For the first hands-on trial, leave the front camera unobstructed with no hand
for five seconds, move an open palm across its view for fifteen seconds, then
hold it still for fifteen seconds. Tap the screen while keeping that hand
visible for five seconds: following should stop. Remove the hand for five
seconds, then reintroduce and move it for the final fifteen seconds. Check gaze
direction, continuous ownership and rearming separately. Record the person's
observations alongside the metadata; the script cannot determine whether a hand
was physically visible but missed by the detector. This trial checks behavior
and pipeline timing. True entry-to-response timing needs a synchronized external
observation of hand entry and the display, rather than the scheduled trial cue.

The shared [`Face`](../companion/native/face.hpp) retains ownership of procedural
gaze, expression, blinking, and physical interaction. Visual behavior holds a
short, expiring gaze lease and can add a small procedural eye tilt. Touch,
deliberate conversation, explicit camera/search presentation, and settings take
precedence. The existing touch recognizer and motion sensing determine actual
petting, hold-to-talk, and pickup behavior. A visible approaching palm is only an
attention cue: it cannot fabricate contact, open a voice session, invoke a tool,
or request model inference.

Shared perception/continuity/activity mechanisms remain in place. Camera
tracking is transient and does not train identity, change learned touch
preferences, create autobiographical visual episodes, or replace activity
suspension/resumption. The replay infrastructure now accepts visual observations
and exercises the same deterministic attention policy on the host.

## Camera ownership and bounded work

The existing Qt camera bridge owns acquisition for both passive vision and
explicit camera conversations. Passive capture uses the front camera, yields
before explicit camera ownership, and resumes when the foreground/ownership
conditions permit. Losing foreground activity or turning the toggle off releases
passive capture and invalidates its sampling generation. Camera failure leaves
the ordinary companion available.

The bridge samples at most two JPEGs per second, with a 320-pixel longest edge.
Capture JPEGs remain in memory and are sent over a private runtime Unix datagram
socket. Each packet is limited to 60 KiB. A small header carries the actual
dimensions, orientation, monotonic capture time, and generation.

[`vision.py`](../companion/fairphone/vision.py) runs in a separate supervised
process. It drains queued packets to the newest frame and caps inference at two
frames per second. It validates dimensions before JPEG decoding, rejects frames
older than one second or from an obsolete camera generation, and discards
results that finish after the deadline. Detection uses one OpenCV CPU thread;
OpenCL and hardware inference acceleration are not assumed. Processing stays
off the renderer's path. Worker failure reports unavailable detection and leaves
the face, touch, voice, and local fallback running.

The worker exposes bounded status on `vision.sock`, receives camera packets on
`vision-frames.sock`, and sends anonymous attention commands to the existing
`face.sock`. Diagnostic state contains availability, counts, timing, and error
classes; it does not contain camera images, landmarks, biometric descriptions,
or raw inference output. Late frames cannot regain control after a camera
disable/re-enable or ownership transition.

## Local frames and conversation context

Passive camera frames are neither saved nor transmitted to an external service.
There is no facial recognition, persistent person identity, full gesture
recognition, or emotion classification. Passive vision does not authorize
microphone capture. Palm
detection is an inexpensive hand-presence approximation and may miss unusual
angles, heavy occlusion, fingertips, or hands very close to the camera.

With passive vision enabled, a deliberately requested conversation may include
a fresh anonymous summary: face count, hand count, and Pip's current attention
state. This summary can reach the configured model endpoint along with that
conversation. It contains no passive camera image, landmark, or track ID.
Vision observations never wake the asynchronous director on their own, and the
summary is excluded when capture is unavailable, stale, or from an obsolete
generation. It does not enter durable passive visual episodes.

This conversation-summary allowance follows the implementation clarification to
ADR-0's original local-only passive-data boundary. Explicit user-initiated camera
conversations retain their separate existing image transport and privacy
behavior; enabling passive vision does not open one.

## Optional sound awareness

**Sound awareness** is a separate, persistent, default-off microphone opt-in,
stored as `passive_acoustic` in `preferences.json`. An amber **Sound awareness**
indicator appears while its recorder is active. It requires a fresh foreground
status and yields to push-to-talk, camera/voice conversation, playback, and other
explicit speech work. Disabling it closes the optional recorder and discards
pending PCM. The existing voice service owns microphone acquisition, avoiding a
second independent audio owner.

[`acoustic.py`](../companion/acoustic.py) consumes small in-memory mono PCM
blocks, estimates level changes and coarse zero-crossing bands, and emits bounded
onset cues with warm-up, cooldown, and habituation. These cues can produce a
brief local alert/tilt. They do not identify sounds, recognize speech, estimate
direction, open a conversation, or invoke the model. Passive audio does not
enter Vosk, a transcription queue, a recording file, or model context.

Playback/interaction state, explicit haptic suppression markers, and polling of
the haptic owner's status pause capture around Pip's own sounds. Delayed audio
is discarded rather than replayed into perception. Host tests use synthetic PCM
and mocked recorder ownership to check these boundaries. A separately tested
capture guard requires an expiring permission lease and stops the recorder even
if the voice worker freezes. Native sound status and its indicator also expire
when the worker stops reporting.

After installation, the user separately enabled sound awareness in settings.
Live status then confirmed active idle microphone capture and local onset events.
Subsequent isolated phone checks verified real recorder handoff to push-to-talk,
cancellation before transcription, capture exclusion during actual local speech
playback, foreground/opt-out release, persistence and failed-save behavior. A
frozen-owner test exposed a lingering recorder; the permission lease fixes that
failure. Synthetic onset metadata separately verified the procedural tilt and
response suppression; it does not validate real sound thresholds. Those
thresholds were subsequently reviewed positively by the user during quiet hours:
sound responses seemed snappy and appropriate, and purring still felt good.
Other room-noise conditions and physical purr/self-noise rejection remain open.
See the [device validation procedure](VALIDATION.md).

## Models and packaging

The pinned initial CPU implementation uses OpenCV headless 4.11.0.86, NumPy
2.2.6, YuNet 2023mar face detection, and MediaPipe 2023feb palm detection from
OpenCV Zoo. Models are approximately 233 KB and 3.91 MB respectively. YuNet is
MIT licensed; the palm model/example are Apache-2.0 licensed. The palm adapter
generates fixed SSD anchors, performs confidence filtering and nonmaximum
suppression, and discards landmark outputs.

See [the pinned manifest](../companion/fairphone/vision-assets/manifest.json)
for download URLs and checksums, and [provenance](../companion/fairphone/vision-assets/README.md)
for primary upstream links and retained licenses. ARM64 Python wheels and
weights are extracted into the application's `assets/vision/` tree by
`prepare-foundation.py`; no phone package installation is needed. Vision has a
separate dependency path from voice/TTS so its NumPy version does not replace
the neural speech runtime's version.

## Verification and outstanding evaluation

The replay runner can compare the ADR's five visual conditions offline:

```sh
python3 companion/visual_replay.py all --compare --output /tmp/pip-policy-comparison.json
```

Baseline releases visual attention; reactive acknowledges each new anonymous
face for 0.6 seconds; tracking follows the largest apparent face continuously;
social uses the production face policy; anticipatory uses the complete current
policy with hand priority. Reference policies reuse anonymous geometry
association and receive identical idealized detections/control schedules. These
are evaluation references used in replay and isolated phone trials, not settings
or new production modes.

Time-weighted metrics report face/hand ownership, released time, episode counts
and longest fixations. They exclude idle animation, blinking, rendering, detector
errors and physical latency. In the 20-second shared-desk fixture, social attention
looks at the face for 7.7 seconds with a longest fixation of 2.6 seconds, compared
with 20 seconds continuously in the tracking reference. Such comparisons explain
policy behavior; they cannot establish which condition feels natural on the
phone. The ADR's physical comparison requires participant observation.

The [live comparison runner](../companion/fairphone/compare-attention-phone.py)
stages those same references in a temporary phone runtime. Each condition has a
fresh isolated character, the saved purr configuration, sound awareness off,
motion/light inputs off and an unreachable model endpoint. The baseline keeps
passive vision off; the other conditions use the same camera/detectors. Normal
Pip's policy and saved relationship state are preserved.

From the repository, with one phone selected in ADB:

```sh
adb shell mkdir -p /tmp/pip-live-comparison
adb push companion/fairphone/compare-attention-phone.py companion/visual_replay.py \
  companion/visual_attention.py /tmp/pip-live-comparison/
python3 companion/fairphone/pip-phone.py stop
adb shell python3 /tmp/pip-live-comparison/compare-attention-phone.py \
  --root /home/phablet/.local/share/pip-companion --seconds 60 \
  --output /tmp/pip-visual-review.json --restore-installed
```

The runner announces each condition after startup. For each minute, keep face
and hands out of view for three seconds, then return, move/look away, introduce
an open hand, pet Pip, withdraw and spend the remaining time ignoring it. Supply
human observations separately: whether attention feels intentional, intrusive,
comfortable or too passive. Labels are visible and the order is not randomized;
this is exploratory evaluation. `--conditions` can select/reorder conditions.
Assess pickup and deliberate conversation separately in restored normal Pip.

Add `--smoke` for three seconds per condition plus foreground/opt-out checks.
Its `readiness_passed` result establishes acquisition and lifecycle only;
`human_review` stays empty until a person supplies observations. Reports contain
derived counts, gaze output and timing, with no images, audio or track IDs.
The restore option starts normal Pip after cleanup, including on failure.

Host verification includes dependency-free packet-size, timestamp, JPEG-header,
camera-generation, stale-heartbeat, suppression, and failure tests in
[`test-vision.py`](../companion/fairphone/test-vision.py). Attention behavior has
deterministic unit/replay coverage; native tests check gaze expiry and physical
priority. These run through `python3 companion/test-all.py`.

Both detector models loaded and ran with isolated x86_64 versions of the pinned
wheels. Ten upstream face-demo frames produced face detections; the first ten
palm-demo frames produced palm detections in seven frames. Mean inference was
about 28–29 ms per frame on this workstation at a 320-pixel longest edge. This is
a smoke test of model execution, not a detection-accuracy benchmark. A host-only
Unix-socket smoke test exercised a real frame through detection and attention,
then confirmed opt-out suppression. No phone sensor or production character
state was used for those checks.

An isolated 120-second Fairphone 4 run on 28 November 2026 passed all 23
automated device checks with the model endpoint unreachable and the production
character unchanged. It checked real camera-to-worker delivery, absence of
vision-triggered microphone/conversation/director work, explicit-camera
preemption and resumption, foreground release, remembered opt-in/opt-out,
failed-save opt-out, fresh anonymous context, and absence of passive image files.

The final regression passed 26 checks, adding stalled-detector recovery and
explicit still-capture coverage. Settings screenshots were visually reviewed,
and the tested candidate was installed with character/purr checksums unchanged.
Both passive sensors were off at the verified production startup. See the
[implementation record](adr/adr-0-implementation.md) for deployment details.

| Paired workload | App presentation | p95 frame interval |
| --- | --- | --- |
| Fresh camera-off baseline | 59.9986 fps | 16.9257 ms |
| Passive vision active | 60.0001 fps | 17.1196 ms |

These are application presentation measurements; compositor/panel latency is
excluded. There were no physical touch samples in this run, so physical touch
latency and visual-to-touch continuity remain unmeasured. Sampled vision-worker
RSS was about 68.3 MiB, its CPU use about 66.6% of one core, and inference about
389–399 ms per frame. Face/camera RSS was about 123.8 MiB. The battery reported
3% charge and charging throughout; its reported temperature rose from 24.9°C to
25.5°C across the active samples. This short, charging run is not a sustained
thermal or power/battery-life benchmark. The detailed report remains a local
artifact at `local-artifacts/evidence/adr0-perception/device-proof.json`.

The standalone [`test-vision-models.py`](../companion/fairphone/test-vision-models.py)
also passed on ARM64 with public upstream JPEG fixtures: face confidence 0.92,
palm confidence 0.8664, and approximately 401 ms CPU inference. That establishes
execution of both actual models on the phone runtime; it does not establish
live-human detection accuracy, gaze alignment, or behavior with a reaching hand.

**Hands-on acceptance — 29 November 2026:** the user accepted the current
portrait-cradle build's hand/face responses and transitions from following into
petting, thinking and talking. Current-build behavior tuning is complete;
[technical measurements and coverage follow-ups](adr/adr-0-implementation.md#8-hands-on-acceptance-and-remaining-follow-ups)
remain documented separately.

Earlier, the user confirmed active hand tracking and good transitions into
petting or disengagement after turning on a desk lamp. Poor lighting had made
detection appear unreliable. This is qualitative acceptance for that setup;
reliability across people, light levels and hand angles remains unmeasured.
Slight pupil/target misalignment is accepted for this build, with calibration
deferred. The current policy maps normalized image position directly to gaze;
it does not compensate for camera-to-eye geometry or calibrate the rendered
gaze center and scale.

An ordinary-use snapshot has 775 real Qt touch-event timing samples at 33.06 ms
p95 from input receipt to frame swap, with zero synthetic control events. The
older breathing-purr run reported 32.66 ms at the same boundary. This is an
unpaired observation; touchscreen/compositor/panel latency is excluded, and
events are not independent gestures. Paired touch-response and sustained unplugged
power/thermal comparisons remain technical closeout items. Separate physical
hold/pickup coverage and broader detection reliability remain follow-ups.
Apparent human attention/head orientation and reciprocal eye contact have not
been implemented. The user has enabled sound awareness, and live capture/onset
status was observed. Real recorder ownership and self-speech exclusion have
isolated phone coverage. Initial quiet-hours sound responses and purr feel have
positive user review. Other noise conditions, residual self-noise and separate
physical hold-to-talk gesture coverage remain follow-ups;
nonverbal vocalizations remain deferred.

The user's sign-off accepts current hand/face behavior and interaction continuity.
Comfort, habituation and enjoyment over longer everyday use remain longitudinal
follow-ups. Automated tests and model-demo smoke results cannot establish those
long-term experiential qualities.
