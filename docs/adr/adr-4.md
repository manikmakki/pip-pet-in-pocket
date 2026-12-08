# ADR-4 — Android and embodiment independence

**Project:** Pip — Pet in Pocket\
**Date:** 2026-12-05\
**Status:** Implementation in progress; native Android body under development; full parity and migration open\
**Implementation record:** [ADR-4 implementation](adr-4-implementation.md)\
**Predecessors:** [ADR-0](adr-0.md), [ADR-1](adr1/ADR-1.md), [ADR-2](adr-2.md), [ADR-3](adr-3.md)\
**Initial target:** OnePlus IN2017 (`OnePlus8TMO`), Android 13/API 33, ARM64\
**Repository:** https://github.com/manikmakki/pip-pet-in-pocket

---

## 1. Summary

Build Pip's first native Android application while making its identity and
behavior independent of its current Ubuntu Touch implementation.

The owner has authorized implementation with **all existing Fairphone capability
and behavior retained**. Ordinary unrooted Android devices are mandatory targets.
Optional capabilities remain optional for Pip's operation, but implementing their
existing functionality is required for this port. A temporary feature gap is
unfinished work; it cannot be accepted as full parity merely by documenting it.

Pip's body provides opportunities to perceive, act and express itself. Its
identity, learned habits and capacity for independent existence must not depend
on a particular phone, operating system, sensor suite or model provider.

The proposed implementation uses a Kotlin Android host and a portable C++
creature core, beginning with the existing C++ procedural face. Port the required
Python behavior incrementally against the current tests and replay evidence.
Keep Android APIs outside the portable core.

The owner has selected a **fresh test profile first, with migration of the
existing Pip required before everyday use**. A read-only ADB inventory on
5 December 2026 identifies the spare as a OnePlus IN2017 (`OnePlus8TMO`) running
Android 13/API 33 with ARM64 support. Its reported hardware is recorded in §6.1;
Pip's full behavior on that hardware remains unverified; completed slices and
evidence are tracked in the implementation record. The existing Fairphone remains
the everyday reference during development.

A working Android face is the first technical milestone. A recognizable Pip also
requires continuity, independent activity, experience-shaped habits, coherent
attention and the controls established by the preceding ADRs.

## 2. Context and existing implementation

The proven reference target is a Fairphone 4 running Ubuntu Touch 24.04-1.6.
At the start of this ADR there was no Android application or Android build path
in the repository. The implementation record tracks the subsequent native port.

The current architecture already offers useful separation, but it is not yet an
embodiment-independent runtime:

| Existing component | Reuse or adaptation |
| --- | --- |
| `companion/native/face.hpp` and `face.cpp` | Reuse the standard C++ face, expressions, gesture reflexes and object rendering through the NDK. |
| `continuity.py`, `development.py`, `independent.py` | Reference for identity, physical-touch learning, independent play and ADR-3 habits; port their required semantics into the portable core. |
| `perception.py`, `environment.py`, `visual_attention.py`, `acoustic.py` | Reference for observations, episodes, habituation and attention as each Android capability is added. |
| `activity.py`, `mind.py` | Separate policy from director, transport, scheduling and persistence orchestration; do not mistake mind-directed pursuits for local independent play. |
| `fairphone/phone-face.cpp` and QML | Reference for priority, presentation, acknowledgements and cancellation; replace Qt integration with Android integration. |
| `fairphone/voice.py`, `vision.py`, `speech.py` | Reference for ownership and privacy; replace Linux device and worker backends. |
| Approved WAVs, expression assets and model manifests | Reuse suitable assets with provenance and license checks; assess model/runtime compatibility separately. |
| `phone-app.py`, build/install scripts and process guards | Retain for Ubuntu Touch; create Android packaging, lifecycle and resource management. |

The current ARM64 Linux binaries, Qt dependencies and Python wheels cannot be
treated as Android dependencies simply because the processor architecture matches.
The Android build must use its own supported toolchain and libraries.

There are also smaller platform assumptions to remove. Physical learning currently
recognizes `qt-touch` and `evdev`; sensor sources include `fp4.light` and
`fp4.accelerometer`; touch coordinates use a 480×320 logical face. Those details
belong in adapters, rather than in Pip's definition of a meaningful experience.

The [architecture guide](../ARCHITECTURE.md) and
[ADR-3 implementation record](adr-3-implementation.md) describe the reference
behavior. Existing Fairphone results remain evidence about that implementation.
ADR-3's physical and longitudinal evaluation remains open in its own record.

## 3. Governing invariants

All preceding ADR invariants continue to apply:

- Pip can enjoy independent activity without human participation, inference or
  network access. Absence does not create neglect, debt or escalating requests.
- Suspension and power-off create no developmental experiences, missed play,
  deprivation or retrospective suffering.
- Persistent differences follow eligible actual experience. Random exploration,
  model instructions and debug events do not directly manufacture learning.
- Physical interaction remains immediate and outranks ambient behavior. Slow
  inference, file access and optional workers cannot block local reflexes.
- Quiet, mute, opt-out and activity controls remain authoritative. Unavailable
  capabilities do not reduce Pip's fundamental wellbeing or erase its history.
- Character identity is local and persistent. It is independent of Android ID,
  hardware serial numbers, app-install identifiers, accounts and model prompts.
- Passive camera/audio data remains transient and local. Existing restrictions
  on biometric identification, durable transcripts and engagement optimization
  remain intact.

Embodiment independence means continuity of character and behavioral meaning.
Different screens, motors and sensors will produce different physical experiences.
Identical pixels, tactile output and sensor thresholds are not required across
unlike hardware.

## 4. Architectural decision

### 4.1 Native Android host and portable core

Use Kotlin for Android lifecycle, controls, platform services and asynchronous
work. Reuse the existing C++ face through a small JNI boundary. Incrementally
implement the required deterministic creature policies in a platform-neutral C++
library that can also run in a headless workstation harness.

Android officially supports C++ builds through the NDK and CMake. Keep JNI calls
coarse and bounded, following the platform guidance to minimize marshalling and
the interface footprint. These facilities support the proposed implementation;
they do not establish Pip's Android compatibility in advance.
[NDK CMake guide](https://developer.android.com/ndk/guides/cmake),
[JNI guidance](https://developer.android.com/ndk/guides/jni-tips).

```mermaid
flowchart TB
    Host[Android host: lifecycle, controls, capability discovery]
    Inputs[Adapters: touch, sensors, local perception]
    Core[Portable creature core: continuity, attention, play, development]
    Body[Presentation and output owners: face, objects, audio, haptics]
    Store[Local persistence adapter: character checkpoint and recovery]
    Optional[Optional conversation, model and web adapters]
    Inputs -->|normalized events and observations| Core
    Core -->|bounded offers and output intent| Body
    Body -->|accepted, rejected or interrupted| Core
    Core <-->|versioned character state| Store
    Optional <-->|requests and current-generation results| Core
    Host --> Inputs
    Host --> Body
    Host --> Optional
    Host -->|capabilities and lifecycle| Core
```

Begin with one application process and explicit ownership within it. Separate
threads and bounded workers are implementation choices; reproducing the Linux
subprocess/socket topology is unnecessary. Serialize core mutation and give
latency-sensitive face/input work a bounded path that never waits for optional
services. Specify thread ownership and JNI buffer lifetimes before implementation.

The portable core must build without Android, JNI, Qt, device paths or network
libraries. It accepts time, observations, capabilities and output results from
its host. Persistence performs I/O through an adapter, outside render/input paths.

The current Python runtime remains the behavioral reference while policies are
ported. Do not retire it or rewrite the Fairphone host as a prerequisite for the
first Android build. A headless host and the Android host must exercise the same
new core code. Long-term, shared creature policy should have one implementation;
maintaining two independently evolving personalities is not the intended outcome.

### 4.2 Scope of the port

Port one verified behavioral slice at a time. Do not combine a language port with
new personality mechanisms, different activity rules or a redesigned face.
Keep the approved expressions and local WAV masters as the visual/audio baseline.

The Android application must launch as an ordinary installed app without Qt,
Termux, a user-installed interpreter, a Linux container or a workstation process
driving its local creature behavior. Embedded Python is not part of this proposed
runtime. The optional model may continue to run on a configured external server.

All everyday functionality must work within the ordinary application sandbox and
Android permission model. Root, privileged/system-app installation, shell helpers
running on the device, accessibility automation and an attached ADB host cannot
be runtime requirements. ADB is a development/install/inspection tool only.

Exact Android view technology is subordinate to a responsive, correctly scaled
native presentation. Start with a simple surface/view for the existing raster
output and native controls; a new game engine or UI framework is unnecessary.

## 5. Contracts between Pip and its body

Define only the contracts required by real adapters and replay tests. Avoid a
general robotics framework or abstractions for hypothetical future hardware.

| Contract | Required meaning |
| --- | --- |
| Capability status | Distinguish supported, enabled, permitted, ready and currently owned. Unsupported, denied, stale and temporarily busy must remain distinguishable. |
| Observation | Identify source, monotonic capture time, freshness, confidence, normalized values and validity. Missing data is unknown, rather than observed absence. |
| Physical gesture | Record gesture kind, duration, logical position, trusted origin, session and unique event ID. Completion and cancellation are separate. |
| Output offer | Include priority, expiry, interaction revision and lifecycle/session generation; do not build an ambient-output backlog. |
| Output result | Identify the offered action and whether the body accepted, presented, rejected, interrupted or expired it. Visibility alone does not establish an action outcome. |
| Character snapshot | Versioned, bounded identity and learned state, independent of device resources and transient control state. |

The Android adapter maps physical coordinates, insets, density and orientation
into the face's logical space. It also maps camera rotation/mirroring and sensor
axes into documented coordinates. Preserve the existing 480×320 face and activity
layout initially; scaling must not alter gesture thresholds or object geometry.

Trusted physical provenance comes from the internal input path. A caller-provided
string such as `android-touch` cannot by itself make synthetic events eligible
for learning. Cancelled touches, replay controls and model gestures must not teach
production touch preferences or gentle-response timing.

Preserve the two-way activity contract. A proposed catch, nudge or expression is
not an accomplished action until the current body accepts it. ADR-3 affinity
learning still requires eligible native-acknowledged participation and a natural
ending. Interruption, expiry and unavailable output do not become negative
experiences. Brief physical attention may suspend play while retaining its visible
objects; backgrounding or expiry abandons transient play without completion.

Use monotonic time for execution, leases and freshness. Use wall time only where
calendar semantics are intended, such as quiet hours and historical timestamps.
Never transfer monotonic deadlines between devices or reconstruct offline play.
Existing neutral relaxation of transient affect may be retained; elapsed absence
must not change learned habits or become developmental evidence.

## 6. Older Android target and lifecycle

### 6.1 Initial target inventory — 5 December 2026

The attached OnePlus is the first physical target. The following inventory was
read through ADB properties, feature declarations and system-service metadata.
No APK was installed, settings changed, capture started or vibration triggered.

| Item | System-reported inventory |
| --- | --- |
| Manufacturer/model | OnePlus `IN2017`; product/device `OnePlus8TMO` |
| Android/firmware | Android 13, API 33; build `IN2017_11_F.48`; security patch `2023-06-05` |
| CPU/platform | Qualcomm `SM8250`, platform `kona` |
| Supported ABIs | `arm64-v8a`, `armeabi-v7a`, `armeabi`; use `arm64-v8a` for the first device build |
| Memory | `/proc/meminfo` reports `MemTotal: 7708616 kB`, approximately 7.35 GiB of OS-visible total RAM |
| Display | 1080×2400 physical pixels, logical density 480 dpi; advertised 60/90 Hz modes; 90 Hz active during inspection |
| Display geometry | Portrait, with a top-left cutout; determine app insets at runtime rather than hard-coding the inspection geometry |
| Motion | Registered Bosch `bmi26x` accelerometer/gyroscope plus gravity and linear-acceleration sensors |
| Light/proximity | Registered `OPLUS Fusion Light Sensor` and `stk33502` proximity sensor |
| Cameras | Front/back metadata present; service enumerates six device IDs, three normal devices and two visible to API1; app-visible CameraX combinations remain unverified |
| Audio | Microphone, audio output and low-latency audio advertised; Pip routing, focus and capture handoff unverified |
| Haptics | Vibrator HAL advertises amplitude control and effect composition; no frequency profile or PWLE support reported; purr feel and cancellation untested |

These are capability declarations and metadata, not Pip feature tests. In
particular, camera IDs do not establish six independently accessible cameras,
and advertised haptic amplitude control does not establish tactile equivalence
with the Fairphone. No rendering, input-latency, battery or thermal measurements
were performed. Device serials and raw service dumps are excluded from this record.

Plan initially for Android 8.0/API 26 and later as a **provisional compatibility
floor**. Android 13/API 33 is the first physical validation target; this inspection
does not establish compatibility with earlier Android releases. Confirm dependency
requirements before fixing `minSdk`, and avoid requiring Android 14+ features.
Set compile/target SDK and pin Gradle, Kotlin, NDK and CMake versions at
implementation time; record the tested combination separately from the minimum
supported OS.

Use the reported capabilities to select initial adapters, then verify sampling,
calibration, permission handling and actual output in the app. Add emulator ABIs
only for actual validation needs. The 90 Hz display mode is not a requirement
that Pip render at 90 fps; establish frame-pacing and resource baselines on-device.

### 6.2 Foreground operation

The initial app is a foreground companion. Going Home, switching away, locking
the screen or losing the app's active interaction state must suspend creature
execution and stop camera capture, microphone capture, playback and vibration.
Unregister unnecessary sensors, cancel pending work and invalidate old generations.
An unfinished gesture is cancelled. Returning starts fresh sensing and a coherent
local face, with retained character state and no catch-up activity.

Android can kill an app process without calling `onDestroy`. Save meaningful
state through bounded atomic checkpoints during ordinary operation; final
destruction cannot be the only save opportunity. Activity recreation must not
produce a second character owner or duplicate a completed experience.
[Android process lifecycle](https://developer.android.com/guide/components/activities/process-lifecycle).

Forced process-death recovery reaches the last complete checkpoint; it does not
promise zero loss of the latest experience. Define and report the maximum
uncheckpointed experience window. Controlled shutdown and character handoff must
flush current state, without making physical input wait for storage.

Do not use a foreground service, boot receiver, periodic worker or battery-policy
workaround to keep Pip experiencing time while the face is inactive. Screen-on
coexistence may use a visible, user-controlled keep-awake option. Android/OxygenOS
resource behavior must be tested on the actual phone.

### 6.3 Capability adapters

- **Haptics:** Preserve the breathing envelope as an expressive intent, then tune
  the Android adapter on the OnePlus. Detect amplitude support and provide a
  conservative fallback or disable unsupported richness. Existing Fairphone
  pulse settings are reference values, not a promise of equivalent physical
  frequency or strength. Android exposes device capability checks for this
  purpose. [Android haptics guidance](https://developer.android.com/develop/ui/views/haptics/haptics-apis).
- **Light and motion:** Normalize units, orientation, freshness and calibration
  at the adapter. Retain self-haptic exclusion and startup baselines. An absent
  light sensor must not be inferred from camera images without separate scope
  and consent.
- **Camera:** Use one Application-owned Camera2 adapter, with explicit foreground
  lifecycle and consent gates, for bounded YUV analysis and eventual explicit
  capture. Initial implementation selected Camera2's direct ImageReader ownership
  to share one camera coordinator without adding a preview surface or a second
  camera stack. CameraX remains an alternative if device evidence justifies it.
  Explicit camera conversation preempts passive vision, with generation checks
  before restoring it. [Camera2 capture sessions](https://developer.android.com/media/camera/camera2/capture-sessions-requests).
- **Audio:** One coordinator owns microphone and playback policy. Preserve
  half-duplex operation, quiet checks, expiring nonverbal offers, interruption,
  audio-focus handling and self-noise exclusion. Recognition/synthesis backends
  must declare whether processing is local; do not silently substitute cloud
  capture for the existing local pipeline.
- **Model and web:** Retain bounded asynchronous requests, cancellation, current
  session checks and existing web URL/content restrictions. An unavailable
  endpoint leaves local Pip operational. The current external model arrangement
  does not imply an on-device LLM requirement.

Camera and microphone permissions are requested when their feature is chosen.
OS permission and Pip's passive-awareness opt-in remain separate gates. Fresh
profiles and imported characters begin with passive vision and sound awareness
off. Denial or revocation leaves the face, touch and independent play available.
Nonverbal voice also retains its existing default-off control. No automatic
English commentary is introduced outside deliberate conversation.

## 7. Identity, device settings and migration

### 7.1 Three state boundaries

| State | Treatment |
| --- | --- |
| Portable character | Preserve stable UUID, creation metadata, temperament/profile, touch evidence/preferences, familiarity, ADR-3 estimates, inclination balances, bounded attribution and other compatible character history. |
| Body configuration | Keep permissions, passive opt-ins, sensor calibration, camera choice, haptic tuning, audio routing and device paths local to the new body. Reconfigure model endpoint/credentials separately. |
| Transient execution | Discard active object worlds, in-flight gestures, RNG/controller state, leases, capture/playback handles, visual tracks, dialogue and pending model/tool results. Never import executable work. |

Classify any persisted mind-directed pursuit explicitly before migration. Retain
compatible factual history; pending device-specific actions cannot execute merely
because an old checkpoint contained them. Quiet-hour timezone handling and portable
user choices must be documented rather than inferred from device locale.

Continue the existing checkpoint design: versioned JSON, a single writer, atomic
replacement and last-good recovery. Preserve the complete supported ADR-3 subtree;
do not reinterpret affinity as happiness, success rate or attention received.
Validate imports before activation. Unsupported character schemas must fail
without resetting the destination; an unknown optional learning extension must
be preserved for recovery and its proposed treatment reported before migration.

App updates must preserve character storage. Use an explicit backup policy for
identity, settings and credentials: exclude them from automatic cloud backup and
device transfer during this experiment, and verify the applicable backup rules.
Android backs up much app data by default and distinguishes backup/transfer rules
on newer versions. A single manifest flag is insufficient evidence that every
transfer path is excluded. [Android backup documentation](https://developer.android.com/identity/data/autobackup).

### 7.2 Fresh profile first, existing Pip before everyday use

The Android development profile has a new UUID and isolated storage. Synthetic
fixtures and accelerated development runs cannot update the everyday character.
Tests involving copied production snapshots freeze learning or use isolated copies.

Migration is an explicit offline handoff, after core parity and recovery checks:

1. Stop the source writer, flush and validate a consistent checkpoint, and retain
   an untouched rollback copy with the source build/profile metadata.
2. Export a bounded versioned bundle with the portable profile/state, schema and
   producer versions, and integrity hashes. Exclude raw media, credentials,
   device settings and transient work. Treat imported data as untrusted input;
   bound sizes and reject invalid values or unsafe archive paths.
3. Validate and stage the bundle on Android. Compare the UUID and retained learned
   values before replacing any destination profile; require deliberate profile
   replacement through the migration workflow.
4. Activate through one atomic destination switch. Start with new session IDs,
   fresh observations, sensing opt-outs and device-local calibration. A failed
   import leaves both the source and previous destination recoverable.
5. Verify identity, touch preferences, developmental attribution, restart/reboot
   recovery and update behavior on the destination before everyday use.

Only one device actively develops the migrated identity at a time. Local writer
locks cannot enforce ownership across phones; use an explicit handoff with the
source stopped and marked inactive. The retained source snapshot is a rollback
point, not a synchronized second Pip. If the destination has learned since the
handoff, reverting to that snapshot loses those later experiences. Document that
limit; do not claim bidirectional migration or merge support.

## 8. Implementation milestones

### M0 — Inventory and reference baseline

The OnePlus inventory is recorded in §6.1; toolchain and app verification remain
open. Establish the Android toolchain, record existing behavior and replay entry
points, map policies and ownership, and inventory asset licenses. Confirm the API
floor/dependency plan and use ARM64 for the initial device build. Protect the
everyday Fairphone profile and establish isolated Android storage and diagnostics. Assign a stable
application ID and signing identity for the eventual everyday app, and retain the
signing key securely outside Git so in-place updates remain possible. Use a
separate test application ID when side-by-side builds need independent storage.

### M1 — Native face and physical interaction

Produce an installable APK with the existing face, blinks, gaze and physical
tap/double-tap/stroke/hold reflexes. Verify logical coordinate mapping, cancellation,
foreground transitions and process recreation. No camera, microphone, model or
network is needed. This milestone proves a native body, not behavioral parity.

### M2 — Offline creature and developmental continuity

Add persistent identity/touch learning, quiet/rest behavior, all three ADR-2
activity families and the implemented ADR-3 habits/gentle-response timing. Preserve
native acceptance, brief interruption/object continuity and bounded learning.
Build the same core for Android and headless host replay. Demonstrate meaningful
independent behavior with every optional service unavailable.

### M3 — Perception, expression and optional services

Add light/motion, calibrated haptics and approved nonverbal calls; then local
visual/acoustic awareness and deliberate voice/camera/model/web paths in bounded
slices. Preserve ownership and opt-ins. Record each feature as implemented and
verified, implemented but unverified, unavailable on the body, or deferred.
An unported feature must not be reported as missing hardware.

### M4 — Migration and everyday readiness

Rehearse valid, invalid and interrupted imports using isolated profiles. Complete
on-device lifecycle, persistence and sustained resource checks. Review the
capability matrix and complete the full Fairphone parity ledger, then
perform the explicit character handoff before everyday use. Update build,
architecture and validation documentation to describe the actual Android app.

M1 can be tried while later milestones remain open. Everyday migration requires
M2, the migration/recovery criteria and completion of M3 parity for capabilities
the device supports. Missing hardware must degrade as specified; an unported
service is unfinished work. A face demo alone cannot close ADR-4. This ADR is a design and implementation handoff,
not evidence that any milestone has already been implemented or accepted.

## 9. Acceptance and evidence

Track evidence and remaining gaps in the implementation record. Inventory and
the first face/touch APK do not establish full parity or everyday readiness.

| ID | Acceptance criterion |
| --- | --- |
| AC-01 | APK builds reproducibly with pinned tools and launches from the OnePlus app drawer without a development host or interpreter. Actual model, OS/API and ABI are recorded. |
| AC-02 | Existing procedural face and physical gestures remain recognizable and responsive; scaling, insets and touch cancellation are verified on hardware. |
| AC-03 | One portable core builds for both a headless host and Android, with no platform dependencies inside its policy layer. |
| AC-04 | Firefly, pebbles, ball play and quiet/rest operate offline with acknowledged actions, bounded resources and correct interruption/object continuity. |
| AC-05 | Physical touch learning and ADR-3 habits persist; synthetic/cancelled/duplicate events, interruption and offline time cannot manufacture developmental evidence. |
| AC-06 | Home, app switching, lock/unlock, activity recreation, process death and reboot retain identity and recover the last complete checkpoint within a documented experience-loss window. Capture/output stops and late callbacks cannot revive stale work. |
| AC-07 | Missing sensors, permission denial/revocation, unavailable audio and endpoint failure degrade coherently while retaining local creature behavior. |
| AC-08 | Quiet, mute, activity disable and passive opt-ins persist and remain authoritative. Camera/microphone use and local/remote processing are understandable. |
| AC-09 | All existing Fairphone capabilities and behaviors have Android equivalents, including audio, camera, recognition, model, web and tuning paths, preserving ownership, cancellation, privacy and output restrictions. Unported features remain incomplete. |
| AC-10 | Single-writer atomic checkpoints recover from interrupted writes; controlled shutdown/handoff flushes state. In-place updates with the retained application ID/signing identity preserve the character. Corrupt/unsupported imports cannot silently create or replace a character; backup/transfer exclusions are verified. |
| AC-11 | Rehearsed handoff preserves UUID, profile, touch evidence and supported ADR-3 state, excludes body/transient state, and leaves a usable rollback snapshot. Migration precedes everyday use. |
| AC-12 | Physical measurements cover frame pacing, input response, CPU/memory, power and thermal behavior during sustained coexistence, with optional perception costs reported separately. |
| AC-13 | Owner observation finds familiar, comfortable coexistence and recognizable learned behavior; no attention demands or deprivation mechanics are introduced. |
| AC-14 | Everyday operation on the unrooted OnePlus requires no ADB connection, root, system privileges, external shell helpers or developer workstation; ordinary permission denial still degrades coherently. |

Use the existing tests and replay scenarios as behavioral specifications, not as
proof that Android works. Current reference entry points include:

```sh
python3 companion/test-all.py
python3 companion/fairphone/check-runtime.py
python3 companion/development_replay.py --output /tmp/pip-adr4-development-reference.json
```

Create cross-runtime fixtures for normalized observations, completed/cancelled
gestures, ownership results, quiet periods, unavailable capabilities and checkpoint
recovery. Compare observable decisions, eligibility, bounds and state transitions.
Specify shared random draws where exact selection comparison matters; Python and
C++ RNGs need not generate identical samples from the same seed. Define numerical
tolerances before accepting cross-language differences.

Keep host, emulator, instrumented device, physical human interaction and subjective
owner observation as separate evidence categories. Include fault tests for stale
offers, blocked workers, output rejection and restart during checkpoint/import.
Native tests must exercise the actual acknowledgement path, rather than marking
every offered action successful in a mock.

Do not carry forward the Fairphone's short rendering measurements as Android
results. Establish OnePlus baselines early and define acceptable pacing/latency
and resource budgets from those measurements before everyday readiness review.

## 10. Alternatives and consequences

| Alternative | Assessment |
| --- | --- |
| Embedded Python with a native Android shell | Could preserve more source initially, but retains another runtime and substantial platform/dependency adaptation. Not selected for this first native architecture. |
| Kotlin policies with the C++ face | Viable with platform-neutral Kotlin modules. C++ is preferred here to build policy and the existing face together in one native library and headless harness. Either route still requires porting Python behavior. |
| Qt on Android | Could reuse some presentation work, but carries the existing frontend framework and still requires device/lifecycle adaptation. Not the selected native-host experiment. |
| WebView/browser companion | Does not meet the chosen native Android deliverable or reuse path. |
| Remote mind with Android as a display | Makes independent local life depend on connectivity and another running machine. Rejected. |
| Complete cross-platform rewrite before an APK | Delays physical feedback and increases regression risk. Prefer verified slices with a runnable body first. |

The chosen approach makes portability testable and gives Android direct control
of platform resources. It also incurs real porting work, JNI/thread ownership
costs and temporary duplication with the Python reference. Differential replay,
small milestones and preserved production state are essential to control that risk.

## 11. Non-goals and implementation handoff

This ADR does not require iOS, a new robot body, motors, cloud identity, automatic
sync, concurrent embodiments, live transfer, developmental-history merge, a new
personality model, additional activity families, an on-device LLM, background
listening, wake words, an always-running service or public app-store distribution.
Future embodiments may reuse the boundaries; their capabilities are separate work.

Before substantive implementation, inspect this checkout, use the recorded OnePlus
inventory to confirm the toolchain and dependency plan, and establish the M1 slice
and parity fixtures. Proposed directory boundaries are `companion/core/` for portable policy
and `companion/android/` for the Android host/build, retaining `companion/native/`
for reusable face code. Create them only as implementation requires.

Record what is reused, what is ported, behavior differences, tests run, physical
observations, measured costs, capability gaps and remaining acceptance criteria.
Resolve routine implementation choices against these invariants; revise the ADR
explicitly if evidence requires changing its runtime/language decision.

The outcome is a Pip whose character can continue in another body while its local
life remains coherent, independent and recognizably its own.

---

*End of ADR-4.*
