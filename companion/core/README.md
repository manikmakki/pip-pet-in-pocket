# Portable creature core

`character.*` and `independent.*` port the existing Python continuity/development
and three independent-play policies into a platform-neutral C++17 library. The host provides clocks, timezone
quiet-hours status, random draws, physical provenance and persistence. There are
no Android, Qt, network or filesystem APIs in this layer.

The character checkpoint retains the Python version-1 schema and ADR-3 subtree.
Unknown surrounding history is preserved; supported attention history is normalized
without executing old pursuits. Production input adapters supply typed physical
origin. A text source label alone does not authorize learning.

`replay.cpp` is an isolated JSON-in/JSON-out harness. From the repository root:

```sh
python3 companion/test-core.py
python3 companion/test-core-independent.py
python3 companion/test-core-purr.py
```

That suite compiles the core with the host compiler, supplies identical inputs
and random draws to the original Python policies, and compares states and
observable decisions. See the [ADR-4 implementation record](../../docs/adr/adr-4-implementation.md)
for verified scope and remaining work. `native/activity-body.*` adapts play to
the shared face and object renderer; a prepared frame needs a current draw
acknowledgement before an action can commit. The asynchronous director remains
to be ported into this library.

`purr.*` preserves the hardware-free Fairphone JavaScript timing model, including
cadence and legacy width modulation, seeded breath variation, live parameter
blending, release, contact leases and hard bout limits. The purr comparison runs
identical timelines through Node and C++, checking actual pulse commands and
inspection fields. Android's motor adapter has separate input-latency accounting;
physical output and feel are outside these host comparisons.

`vocal.*` ports the Fairphone nonverbal eligibility, gains, surprise variants,
duplicate window, quiet/cooldowns, interruption and self-noise settling policy.
A proposal consumes its event once. The host checks current context just before
submission, then confirms only a successful submission at that checked time.
Denied focus, stale plans and unavailable output are dropped. No audio API,
automatic speech or character-learning hook exists in this policy.

```sh
python3 companion/test-core-vocal.py
```

The comparison exercises the original Fairphone audio owner with fake hardware,
including activity/arrival eligibility. Integrated microphone/speech ownership
remains separate unfinished work.

`environment.*` ports the body-local robust baselines, steady-window calibration,
light/motion episodes, grouping, refractory periods and one-shot reaction claims.
`perception.*` ports bounded typed facts, persistence/hysteresis, stale unknowns
and repeated-signature habituation. Both use explicit clocks and source bindings;
Android binds `android.light` and `android.accelerometer`. Body calibration is a
separate snapshot, never character identity or learned experience.

`sensor-filter.*` retains the Fairphone's gravity/peak/jerk conditioning and
logarithmic lux normalization. Input acceleration is m/s²; normalized strength
and peaks are in g. Cached on-change light health is marked explicitly. The
platform adapter owns hardware timestamps, registration and lifecycle revocation.
`native/environment-body.*` applies accepted local expressions, interrupts visible
play without committing stale actions, and claims eligible approved calls once.

```sh
python3 companion/test-core-environment.py
python3 companion/test-core-perception.py
python3 companion/test-core-sensors.py
```

These compare reference timelines, decisions, snapshots and conditioning formulas,
and exercise the real native face/play adapter. They do not establish physical
room-change responses or hardware quality. Android's capture/receipt clock has
a separate JVM check described in its build guide.

`visual-attention.*` ports anonymous geometric association, bounded tracks,
time-based smoothing, face dwell/aversion/return, hand anticipation/follow/rearm,
and one-shot arrival evidence. Stale/unavailable time cannot establish absence;
ownership changes reset evidence while retaining the arrival cooldown. No image,
biometric descriptor, persistent identity or character-learning path exists here.

```sh
python3 companion/test-core-visual.py
```

Eight groups compare Python/C++ decisions and transient snapshots, including
geometry ties/crossings, bounded invalid input, controls and arrival timelines.
The actual `native/visual-body.*` bridge additionally tests capture generation,
interaction revision, physical provenance, touch priority/rearm, leases and
freezing visible play without committing a stale receipt. OpenCV-specific local
detectors live outside this portable policy, in `native/vision-detector.*`.

`acoustic.*` ports the original in-memory sound onset/novelty model: mono 16 kHz
s16le blocks up to 100 ms, RMS/floor adaptation, coarse zero-crossing signatures,
warm-up, hysteresis, cooldown and bounded habituation. Pause discards the envelope
and recalibrates fresh input while preserving transient cooldown/habituation.
The model stores no PCM, transcript, sound identity or direction.

```sh
python3 companion/test-core-acoustic.py
```

Five differential groups compare full Python/C++ state and event timelines using
synthetic PCM. A sixth exercises `native/acoustic-body.*`: physical provenance,
fresh capture and interaction ownership, the local response interval across body
changes, touch/output priority, and frozen visible play without a stale action.
The adapter preserves the existing gaze and adds only the original short curious
expression, tilt and blink; it has no character-learning or speech hook.


`director.*` ports the pure decision contract from `activity.py` and `llm.py`:
normalized decisions, dynamic JSON schema, explicit-turn/tool authority, current
activity replacement checks, scripted choices and exact offline/tool-failure
replies. It owns no network, clock, renderer, activity runtime or character file.
The Android network client and application attention scheduling still need wiring;
this host foundation alone does not enable model-backed conversation.

```sh
python3 companion/test-core-director.py
```

Eleven differential groups compare 177 native contract vectors against unchanged
Python, including optional field defaults, finite numeric/bool boundaries,
Unicode codepoint lengths and Python whitespace, simulation restrictions,
selective wake subscriptions, tool/reply exclusivity, current-turn binding,
ambient-speech rejection and all scripted-fallback branches.


`attention.*` ports the complete activity/attention state machine from
`activity.py`, with explicit clocks and a single request/result queue boundary.
It owns neither a worker nor hardware/network/files. Hosts call `takeRequest()`,
run one asynchronous director job, and post its result through `complete()` before
`step()`. A timed-out request retains its slot until completion; touch/revision
changes reject stale results. Selective wake/coalescing, physical touch recovery,
quiet action refusal, suspension/resumption, rest and offline-neutral restoration
retain the reference behavior. Existing independent play stays a separate owner.

Conversation state includes exact turn binding, eight-message temporary history,
eight reply-status entries, deliberate camera sessions with prior-interest
restoration, and web result/read provenance. Dialogue and web evidence never
enter persistent activity episodes. Fresh anonymous visual facts omit tracking
IDs. Physical and episode-owning source names are host bindings so Android does
not impersonate Fairphone sensors. The actor's close operation never waits for an
external worker; the platform must separately revoke that worker's authority.

```sh
python3 companion/test-core-attention.py
```

Twenty-four groups compare 1008 full timeline snapshots with unchanged Python,
plus malformed persistent-state boundaries. The Android JNI bridge is also
fixture-tested on ARM64; it is not yet the live application director. Model
transport, foreground scheduling, factual source/action integration and atomic
attention checkpoint wiring remain required.

JSON parsing uses the vendored MIT-licensed
[nlohmann/json v3.12.0](third_party/nlohmann/README.md).
