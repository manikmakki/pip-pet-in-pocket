# ADR-4 implementation — native Android and full Fairphone parity

## Scope and current state

The owner requested all existing Fairphone capabilities and behavior as a native
Android app, usable on ordinary unrooted older devices. This record tracks that
full objective. Intermediate APKs are isolated development builds, not completed
Pip replacements. Existing Fairphone character state is not used by this build.
The ledger reflects current implementation; dated sections retain the evidence
and limitations of each earlier build.

Initial implementation date: 5 December 2026. Target inventory is in
[ADR-4 §6.1](adr-4.md#61-initial-target-inventory--5-december-2026).

## Implementation boundaries

- Kotlin Activity and custom Android View own foreground lifecycle, insets,
  aspect-preserving presentation and pointer mapping.
- The NDK builds the existing `companion/native/face.cpp`, without Qt, through
  CMake and a small JNI bridge. `companion/core/character.*` supplies the shared
  continuity/development core. The Android Application owns one character session
  independently of transient Activity bodies. Application-owned camera and audio
  workers provide bounded foreground capture. One application-owned model worker
  supplies asynchronous decisions under a separately watched foreground lease.
- `ACTION_CANCEL`, active-pointer loss and foreground loss cancel a gesture
  without emitting a completed learning event. Pause removes frame callbacks and
  destroys native state. Resume starts a new transient body.
- Current diagnostic snapshots use a bounded single-worker queue outside the
  render path. They are replaceable developer data, distinct from the atomic
  character checkpoints under `files/character/`.
- Package `org.pipcompanion.android.test` has isolated app storage and a debug
  signature. Everyday package/signing continuity remains unfinished. Do not
  uninstall a future everyday app as an update strategy.

## Full parity ledger

Every row requires implementation and appropriate device evidence. “Open” means
unfinished, even where the underlying C++ face already implements part of it.

| Required capability or invariant | Status |
| --- | --- |
| Native face appearance, gaze, blinks, expressions and hello clip | Native face renders; approved hello clip and accepted local cues integrated; full appearance/greeting observation open |
| Tap/double-tap/stroke/hold, immediate priority and cancellation | Bridge implemented; native cancellation regression passes; controlled Android tap/stroke and Home/resume observed; full gesture/lifecycle matrix open |
| Stable character UUID, familiarity, learned touch preferences and recovery | Shared core and Android store implemented; Python comparison and device gesture/restart/recovery checks pass; reboot/update and migration coverage remain open |
| Environmental light/motion episodes, calibration and habituation | Shared reference policies, Android physical sensors, separate calibration/recovery, local face/call path and factual director observations/episode wakes implemented; host comparisons and real delivery/lifecycle/recovery checks pass; physical scene/handling evaluation remains open |
| Breathing purr, haptic enable/strength and saved tuning/apply/revert controls | Shared reference timing model and ordinary Android output/controls implemented; host comparisons and separate device touch/controls/tuning stages pass; actual motor actuation/feel and full Motor Lab hold/live-adjust workflow open |
| Approved local F calls, gain/default-off controls, quiet/cooldowns and arrival behavior | Shared policy/Android output owner, environmental and accepted visual-arrival producers implemented; reference comparisons and petting/ownership/quiet/three-family/ordinary device stages pass; physical arrival listening, broader conversation ownership transitions and sound review open |
| Passive local face/palm detection, gaze, hand anticipation and privacy controls | Shared reference policies, Android CPU detectors, bounded camera owner, default-off consent/permission controls and fresh anonymous conversation counts implemented; host/native and real model/capture checks pass; physical gaze/hand quality and full permission/competing-camera matrix remain open |
| Local sound awareness, opt-in, self-noise exclusion and sole microphone owner | Shared reference model/native reflex, same-owner Android capture and foreground/worker leases implemented; real PCM delivery and tested disable/output/worker transitions pass; deliberate capture now shares this owner; physical onset quality and broader failure/coexistence matrix open |
| Firefly, pebbles and ball play, object visibility and interruption/resumption | Shared controller/native object strips implemented; cross-runtime and three-family device scenes pass; physical pacing/comfort and integrated perception/audio review remain open |
| ADR-3 activity habits, inclinations and contextual gentle-touch response timing | Learning core and native activity producer integrated; simulation exclusion and ordinary durable learning observed; physical/longitudinal evaluation remains open |
| Local push-to-talk recognition and local speech synthesis/fallback | Offline Vosk, Amy/Piper and eSpeak fallback adapters plus separate-process broker implemented; live hold-to-talk, model/director reply and owned playback integrated; public references, cancellation, cache recovery and injected worker failure checks pass; broader failure/resource matrix remains open |
| Configurable external model, asynchronous director and offline fallback | Portable contract/actor, Android HTTP owner, ordinary connection controls, live scheduling, source/body actions, temporary history and compact checkpoints implemented; device evidence covers two-turn direct Wi-Fi conversation, controlled HTTP/main-stall tests and microphone/speech regressions; camera and native web integration implemented; wider failure/resource coverage remains open |
| Explicit rear/front camera conversation, fresh-image intent and follow-up listening | Native preview/session controls, rear/front RAM capture, bound image transport, fresh/cached-photo routing and local spoken replies implemented; manual UI and public image transport checks pass; configured Wi-Fi model reads a generated public card correctly; automatic streaming follow-up listening, state-dependent Interrupt and selected-photo fade implemented; current APK passes 223 camera/voice/fixture/fault checks, including late passive-detector failures across explicit handoff; broader faults and physical review remain open |
| Bounded web search/page reading, source links and search presentation | Native four-provider search, bounded public-page reading, explicit fast path/model tool, source/read labels and in-window presentation implemented; current APK passes 75 controlled device checks and 16 direct-Internet checks; broader resource and physical review remain open |
| Settings overlays, quiet hours, independent-play disable and ownership transitions | Native play/keep-awake, purr tuning, call gain, environmental, passive-awareness and model connection controls implemented with remembered choices; complete Motor Lab and full ownership matrix open |
| Bounded inspectable diagnostics, deterministic replay and attribution | Character/development, play, purr, audio, environmental, visual and acoustic inspection/replay implemented; content-free conversation/web counters and cancellation attribution implemented; whole-app attribution audit open |
| Atomic versioned character snapshots, last-good recovery and single writer | File-locked Android writer, atomic snapshots and recovery implemented and fault-tested; broader interruption/power-loss coverage open |
| Controlled export/import, same-character handoff and rollback rehearsal | Open |
| Process death/reboot/update, permission revocation and stale-result rejection | Open |
| No offline learning, neglect, manufactured experience or engagement reward | Open for Android; reference invariants retained |
| Sustained power/thermal/memory/frame pacing and physical input response | Open |
| Unrooted standalone operation without ADB/development host | Design uses ordinary app APIs; disconnected runtime proof open |

## Validation performed so far

`sh companion/test-face.sh` passes the existing native behavior/render checks and
the added cancellation test: cancellation releases touch, emits no completed
gesture, and prevents a cancelled contact from causing a subsequent double tap.
These are host checks, not evidence of physical Android touch or performance.

Toolchain discovery found SDK/build tools 36.0.0, NDK 28.2.13676358, Gradle 9.4.1
and AGP 9.2.1. A JDK 21 compiler was unpacked in `/tmp` for development. The build
pins the SDK/NDK/plugin versions. Gradle wrapper distribution integrity is pinned
to its official SHA-256. CMake uses the host installation (3.22 or later), not an
automatically downloaded SDK CMake package.

## First on-device slice — 5 December 2026

The ARM64 debug APK built successfully and passed APK signature verification.
It installed through normal `adb install -r` and launched as an ordinary app on
the target using its ordinary application sandbox. The first cold Activity launch reported 225 ms; this is
Activity launch timing only, not an input/rendering performance measurement.

A screen capture was visually inspected: the existing procedural eyes render
through the native bridge. App-private diagnostics showed advancing frame counts
and completed gesture events. Controlled ADB tap and stroke inputs reached native
gesture classification; these are injected test events, not physical-touch
quality evidence. There is no production character learning in this slice.

Going Home recorded `foreground: false` and stopped at frame 5144 with no active
touch. Bringing the task forward succeeded. Full lock, process-death, reboot,
update, multi-pointer and interrupted-gesture device coverage remains open.

Android lint completed with zero errors and six warnings on the first APK:
deliberately pinned SDK/Gradle versions, portrait orientation (two warnings), and
a missing launcher icon. An icon adapted from the existing SVG and a background
color matching the native renderer were then added. The final build/lint also
passed with zero errors and six warnings: the missing-icon warning was replaced
by a vector intrinsic-size advisory. The remaining warnings concern pinned tool
versions and the intentional initial portrait orientation. They are not suppressed.

Resume inspection exposed a monotonic-clock initialization bug: a new body counted
idle time from phone boot. The bridge now calls `Face::idle(now)` at construction.
The updated APK installed successfully, cold-launched in 183 ms, and reported a
neutral expression with 9.349 seconds idle after startup, rather than boot-relative
idle. The actual process runs as ordinary app user `u0_a324`; no root was used.

First face-only APK SHA-256:
`5453e875ff49ebcaa37ebc7a796a74f0341dc2aea35e42abaf40a0965f5703c3`.
All **22 host suites** in `python3 companion/test-all.py` passed. The first
sandboxed attempt failed isolated socket-bind tests; rerunning with local socket
access passed every suite. Reports and screen captures remain local under `/tmp`.

No sustained power/thermal/frame-pacing result is claimed. No camera or microphone
permission is requested yet. Native body restart discards transient face state;
the following increment adds a separate persistent character session.

## Shared character and Android checkpoints — 5 December 2026

The same platform-neutral C++ core now builds in a workstation replay executable
and the ARM64 Android library. It ports `continuity.Character` and
`development.Development`: identity/familiarity, bounded physical-touch history
and evidence, preference normalization, quiet/rest baseline and accepted local
initiatives, contextual gentle-response timing, and activity-fit/inclination
learning. The last of these is a tested learner; Android does not yet produce
independent activity experiences. Existing attention history is validated and
retained as data, without executing pending pursuits.

The core takes supplied time, calendar quiet status and random draws. Android
uses the saved profile's timezone, independently of the device locale. The
cross-runtime harness supplies the same draws to Python and C++, compares state,
context and inspectable learning values, and compares numeric command parameters
with defined tolerances. It does not assume matching Python/C++ RNG algorithms.
Nine groups cover long touch histories, rate limits, double-tap pairing, synthetic
input, actual learning eligibility, duplicate experience IDs, bounded attribution,
frozen learning, absence, rollback/restart, old checkpoints, attention history,
Unicode and malformed top-level state. Float comparisons use relative tolerance
`1e-12` and absolute tolerance `1e-11`.

Android loads and initializes the character on a storage worker, then hands native
ownership to the main thread. Rendering and input never perform checkpoint I/O.
The physical adapter supplies trusted origin and session/sequence event IDs; a
caller-supplied source string alone cannot authorize learning. Gesture completion
and native presentation acceptance remain distinct. A short bounded startup
buffer retains fresh physical events while storage loads. Foreground loss cancels
pending touch/welcome state and stops body callbacks; it does not create offline
experience or erase learned state.

The writer holds an app-private file lock, saves dirty character snapshots at a
configured two-second interval, saves otherwise at 120 seconds, and requests a
checkpoint on pause. A fresh UUID is durably saved before the character becomes
available. This is a checkpoint interval, not a zero-loss guarantee: forced death
may lose uncheckpointed events, and storage/OS scheduling adds latency. Explicit
migration will require an acknowledged flush; it is not implemented yet.
Writes fsync a temporary file, atomically rename it and fsync the directory.
The previous valid primary becomes `state.json.bak`; directory/file modes are
0700/0600. Profile settings are retained separately as `profile.json`.

An invalid primary can recover from backup. Unsupported top-level schemas and
oversized files fail with original files preserved, rather than creating a new
identity. Invalid optional developmental fields recover locally while preserving
the original checkpoint in `state.development-recovery.json`. Malformed primary
evidence is retained in `state.corrupt.json`. Parsing rejects duplicate keys,
more than 32 nesting levels and input over 512 KiB. The UTF-16/UTF-8 boundary
supports Unicode names and history. The pinned MIT JSON dependency and license
notice are included in source and APK assets.

Final character-slice APK SHA-256:
`5f5861d64f12d4f953243d806b0fda5babe9f39ac72ae5d661a04fe168b481fc`.
APK assembly and Android lint pass (zero errors, six existing advisories).
The full host runner passed **23 suites**; the expanded core comparison separately
passes all **nine** current groups. The OnePlus runner passed **15 checks**:

- A native stroke reaches a Python-compatible durable checkpoint.
- Home and process death retain UUID, preferences and development.
- Corrupt primary recovery retains the last-good character and damaged evidence.
- Unsupported schema and oversized input remain preserved without replacement.
- Invalid optional learning data preserves identity and original evidence.
- Duplicate keys and excessive nesting trigger backup recovery.
- A Unicode profile crosses the Android/native boundary intact.
- Healthy primary, backup and profile files are restored after fault tests.

These are controlled development-profile tests. Injected touches are not physical
touch-quality or longitudinal evidence, and no everyday Fairphone state was
imported. The normal test profile was restored and the app left running. Reboot,
sustained resources, complete activity/perception/audio integration and migration
remain open.

Reproduce with:

```sh
python3 companion/test-core.py
python3 companion/test-all.py
python3 companion/android/test-character-phone.py --serial DEVICE_SERIAL --storage-faults --output /tmp/pip-character-phone-report.json
```

## Next implementation work

Complete local perception, audio, haptics, conversation, web and tuning
capabilities, with their existing ownership and privacy rules. Independent play
and its presentation are now ported as recorded below; integrated physical
attention and audio transitions still need their Android adapters.
Full parity, migration, disconnected operation and sustained device evaluation
remain required before the goal is complete.

## Independent play and draw acknowledgement — 5 December 2026

`core/independent.*` ports all three Python activity families, including bounded
physics, geometric actions, the initial 25–55 second quiet period, 90–180 second
bout spacing, family cooldowns, optional rest, brief suspension and expiry. Random
choice uses supplied draws and a separate audio draw source. The controller has
no Android, rendering, network or persistence dependency. Worlds, RNG state,
recent family rotation and bounded traces remain transient; they are not added
to character checkpoints. Rotation survives Activity/body recreation within the
same Application session; backgrounding abandons the current world and resume
provides fresh quiet spacing.

`native/activity-body.*` is the portable face adapter used by Android and host
integration tests. It keeps renewable 350 ms object visibility separate from
face/gaze ownership. Preparing pixels produces a receipt; Android's `onDraw`
callback submits the face and appropriate object strip, then returns the receipt
with current observed gaze. Only a current accepted receipt may commit an action.
This is application draw acceptance, not a measured compositor presentation time.
Stale or preempted receipts, hidden UI, missing acknowledgement and expired
worlds cannot create an accomplishment or an eligible learning experience.

The existing raster object renderer is reused unchanged. Fireflies use the
upper 480×120 strip; ball/pebbles use the lower 480×95 strip. Physical contact
immediately revokes activity gaze and freezes the visible world. Settings hide
objects while retaining a short resumable pursuit. Quiet, disable, background
loss and expiry terminate transient play without offline work. Eligible natural
endings feed the existing ADR-3 learner only after accepted participation.

Touch now reveals a native Settings button. Independent play defaults on with
remembered disable. The new **Keep screen awake** choice defaults off, persists
as a body preference, uses the ordinary foreground View flag and is released
on pause. It changes neither the system timeout nor background execution policy.
Preference writes run on the existing storage worker; disabling takes effect
immediately, even before the save completes.

The debug-only `pip_test_activity` launch fixture can select an initial family
without waiting through ordinary rest intervals. Its bouts are explicitly
simulated and cannot update production activity habits. It is unavailable through
ordinary controls and release launch intents; it is not a user-controlled minigame.
Activity vocal offers are generated with the reference eligibility/freshness
rules, but Android playback remains unimplemented in this milestone.

Validation:

- The complete host runner passes **24 suites**. Seven new activity groups
  compare C++ packets, world state, outcomes, history, cooldowns, audio offers and
  learning against the Python reference using prescribed random draws. They
  include an hour of virtual pacing, rejected/stale results, body unavailability,
  physical attention, settings, quiet, disable, session and caller-stall cases.
- The same native face adapter is tested for real object pixels, acknowledged
  actions, no learning without acknowledgement, stale receipts, visible-world
  suspension/resumption and quiet termination. These are host integration tests,
  not human observation.
- APK assembly and Android lint pass with zero errors and six advisories.
- The OnePlus **scene/control stage passes 26 checks**, covering all three
  families, visible pixels in their separate strips, natural endings, ball
  freeze/resume during injected touch, exclusion of simulated habit learning,
  remembered disable across process restart, and restoration of prior settings.
  The three screenshots were also visually inspected.
- The separate **ordinary stage passes nine checks**. With normal pacing and no
  forced family, a native-acknowledged bout increased durable activity habit
  evidence. The stage restores prior keep-awake/play choices and leaves the
  ordinary app running.

An initial combined runner ended with SIGTERM before its final report and is not
counted as passed. The two shorter stages both exited successfully and wrote
their reports. Earlier foreground attempts were paused by the sleeping/locked
display; tests now explicitly require an awake, unlocked device. Test-only UI
selection also accounts for Android's uppercase DONE label. No root, global
timeout change, camera/microphone capture or everyday Fairphone state was used.

Current play-slice APK SHA-256:
`2c0a30186dff882c4e6a4590bb1c8e321f06929186b27d04de06b3ecfc4a081e`.
Reports/captures remain under `/tmp`. These checks establish the implemented
slice; integrated physical perception/audio ownership, ordinary companionship
quality, sustained resources and full parity remain open.

```sh
python3 companion/test-core-independent.py
python3 companion/android/test-play-phone.py --serial DEVICE_SERIAL --stage scenes --output /tmp/pip-play-scenes-report.json
python3 companion/android/test-play-phone.py --serial DEVICE_SERIAL --stage ordinary --output /tmp/pip-play-ordinary-report.json
```

## Breathing purr and Android haptics — 5 December 2026

`core/purr.*` ports `fairphone/purr.js` into hardware-free C++. It preserves
the default cadence breathing and version-1 pulse-width profiles, asymmetric
breaths, seeded whole-breath variation, occasional pauses, 250ms parameter
blending, 150ms attack/180ms release, 260ms production contact leases and
ten-second continuous-contact cap. The cap latches until release; stalls skip
missed pulse slots. The shared model also retains the reference twenty-second
lab bound; the current Android controls only offer a 1.5-second preview.

The Android body detects petting through the same native physical gesture path
as the reference. Each real move renews a coalesced input slot; stationary contact
does not create synthetic strokes. A separate `HapticOutput` worker owns its own
native purr, accounts for input-to-worker latency, and requests finite pulses of
at most 15ms using the public `Vibrator` API and the normal `VIBRATE` permission.
It does not mutate the face or character. The worker parks after release and
inspection ages its self-vibration mask without an idle timer. Settings,
foreground loss, gesture cancellation and disable revoke output. There is no
repeating hardware waveform, root, motor sysfs access or privileged permission.

Android API 33 uses touch vibration attributes; earlier APIs use sonification
audio attributes. The adapter also observes the OS haptic-feedback toggle, ringer
mode and Do Not Disturb. It cannot override system policy. Hardware amplitude
control is discovered; this OnePlus advertises it. The default requested strength
is 0.2, with a bounded 0.05–0.5 user control. Devices without amplitude control use
the system default amplitude. Legacy original mode uses the reference short-pulse
fallback and three-second contact bound. A different motor still needs physical
tuning; matching requested pulse times does not establish matching feel.

Touch-revealed settings include remembered **Touch purr** enable, motor strength,
all bounded breathing parameters, version-1/version-2 selection, **Apply** and
**Use original purr**. Opening and applying controls must preserve exact saved
values when a slider is unchanged. Full Motor Lab press/hold, live phase-preserving
adjustment and export/import remain open. Malformed optional output/sensing
preferences fail closed; a bounded original file is preserved for recovery and
the error is visible. No everyday Fairphone profile has been imported.

Validation currently includes all **25 host suites** passing. Four new C++/Node
comparison groups cover pulse commands and diagnostics across complete breaths,
legacy/cadence modes, release/renewal, contact caps, live changes, stalls,
unavailable output, profile rejection and backwards clocks. Android assembly and
lint pass with zero errors and six existing advisories. Separate device stages
pass **nine touch checks**, **eighteen controls checks** and **fifteen tuning
checks**, including final cleanup. They cover moving/held strokes, lease expiry,
the continuous-contact cap and rearming, remembered disable, OS haptic-policy
suppression/restoration, Home cancellation, bounded preview, exact-value Apply
and original-mode persistence. The tuning screenshot was visually inspected.
These are command-path checks on the isolated test profile. Early checks exposed stale
diagnostics in the runner, not continued motor commands, and this firmware's
normal shell lacks `WRITE_SETTINGS`; tests use the visible Android Settings UI.

The firmware exposes no useful completed-vibration attribution in its service
dump. App submission counters alone do not prove motor actuation. Physical
actuation/feel, sustained overhead and integrated motion/acoustic self-noise
exclusion remain open. Relevant public contracts:
[finite vibration effects](https://developer.android.com/reference/android/os/VibrationEffect),
[vibrator capabilities](https://developer.android.com/reference/android/os/Vibrator).

Command-path APK SHA-256:
`a2e24559d1894ccc15a007917a1e0f9fb99e7d20b4620b49b45fc5121e9673c2`.
The final wording/display-only polish build is
`93cb0d25761a53a43934e32b1a3618391c4ba9944fef9fa2aea62ee8b56a0f4a`.
Its fifteen-check tuning stage also passes and records that installed hash.
Reports remain local at `/tmp/pip-adr4-haptics-{touch,controls,tuning}-report.json`;
the controls report includes the installed APK hash. An early combined runner
failed before final reporting; it is not counted as passed. OS settings and the
original app preferences are restored by every completed stage.

## Approved nonverbal output — 5 December 2026

`core/vocal.*` ports the existing Fairphone audio owner's nonverbal policy:
permitted source/call mappings, 64-event duplicate window, short event expiry,
fresh quiet/foreground policy, 12-second global cooldown and source cooldowns
of 30/90/120/120 seconds for petting/environment/arrival/activity. It retains
the 0.2 default gain and 0.5 ceiling, petting contentment boost, half-gain
environment/activity calls, and the accepted-call-only surprise variant cycle.
Availability failures and expired/busy offers are dropped, without a replay
queue. Audio does not create character memories or learned rewards.

A two-step host contract consumes the event once, rechecks current context
immediately before submission, and confirms only a successful submission at
that checked time. Native comparisons against the original Fairphone owner pass
five groups covering gains, cooldowns/duplicates, all permitted sources,
arrival/activity context, quiet/mute/busy and foreground/settings cancellation,
stale body data, failed output and unconfirmed/expired plans. All **26 host
suites** pass.

The Application owns one `AudioOutput`, independently of Activity/body
recreation. Its worker loads the nine approved WAVs, verifies hashes and bounded
44.1kHz mono 16-bit PCM, requests ordinary transient audio focus, and uses static
`AudioTrack` playback with linear gain. File loading and output work stay off
the face/input thread. A main-thread ownership gate can immediately pause a
track on foreground/settings/disable/mute loss; the worker releases resources
and records cancellation. Focus loss cancels, delayed focus is rejected, and
stale focus callbacks cannot cancel a newer request. Capture/speech has not yet
been integrated; its future jobs must use this same owner.

Native draw acknowledgements supply current activity vocal offers and event
identity. The first actual stroke of each held contact offers contentment.
Android settings default nonverbal calls off and persist enable/gain separately
from character state. Zero gain mutes; Android media volume is observed and
never raised by the app. Quiet includes both profile calendar hours and the
character's quiet-until context. No camera/microphone permission, automatic
English, generated replacement audio, external model or root is involved.

Build preparation verifies the seven unchanged F-reference masters and two
approved offline surprise derivatives against the committed manifest. The APK
contains the manifest and AGPL license; the packaged bytes are independently
checked. Assembly/lint pass with zero errors and six existing advisories.
The first physical run caught an incorrect assumption about static AudioTrack
initialization: `STATE_NO_STATIC_DATA` is valid before the first buffer write.
That check was corrected and the playback stage rerun successfully.

Debug-only replaceable `files/audio-status.json` uses a bounded writer and
records the audio worker independently of transient body diagnostics. It records
PCM submission/playback-head counts and context/cancellation, not a recording of
the user. Passive microphone self-noise suppression will consume the retained
300ms output-settling deadline once microphone ownership is implemented.

Current device evidence includes fourteen petting checks, twenty-two ownership
checks and ten calendar-quiet checks. The original 108,045-frame contentment
buffer renders fully at gain 0.3; Android's audio service independently attributes
a started `AudioTrack` and transient focus to Pip's ordinary app UID. Fresh
contacts inside cooldown do not queue another call. Home/settings revoke output,
the same Application retains cooldowns across body recreation, and saved zero
gain/quiet hours stay silent. All three simulated activity-family stages pass
fifteen checks each, including event identity/gain, rendering, completion or
cancellation, and exclusion from habit learning. A separate unforced ordinary
stage passes fifteen checks: a normally paced native-acknowledged event reaches
playback, and a natural bout still updates durable activity learning. Together
the seven audio stages pass **106 checks** and restore the initial
profile/preferences.

Actual speaker sound/comfort, environmental and arrival producers, integrated
microphone/speech/camera ownership, competing-app focus/route changes, and
sustained resources remain open. Relevant Android contracts:
[static PCM playback](https://developer.android.com/reference/android/media/AudioTrack),
[audio focus](https://developer.android.com/media/optimize/audio-focus).

Audio-slice APK SHA-256:
`86b019b03eb60d27b7704fe64f4297e5a3797c88cac7c16355aa3d331d5bbdd5`.
Reports under `/tmp/pip-adr4-audio-{petting,ownership,quiet,firefly,pebbles,ball,ordinary}-report.json`
each record the installed hash. The initial failed playback attempt is not
counted as passed. No Fairphone everyday profile or global media-volume change
was used.

The integrated purr-settings regression also passes fifteen checks with the
audio owner present. Final cleanup leaves ordinary independent play enabled,
nonverbal calls off at their original 0.2 gain, and the original 22:30–08:00
calendar quiet window restored. Physical purr/listening feedback is still pending.

## Environmental facts, calibration and local reactions — 5 December 2026

`core/environment.*` ports the Fairphone robust baselines and environmental
episode policy. `core/perception.*` ports typed factual observations, bounded
source/trace buffers, persistence/hysteresis, stale unknowns and repeated-signature
habituation. `core/sensor-filter.*` retains the original gravity low-pass,
normalized strength/peak/jerk and logarithmic light conditioning. Explicit source
bindings identify Android light/accelerometer input without impersonating an FP4.
The shared models have no Android/filesystem APIs or character-learning hook.

Nine environmental comparison/adapter groups, five perception groups and two raw
conditioning groups pass. Timelines cover calibration/revalidation, drift,
flicker, light/handling grouping, carrying/settling, transient jolts, self-haptics,
quiet/power context, correlation and one-shot claims, stale/invalid/reconnected
sources, repeated-signature habituation, Unicode/buffer bounds and restart. The
real native face/play adapter additionally verifies accepted-expression priority,
silent rejection, frozen visible ball state, revoked stale draw acknowledgements,
one-shot call delivery and production rejection of simulated observations. The
complete host runner passes **29 suites**; the subsequently expanded native
ball-freeze assertion passes in the targeted environmental suite as well.

The Activity's sensor worker registers ordinary `TYPE_LIGHT` and
`TYPE_ACCELEROMETER` listeners, requesting a 50,000µs period. Two replaceable
source slots bound delivery to the main-thread runtime. Foreground/disable
generations revoke queued callbacks; Home unregisters sensors and facts become
unknown. A main-thread timer advances environmental policy independently of draws.
Settings continues sensing/calibration while blocking reactions. Clock or main
delivery gaps reconstruct transient models from priors and require fresh
revalidation; elapsed absence does not create episodes or baseline evidence.

Capture and receipt clocks remain separate. The adapter rejects stale/duplicate
captures, with one explicit exception for the initial on-change value supplied
from Android's current sensor activation. That first old value is marked cached.
Receipt time orders observations; `captured_at`, `received_at` and
`capture_age_seconds` preserve provenance. Two-second health updates mark unchanged
light values cached. If both registered streams stop delivering, cached light
becomes disconnected evidence. The pure production clock adapter passes a JVM
check for old activation caches, stale/duplicate/future rejection, callback order
and clock discontinuities. This exception follows Android 13's
[SensorService registration implementation](https://android.googlesource.com/platform/frameworks/native/+/refs/tags/android-13.0.0_r1/services/sensorservice/SensorService.cpp),
which sends an already active on-change sensor's last event unchanged to a new
listener. See also the official
[reporting-mode contract](https://source.android.com/docs/core/interaction/sensors/report-modes)
and [SensorEvent clock contract](https://developer.android.com/reference/android/hardware/SensorEvent).

The Application owns an independent file-locked, atomic body store at
`files/body/calibration.json`. Only version/counter/baselines persist inside the
calibration model; episodes and raw samples do not. A nonprivate hardware
description/signature prevents applying one body's calibration to another. Foreign
calibration is preserved before a fresh 30-second steady window. Corrupt optional
calibration/policy is preserved and bounded defaults are used. Saved baselines
need ten seconds of fresh steady revalidation. None of these recovery paths
replace or edit character identity. Native **Light and motion** defaults on;
**Sensor status** shows current availability and calibration readiness.

Accepted environmental face offers preserve local-touch priority and freeze
visible play without committing an obsolete action. Eligible curiosity/surprise
offers use the existing Application audio owner. Coalesced, stale, quiet or busy
offers consume their claim without a retry queue; actual output acceptance feeds
the episode's vocal/silent delivery state. Other reactions remain local and
silent. Purr output publishes a cross-worker self-vibration window so dynamic
motion cannot mistake Pip's own motor requests for handling. These local paths
are implemented; asynchronous director integration remains unfinished.

On this OnePlus the default light source is **OPLUS Fusion Light Sensor**
(on-change), and acceleration is **Bosch bmi26x**. The physical accelerometer
delivers approximately **20 Hz**, and all four body-local baselines reach ready
from actual observations. Android's sensor service independently attributes both
registrations to Pip's ordinary UID. The light source currently reports **0 lux**,
also visible to Android's other consumers. Delivery is established, but physical
light range/change and handling-response behavior have not been demonstrated.
No vendor-private light channel is substituted or guessed to be lux.

Device stages cover real delivery/calibration/status, normalized factual units,
separate calibration storage, purr masking, remembered disable, OS-confirmed
unregistration, Home/new-body revalidation, and foreign/corrupt calibration plus
invalid-policy recovery with the same character UUID. These stages use actual
sensors and reversible optional body-store faults, with no simulated production
sensor input and no character-checkpoint edits. Preferences are restored; the
recovery stage also restores the original calibration/policy.

Physical lighting/handling responses, purr actuation/feel, listening quality,
vision/acoustic integration, director consumption, permission/reboot/update
coverage and sustained power/thermal/frame behavior remain open. The build still
requests only ordinary vibration permission; no root, camera or microphone access
is needed by this environmental slice.

The final environmental APK assembles and passes lint with zero errors and the
same six unsuppressed advisories. The final installed build passes **14 live,
20 lifecycle and 9 recovery checks (43 total)**. The Sensor status capture was
visually inspected. Its SHA-256 is:
`4b272cc73027df22d87ec7d1d081d94597837e3d6b129eb2b295ee99c4b735a8`.
Each `/tmp/pip-adr4-sensors-{live,lifecycle,recovery}-report.json` records that
installed fingerprint. Earlier successful intermediate builds are superseded by
these final-stage reports. Commands and fixture restoration are documented in
the [Android guide](../../companion/android/README.md).

An integrated **14-check petting audio regression** also passes on that exact
APK with the environmental runtime present, including full approved PCM rendering
and cooldown/no-replay behavior. Its report is
`/tmp/pip-adr4-environment-audio-petting-report.json`. Prior nonverbal/keep-awake/
independent-play preferences are restored and normal Pip is left running.

## Passive visual awareness and anonymous arrivals — 5 December 2026

`core/visual-attention.*` ports the Fairphone's complete `VisualAttention` and
`ArrivalVoice` policies: bounded anonymous geometric matching, time-based
smoothing, hand growth/retreat and continuous hand priority, touch rearm, face
dwell, aversion and return glances. A confirmed arrival requires ten seconds of
actual empty observations and one second of fresh face confirmation. Camera gaps
are unknown, never observed absence. Offers are consumed once; cooldown survives
capture/body resets within the Application. There is no biometric descriptor,
persistent visual identity or direct character-learning hook.

Eight shared/native test groups pass against reference commands and complete
transient snapshots. They cover social timelines, hands/contact/reacquisition,
controls/staleness/unavailability, malformed/bounded frames, geometry ties/crossings,
arrival/cooldown, backwards clocks, and the actual face/play adapter's capture
generation, interaction revision and provenance gates. Accepted visual attention
freezes visible ball play and invalidates its previous draw receipt without
creating an outcome. All **30 host suites** pass.

`native/vision-detector.*` runs the unchanged YuNet 2023mar and MediaPipe palm
2023feb ONNX models on CPU, with one OpenCV thread and OpenCL off. Original
thresholds/NMS/top-k, 2,016 SSD anchors, RGB NHWC palm preprocessing and landmark
disposal are retained. Rotation precedes mirroring. Production input is bounded
I420; bounded JPEG decoding is used only for isolated public-fixture verification.
Only normalized anonymous face/hand geometry reaches the local policy.

Android uses the official **OpenCV 4.12.0 AAR**, pinned by archive and ARM64 binary
hash in `android/opencv-runtime.json`, replacing the reference's Linux/Python 4.11
dependency. Only native headers and ARM64 runtime are extracted. A single pinned
NDK 28.2 shared libc++ runtime serves Pip and OpenCV. The official SDK library
was verified byte-identical to the AAR's; its complete license inventory, model
licenses and NDK notice are packaged. All three ELF libraries have 16 KiB-compatible
LOAD alignment. Normal builds verify cached assets without downloading.

One Application-owned Camera2 adapter has separate capture/inference workers.
Two ImageReader buffers, one newest input and one newest result bound queues.
Analysis samples at most twice per second; capture-to-result age must remain
within one second. REALTIME sensor timestamps map to the face's monotonic clock.
UNKNOWN sources use bounded capture-start callback timestamps, explicitly treated
as approximate instead of assuming synchronized hardware clocks. The OnePlus
advertises REALTIME. Settings, Home, disable and exclusive interaction revoke
capture/results; old Activity callbacks cannot replace a newer owner. Local
detector failure releases the camera. Explicit conversation capture remains
unfinished and must join this same owner.

**Look around** starts off, with an explanation of foreground front-camera use,
local face/palm processing, memory-only images and no identification/network.
Android permission is requested only when the feature is chosen. Enabling waits
for a durable preference save; disabling revokes the source immediately. Camera
hardware is optional in the manifest. This build has no microphone or Internet
permission. No physical camera image is saved, transferred to the workstation or
sent to a model. Bounded debug status omits target rectangles, landmarks and raw
images. Anonymous tracking remains transient.

The first hardware check exposed a quality issue: selecting the smallest stream
gave 176×144 input. The final adapter prefers the reference's 320-pixel scale
among bounded supported streams, and the OnePlus delivers **320×240**. Early
test attempts also exposed harness assumptions: permission UI can close Activity
Settings, shell permission revocation is forbidden by the OEM, and Android
Settings can retain an earlier permission child page. The harness follows the
current native UI and restores original denied permission through Settings.
Home release is checked against OS camera ownership; Activity diagnostics freeze
at pause before asynchronous camera closure finishes. Failed early runs are not
counted as passed.

The packaged ARM64 detector recognizes public upstream face and palm examples
from JPEG and I420 over four iterations each. Initial warm inference was about
60–70 ms/image; these fixtures establish execution, not live-human accuracy or
sustained performance. The debug proof cannot feed production attention, arrivals
or learning, and removes its public fixture cache afterward. Source bytes are
pinned and local preparation hashes recorded by `prepare-vision-fixtures.py`.

Real capture, orientation/mirroring, native attention ingestion, OS camera-client
attribution, rate/deadline bounds and lifecycle controls are separate checks.
Original character identity, app preferences and camera permission are preserved
or restored. Physical gaze direction/reaching-hand behavior, actual arrival sound,
full competing-camera/permission failures, director integration and sustained
power/thermal/memory/frame behavior remain open.

Primary contracts: [OpenCV Android distribution](https://opencv.org/opencv4android-usage-models/),
[OpenCV 4.12 FaceDetectorYN](https://docs.opencv.org/4.12.0/db/d11/group__objdetect__dnn__face.html),
[camera timestamp sources](https://developer.android.com/reference/android/hardware/camera2/CameraMetadata#SENSOR_INFO_TIMESTAMP_SOURCE_REALTIME),
and [Camera2 sessions](https://developer.android.com/media/camera/camera2/capture-sessions-requests).

Device evidence: **16 live checks**, **24 lifecycle checks** and an integrated
**14-check petting audio regression** pass on camera-slice APK:
`3b5cc1de7370c411d5aae308cad0f4f5a9500535461651db92b24352645dd467`.
Live analysis measured approximately 1.88 Hz; Settings and Home both remove Pip's
camera client at the OS. Disable survives process restart, fresh return obtains
new frames without inferring absence, and the original denied camera permission
is restored through Android Settings. Audio still renders the approved complete
PCM buffer and preserves cooldown/no replay with the shared runtime present.

An expanded isolated **9-check public-fixture stage** then passes on current APK:
`f76551cdfe32d2f1c1437cd06f2768f4e5417fbc51422a8c7569590b4f60b1ae`.
The added proof reports public-fixture rectangles for comparison only. All three
native libraries were verified byte-identical to the camera-slice build. The
unchanged Fairphone detector runs separately in isolated host OpenCV 4.11.0.86 /
NumPy 2.2.6 wheels on the same hash-checked JPEG/I420 fixtures. Target kind/count,
normalized coordinates and scores agree within 0.0005; this verifies the port's
actual preprocessing/decoding, in addition to positive detection. Physical camera
results never enter this reporting path. Assembly/lint pass with zero errors and
the same six unsuppressed advisories.

Reports remain local at `/tmp/pip-adr4-vision-{fixtures,live,lifecycle}-report.json`,
`/tmp/pip-adr4-vision-reference.json` and
`/tmp/pip-adr4-vision-audio-petting-report.json`; each device stage records its
installed APK hash. The app is left running with original preferences restored,
**Look around off** and camera permission denied. These are development-slice
results; all remaining full-parity rows above remain authoritative.

## Local sound awareness and microphone ownership — 5 December 2026

`core/acoustic.*` ports the complete original local onset/novelty model: bounded
mono 16 kHz s16le blocks, RMS and adaptive room floor, 0.8-second warm-up,
onset/hysteresis, 2.5-second cooldown and at most sixteen coarse level/crossing
signatures with habituation. Pause discards envelope calibration and retains only
the original transient cooldown/habituation. Five differential groups compare
full Python/C++ state and event timelines, including synthetic tones/noise,
extremes/variable blocks, masks, repeated sounds, history bounds and invalid clocks.

`native/acoustic-body.*` retains the original accepted-response interval, curious
expression (0.8 seconds), small tilt and blink, preserving current gaze. A sixth
group tests actual face acceptance, touch/output priority, stale/provenance and
capture-generation/interaction gates, the interval across transient bodies, and
frozen visible ball play without an obsolete acknowledgement/outcome. Reflex
state belongs to the Application separately from the worker's acoustic core.
No audio event opens speech/model work, identifies a sound/person/direction or
directly trains character state. All **31 host suites** pass.

`AudioOutput` is the sole microphone-acquisition and speaker-output owner. Its
private `AcousticCapture` uses one ordinary AudioRecord with nonblocking mono
16 kHz PCM. A bounded drain and one partial block stay in RAM; delayed audio is
discarded instead of replayed. Hardware timestamps, when available, bound capture
age separately from read time. Recorder state is rechecked for Android silencing,
mute and communication mode. Teardown is confirmed before speaker playback or
another microphone owner may start; an unconfirmed handle is retained and fails
closed. Deliberate speech will join this coordinator rather than create a second
independent recorder.

Fresh foreground/consent data and audio-worker renewal each bound capture to
500 ms. A separate watchdog checks every 25 ms and may stop that same recorder;
it cannot acquire one or mutate the core. The haptic worker publishes a suppression
deadline before submitting each finite motor request. Settings, disable, Home,
explicit work and owned playback stop capture, discard pending input and require
settling/fresh warm-up on resumption. Ordinary silent touch preserves the original
capture behavior while native face priority rejects acoustic interruption.

**Sound awareness** starts off, with a separate explanation and Android microphone
permission requested only when chosen. It describes local changes rather than
speech recognition, sound identity or spatial direction. An amber native indicator
appears while authorized capture is active. No PCM, transcript or sound recording
is saved, transferred to the workstation or sent to a model. The build still has
no Internet permission. Debug inspection keeps aggregate level/floor, counters,
timing and ownership only. Camera permission and preference remain independent.

The OnePlus delivers actual 16 kHz mono samples with working hardware timestamps.
Observed input advances at approximately 16,000 samples per second, processed in
50 ms blocks. Quiet-room level was approximately 0.0002
normalized RMS, with no fabricated onset. This demonstrates delivery, not room
stimulus sensitivity or a false-positive benchmark. Android app-ops independently
reports active microphone use and its cessation when ownership is revoked.

The worker-stall proof uses a debug-only package-scoped broadcast, without an
Activity transition. It asserts that the same foreground capture owner/generation
stays opted in and unmasked while the audio worker is held for two seconds.
The independent watchdog stops the recorder, Android confirms microphone use has
ended before that worker resumes, and recovery releases the old handle and opens
fresh capture. An earlier launch-intent test also recreated the Activity and
therefore did not isolate expiry from foreground cancellation; it was replaced.
This proves worker-thread stalls. Whole-process freeze and unresponsive platform
calls are broader failure cases and are not established by this test.

The main launcher uses one task so repeated launch requests do not create concurrent
native bodies over the same character/activity runtime. Old body callbacks also
cannot drain the current audio owner's events. Device checks independently cover
task reuse, remembered disable, Home/background access cessation and fresh return
under the same Application. The original character UUID, preferences and microphone
permission are preserved/restored through normal Android Settings. Shell permission
revocation is unavailable on this firmware and is not required.

Physical onset/reflex quality, integrated competing-app/route/silencing cases,
broader process failures, sustained power/thermal/frame behavior and deliberate
speech remain open. Relevant primary contracts:
[AudioRecord](https://developer.android.com/reference/android/media/AudioRecord),
[recording configuration](https://developer.android.com/reference/android/media/AudioRecordingConfiguration)
and [Android audio-input sharing](https://developer.android.com/media/platform/sharing-audio-input).

Final sound-slice APK SHA-256:
`520a4975a417f42051f5713e86d3ffa5cc0199950fca70470eaa6d75554e4f40`.
Assembly/lint pass with zero errors and the same six unsuppressed advisories.
The exact installed build passes **15 live, 14 guard, 23 lifecycle and 21 ownership
checks (73 total)**. The ownership stage includes actual purr API requests
publishing suppression and approved petting playback with OS-confirmed microphone
exclusion, normal completion and fresh resumption. The amber-indicator capture
was visually inspected. These supersede the initial sound builds and weaker
launch-intent stall fixture.

Reports remain local at `/tmp/pip-adr4-acoustic-{live,guard,lifecycle,ownership}-report.json`,
each with the installed APK hash. Host evidence is in
`/tmp/pip-adr4-acoustic-host-report.json`. The [Android guide](../../companion/android/README.md)
documents independent test stages and restoration. Cleanup restores the original
preferences and denied microphone permission; everyday Fairphone state remains
untouched.

The existing **22-check play scene/control regression** also passes after the
launcher change: all three fixture families, native draw
acknowledgement, object strips, touch pause/freeze/resume, ending, simulation
exclusion, remembered disable and ordinary-scene restoration. Its report is
`/tmp/pip-adr4-acoustic-play-scenes-report.json`.

The **9-check isolated vision regression** also passes, including all
four public JPEG/I420 cases and geometry/score agreement with the unchanged
Fairphone Python/OpenCV reference. Its report is
`/tmp/pip-adr4-acoustic-vision-fixtures-report.json`. The launcher/source changes
therefore retain the tested existing play and detector paths; mixed physical
perception quality and sustained costs remain separate open work.

Those two existing-path regressions used launcher/source-owner APK
`6eae467ca2d994b98b5197fefd31b92ee27ce3c52bee6f1118d2b0de80b91df7`.
The subsequent app change samples acoustic application time after permission/status
metadata preparation so a slow Binder query cannot make an old capture appear
fresh. Native runtime code did not change. A targeted native case rejects fresh
receipt with expired physical capture; all six acoustic groups and the complete
73-check device matrix pass after that final ordering change.

## Offline recognition decoder — 5 December 2026

The Android speech foundation now uses the official Vosk 0.3.75 ARM64 runtime,
through its stable C API, with the **unchanged** Fairphone
`vosk-model-small-en-us-0.15` archive. Runtime/header/model bytes are pinned and
verified; Android builds do not download. The older Android 0.3.47 runtime was
inspected but not selected because its ELF loads have 4 KB alignment. The chosen
runtime has 16 KB load alignment and the complete APK passes `zipalign -P 16`.
Actual 16 KB-device execution and other Android versions remain untested.

A separate lazy speech worker validates every public model file before cache
reuse, or rebuilds replaceable code cache from the verified packaged archive.
It never accesses character checkpoints. The native adapter implements bounded
16 kHz mono s16le batch and streaming recognition, a 15-second cumulative cap,
250 ms submissions/125 ms stream decoding pieces, 1,000-codepoint results and
monotonic cancellation tokens. Cancellation is checked between native decoding
blocks; native calls already executing must return before their result can be
discarded. The worker has no microphone, speaker, face or learning authority.
No Android speech service, JNA or Linux runtime binary is packaged. The APK still
has no Internet permission.

The pinned upstream public `test.wav` is compared with the **unchanged**
`fairphone/speech.py` running host Vosk 0.3.45 and the same model. Both batch and
streaming transcripts match on the OnePlus. This verifies one public fixture,
not general recognition accuracy or identical output across all recordings.
The original recognizer's imperfect transcription is preserved for comparison;
an initially assumed number transcript was removed from the proof in favor of
the actual reference output.

The decoder proof passes **13 cases**, repeated after process restart and
deliberate public-model cache corruption. Cases cover nonempty partials, empty
input, exact/oversized/odd/cumulative bounds, cancellation before begin, live
stream cancellation, concurrent native-decode cancellation, fresh-token recovery
and token reuse rejection. The surrounding runner passes **23 checks**,
including verified cache reuse/rebuild, OS microphone inactivity and unchanged
character identity, preferences and permissions. Only explicit debug reports of
this public fixture contain text. The public recording is removed after testing
and is not packaged in the app.

For the 8.308-second fixture, observed OnePlus decoding is approximately
1.2–1.4 seconds for batch/streaming, with model validation/loading approximately
0.55 seconds from cache and 1.1 seconds when rebuilding. Concurrent native
cancellation returns in approximately 0.05 seconds in this test. These short
measurements are not sustained frame, memory, thermal or battery budgets.

Recognition-slice APK SHA-256:
`478b3648a70b787278b27da28f7e92c8a8124dba16d328cf555cde43a3d4dd87`.
Assembly/lint pass with zero errors and six unchanged advisories. This exact build
also passes the **9-check OpenCV fixture/reference regression** and **14-check
same-owner microphone watchdog regression**, including ordinary permission
restoration. The **22-check play regression** passes with identical recognition
code in preceding APK
`40e78c77e2734bc0ebb8d3715a4858e0add0c08312258baf854179ff8e3cddd2`;
the subsequent build adds upstream dependency notices only.

Evidence remains local:
`/tmp/pip-adr4-speech-{recognition,vision,acoustic-guard,play}-report.json`,
`/tmp/pip-adr4-speech-reference.json` and
`/tmp/pip-speech-reference/provenance.json`. The
[Android guide](../../companion/android/README.md#local-speech-recognition-foundation)
documents preparation and reproducible commands. Live push-to-talk ownership/UI,
Amy/Piper synthesis, eSpeak fallback, reply/director policy and follow-up listening
remain open; this is a decoder foundation, not completed speech parity.

## Amy/Piper synthesis and eSpeak fallback — 5 December 2026

The native Android voice foundation now retains the Fairphone's complete local
engine choice: Amy-low through Piper 1.8.0's phonemization/ID mapping and
per-sentence normalization, with eSpeak-ng 1.51 en-us at 155 WPM as fallback.
The Amy model/configuration and both compiled dictionary sets are unchanged,
verified reference bytes. ONNX Runtime 1.32.0 uses its official Android ARM64
native runtime with one intra/inter-op CPU thread and telemetry explicitly
disabled. There is no platform/cloud TTS, Python runtime or Linux executable
library on the phone. Linux wheels/deb packages supply data/notices only.

Piper's exact eSpeak phonemizer source and the older fallback are compiled into
separate private native libraries. A linker export map prevents their global
eSpeak symbols from interposing. The old SpeechPlayer dependency needs C++11;
the adapters remain C++17. Both use the status-returning initialization API to
avoid eSpeak's default `exit(1)` error path. Native source, Android runtime,
model/data provenance and upstream notices are pinned in
[`tts-runtime.json`](../../companion/android/tts-runtime.json).

The adapter preserves the 400-**codepoint** text bound, including supplementary
Unicode, Python whitespace/raw-phoneme behavior, sentence grouping, exact model
scales and float-to-PCM normalization. PCM is mono 16 kHz for Amy and 22.05 kHz for
fallback. An additional generous 300-second output bound limits allocations; the
fallback retains its eight-second synthesis deadline. Monotonic cancellation
tokens, ORT termination and the fallback callback discard cancelled output.
Cancellation never selects the fallback to speak a cancelled request. Primary
load/synthesis errors instead select the independent fallback.

These engines produce RAM PCM on the Application speech worker. They do not own
a microphone, AudioTrack, face intent, character file or learning event. Public
voice/model caches are independent, verified and repairable; their corruption
cannot reset character identity. Symbol/library separation is **not process
crash isolation**. Broker/failure isolation, production request ownership, audio
focus/playback integration, push-to-talk, reply/director policy and follow-up
listening remain required before speech parity is complete.

The fixed public proof passes **17 cases**, repeated across process restart and
deliberate primary-cache corruption. It covers normal/forced-fallback synthesis,
Amy after both libraries load, Unicode/input bounds, cancellation before a job
and after each native engine reports active, fresh-token recovery, actual missing
ONNX model fallback, and engine reopening after close/failure. All **eight**
phoneme/ID fixtures match the unchanged Fairphone Piper Python pipeline exactly:
punctuation, numbers, mixed Unicode, newlines, raw phonemes and Python whitespace.

The surrounding device runner passes **28 checks**, including installed APK
fingerprint, mono PCM/rates/normalization, reference duration/energy, OS microphone
and owned-output inactivity, cache reuse/rebuild, and unchanged character identity,
preferences and permissions. Only fixed public synthesized WAVs are transferred;
they are removed from the app at cleanup and no reference fixture WAV is packaged.
No device microphone or speaker is opened by this proof.

The host reference uses unchanged `fairphone/speech.py`, exact Fairphone Piper
Python/data files with a host 1.8.0 ABI bridge, host ORT 1.32.0 and Ubuntu eSpeak
1.51+dfsg-12build1. For the fixed phrase, the **first fallback PCM is byte-identical**
to the reference in all three process runs. Amy's stochastic waveform/durations
vary as expected while its phoneme/ID sequence stays identical. The unchanged
Vosk 0.3.45 code produces the same transcript for reference and Android output
from each engine, including the fallback's existing transcription errors. This
is a regression probe, not a physical intelligibility/comfort evaluation.

Observed Amy synthesis is approximately 0.39–0.41 seconds for 2.4–2.56 seconds of
public speech. Primary validation/loading is approximately 0.82 seconds from
cache and 1.6 seconds when rebuilding. Native-active cancellation returns in
approximately 0.002–0.006 seconds in these fixtures; this does not establish a
worst-case native-operation deadline or whole-process failure recovery. The APK
is 196,832,528 bytes; sustained memory, power, frame and thermal costs remain open.

Voice-foundation APK SHA-256:
`8c5cdbc9c84c3cc0595f0be889993f057769c67a8f1ac9da48ff2c40c7b93416`.
Assembly/lint pass with zero errors and the same six advisories. Every added
native library has 16 KB ELF load alignment; the APK passes `zipalign -P 16`.
Actual execution on 16 KB devices is untested. This exact build also passes the
existing **23-check recognition** and **9-check detector/reference** regressions.

Evidence remains local at `/tmp/pip-adr4-voice-report.json`,
`/tmp/pip-adr4-voice-{recognition,vision}-report.json`,
`/tmp/pip-adr4-voice-reference.json`, `/tmp/pip-tts-reference/provenance.json`
and the public WAV exports named by the voice report. Reproduction and reference
runtime shape are in the
[Android guide](../../companion/android/README.md#amypiper-and-espeak-synthesis-foundation).
The installed app is returned to its ordinary foreground test profile, with
awareness/calls off and original camera/microphone permissions unchanged.

## Remote speech process and bounded IPC — 6 December 2026

Recognition and synthesis now run in an unexported, bound `:speech` service.
The Application's `SpeechWorker` is a main-thread broker; the remote Application
does **not** construct character/checkpoint, calibration, face, sensor, camera or
audio owners. The recognizer JNI moved out of `libpip_face` into
`libpip_recognizer`. Both processes share the app UID for verified cache access;
this is fault containment, not a separate security sandbox.

The production client API supports model preparation, bounded batch recognition,
streaming begin/feed/end and synthesis. One operation is in flight, with an
utterance token retained across stream feeds. Requests carry body, binding epoch,
request and process-instance provenance. Binder carries bounded input/metadata;
larger PCM crosses a reliable RAM pipe, in at most 4 KiB atomic writes. The output
cap remains 300 seconds of mono PCM. No production recording/transcript/voice file
is created. Cancellation discards output and ends the worker; the next explicit
request starts a fresh instance, without replaying the old request.

The main view supplies factual foreground/focus/Settings authority every 100 ms.
A 500 ms source gap revokes the request. The remote control thread separately
requires a lease no more than 750 ms ahead; expired leases cannot be renewed.
Both clocks include suspend, and a resumed old heartbeat cannot revive a request.
Unhandshaken startup is bounded to 1.5 seconds. Client job deadlines also bound
native stalls. Settings/Home, client/binding loss and timeout close the worker;
foreground return alone does not bind or replay work. The original main-process
audio owner remains the only place that can acquire a microphone or speaker.

The exact OnePlus build passes **17 internal broker cases and 26 surrounding
device checks**. These cover real batch/streaming recognition, matching partials,
Amy PCM, **2,429,474 bytes** of generated fallback PCM crossing the pipe, cancellation
and rejection of an actual received IPC reply held across cancellation. The
fault cases include a five-second native sleep, withheld service heartbeats and
native `abort()`. Observed stall timeout is **1,222 ms**, service-lease expiry is
**816 ms**, and the PID-filtered Android crash log confirms **SIGABRT (signal 6)**
in the speech worker. Each failure admits a fresh explicit request/new worker.

The face PID and native body remain unchanged throughout the fault sequence,
drawing continues, and a real touch is accepted afterward. Executable mappings
confirm the loaded face library in the UI process and all five speech libraries
only in remote workers, with no face library in the worker. Android maps these
uncompressed libraries directly from the APK, so the check correlates executable
offsets with ZIP entry ranges and includes a positive control. The initial raw
filename-only inspection was insufficient and was replaced.

Settings/Home release the service, no worker restarts in the background, foreground
return does not replay work, and Android rejects external access to the unexported
component. Identity, preferences and permissions are unchanged. Public fixtures
open neither microphone nor speaker and are removed at cleanup. A native-dialog
test lookup was corrected for uppercase button text; no production UI change was
needed.

Broker-slice APK SHA-256:
`e1b41597fd428d2529359887d3dc5042579792a1165ee785240968de758b9fe7`.
Assembly/lint pass with zero errors and six unchanged advisories. An initially
used API-30 `fcntlInt` call was replaced with API-26-compatible pipe writes.
The APK passes 16 KiB ZIP alignment checks. The same build also passes the
existing **23 recognition**, **28 voice** and **9 detector/reference** checks,
with the engine fixtures now executing through the remote service.

Current reports are `/tmp/pip-adr4-broker-report.json`,
`/tmp/pip-adr4-broker-{recognition,voice,vision}-report.json` and
`/tmp/pip-adr4-broker-fault-evidence.json`; a workspace-local copy is retained in
the ignored `companion/android/.evidence/speech-broker-2026-12-06/` directory.
The [Android guide](../../companion/android/README.md#speech-process-broker)
documents reproduction and limits.

These injections establish the tested speech-worker paths, not whole-app or
platform freeze recovery, memory-pressure behavior, other native-component fault
isolation or sustained resource budgets. The subsequent slice below adds live hold-to-talk and owned speech playback.
Model/director integration, camera conversation, web, remaining tuning and
migration still need completion and evidence. Full Fairphone parity remains open.


## Live hold-to-talk and owned speech playback — 6 December 2026

The Activity now exposes a native Hold to talk control, deliberate release to
submit, Cancel, listening/transcription/thinking/speaking feedback and an
accessibility start/stop activation path. A voice-specific ordinary microphone
permission request does not turn on passive sound awareness. Permission grant
requires a new deliberate hold. Contact with Pip's face, Settings or foreground
loss cancels the conversation generation; stale callbacks cannot publish or play.

`ConversationSession` retains utterances and text only in RAM. Deliberate capture
reuses `AcousticCapture` and the sole AudioOutput worker, including its recorder
acquisition, nonblocking drain and release path. It accepts mono 16 kHz s16le,
discards holds under 100 ms, and automatically releases at 12 seconds or 384000
bytes, matching the Fairphone controller. Up to 300 ms of Pip's own output tail
is discarded. Muted/silenced capture, expired authority, delayed samples or
unconfirmed teardown discard the utterance instead of submitting stale input.
The remote recognizer retains its independent 15-second input bound.

Speech PCM returns through the existing remote broker and plays through the same
owned AudioTrack path, using its native 16 kHz/22.05 kHz rate, speech media
attributes, transient non-delayed audio focus and the Fairphone's 0.75 gain.
Nonverbal-call enable/volume and quiet gates remain separate from explicit speech;
Android media volume is respected and never changed. Capture is released before
output starts. Foreground and worker leases expire after 500 ms; separate
watchdogs can stop the same recorder or pause the same speech track while the
audio worker is stalled. They never acquire replacement hardware.

The native body receives `voice_state` directly. Conversation immediately hides
and pauses play, revokes pending presentation receipts, and suppresses ordinary
character/perception/environmental offers without treating speech as Settings.
Ending speech allows the existing play controller to resume under its ordinary
rules. Conversation overlay input is not a completed touch-learning gesture.

This slice uses the exact existing Fairphone director connection-unavailable
response. It establishes the audio interaction path, **not external-model or
full conversation/director parity**. Endpoint configuration, validated director
decisions/actions, turn history, camera/web tools and follow-up conversation
remain required. Full Fairphone notice/error-state timing and conversation HUD
behavior also need comparison. Physical voice listening, accessibility service evaluation,
route/competing-app/focus matrices, whole-process/platform freezes and sustained
resource budgets also remain open.

Final slice APK SHA-256:
`0e85d2eafd708f4e0012fd3d9629d0bffbb34b83b1ad4a09ac5bf3ac6be6d575`.
Assembly and lint pass with zero errors and six unchanged advisories; the APK
also passes 16 KiB ZIP alignment. The same installed APK passes **46 deliberate
conversation checks**, the existing **23 recognition checks** (including model
cache recovery), and **21 real passive-microphone/nonverbal ownership checks**.

Observed automatic release was 12.251 seconds including ADB/status polling.
During the injected two-second playback-worker stall, the main face advanced
91 frames between the test samples. The separately sampled 16 kHz AudioTrack
was paused with its lease expired, more than 1.3 seconds before the audio worker's
stall ended; resumption released the old track without replay. The capture
watchdog independently ended OS-attributed microphone activity during a separate
worker stall, and discarded that utterance. This is thread-stall evidence, not a
whole-process/platform-freeze guarantee or a sustained frame-rate measurement.

In-flight recognition cancelled by Home returns idle without an engine-error
notice or stale reply. Conversation callbacks are invalidated before broker
revocation can synchronously report cancellation. Idle conversation attachment
also preserves independent speech-engine proof requests. An early test assertion
used a stale worker-published token during a deliberate worker stall; the runner
now verifies the separately sampled actual AudioTrack state instead.

Reports, build/lint logs and source hashes are retained in the ignored
`companion/android/.evidence/conversation-2026-12-06/` directory. Reproduction is
in the [Android guide](../../companion/android/README.md#live-hold-to-talk-and-spoken-output).
Cleanup leaves foreground Pip idle with its original identity/preferences,
passive camera/sound and nonverbal calls off, original denied microphone
permission restored, and no active recorder, camera or bound speech worker.
Actual fallback-track playback and broader transition coverage remain required
alongside the full conversation work above. No Fairphone state was migrated.


## Portable director contract foundation — 6 December 2026

`companion/core/director.*` now ports the existing activity/LLM decision contract
without network, model execution, clocks, filesystem or action authority.
Eleven differential groups compare **177 native contract vectors** against the
unchanged Fairphone Python modules. Coverage includes normalized field defaults,
finite numeric and boolean rejection, Unicode codepoint limits, Python whitespace
in bounded queries, simulated-work restrictions, wake subscriptions, current
activity replacement, exact explicit-turn reply binding, dynamic camera/web
availability, tool/reply exclusivity, ambient English rejection and all scripted
choices/offline/no-results fallbacks. The new suite joins the shared host runner.

This is a host-tested foundation, not an installed model/director capability.
The Android HTTP transport, endpoint controls, asynchronous attention scheduling,
source/context integration, action delivery, temporary conversation history and
camera/web tooling still require implementation and device evidence. The current
installed audio-slice APK continues to use the reference connection-unavailable
reply. No text is sent to a model by this foundation.


The full shared host runner now passes **32 suites**, including the new director
contract suite. Five existing local-socket suites initially hit the workspace
sandbox's `PermissionError`; all five pass when rerun with permission for their
isolated test sockets. The other 27 pass inside the sandbox. Both the original
sandbox result and final per-suite evidence are retained under
`companion/android/.evidence/director-contract-2026-12-06/`.


## Portable attention actor and Android JNI — 6 December 2026

`core/attention.*` now ports the complete `ActivityRuntime` state machine, keeping
network execution, hardware and clocks at the host boundary. `takeRequest()` and
`complete()` expose one asynchronous job/result slot. Timeouts retain the worker
slot; physical contact, release/revision changes and newer turns reject stale
results. The actor retains selective/coalesced wakes, layered suspension, quiet
or unavailable-body action refusal, action outcomes, bounded state and
no-progress/no-facts offline restoration. Existing independent play remains a
separate owner rather than a second simulation inside the attention actor.

Explicit dialogue has the original temporary eight-message history, eight-entry
reply lookup, turn cancellation, image-context labels, camera-session prior
interest restoration, one-search flow, source/read provenance and web-trace
redaction. Conversation/web evidence does not become a persistent activity
episode. Anonymous visual context is fresh, conversation-only and excludes
tracking identifiers. Physical touch and episode-owning source names can be
bound to Android's own adapters without impersonating the reference device.

The host differential suite passes **24 groups and 1008 full state snapshots**,
plus invalid persistent-state boundaries, against unchanged `activity.py`.
The Android JNI bridge separately passes **12 device checks**, comparing **13
public timelines and 212 full snapshots** through the compiled ARM64 actor.
Standalone proof actors leave the same live face/body drawing, preserve actual
character counts/identity/preferences/permissions, and open no microphone,
camera, speaker, speech worker or network. Genuine app touch works afterward.
Input bounds, nesting and duplicate keys are enforced by the JNI parser; generic
JSON exceptions avoid echoing private data. Only fixed public reference fixtures
are written by this debug proof.

This is not yet the live Android director. HTTP transport/endpoint controls,
foreground scheduling and source/body/checkpoint integration remain required.
In particular the host must revoke network authority and handle foreground gaps;
the actor itself owns no watchdog or worker. The same app continues to use the
reference unavailable-connection reply. Host preflight found the existing local
Fairphone model configuration and confirmed its configured model in the LAN
server's model list; no character data or utterance was sent. This does not yet
prove Android application connectivity or a model-backed turn.


The final bridge APK is
`8bee96a8de0f3c22446b8f9016d7eb4fb71b40c0c58f92d8bad56ca32c9b6844`.
It passes assembly/lint (zero errors, six unchanged advisories), 16 KiB ZIP
alignment, the 13-timeline/212-snapshot ARM64 proof and all **46 live conversation
regression checks** on that same installed build. The shared host runner passes
**33 suites**, with a targeted attention rerun after adding the factual
one-episode/one-wake case. Current reports, source hashes and fixed fixture
references are retained under ignored
`companion/android/.evidence/attention-2026-12-06/`.

The next integration must keep a single platform network worker, post completion
to the actor's owner thread, reject old body/request authority, and preserve the
existing low-priority face-action/outcome path. Ordinary conversation history is
transient; deliberate camera-session closure clears its context. Attention's
compact persistent extension belongs in the existing atomic character writer;
conversation, image and web payloads must stay out of that checkpoint. Foreground
gaps need explicit unknown-observation/timer handling rather than fabricated
progress. Raw sensor frames must be shared from their existing owner, not captured
or drained a second time for the director.


## Live Android director and model transport — 7 December 2026

The Application now owns one main-thread attention actor and one asynchronous
HTTP model worker. Requests carry the unchanged Fairphone prompt, dynamic strict
schema, temperature, token bound and thinking setting. The native boundary
validates complete responses against current turn/tool/activity authority.
Response bytes, Unicode, nesting and duplicate keys are bounded; diagnostic
counters contain no utterance, model reply, URL or transcript. Failures use the
reference fallback; cancellation has no fallback-speech authority.

Ordinary native Settings now saves the model base URL, ID and timeout through an
atomic file, separately from character and body preferences. Blank address/model
leaves the connection off. No local endpoint is embedded in the APK. An explicit
LAN HTTP connection is supported and described as unencrypted in the dialog;
HTTPS retains system CA verification. The normal INTERNET permission and network
security configuration add one intentional lint advisory for cleartext support.
The other six advisories remain unchanged; lint has zero errors.

A separate watchdog expires model authority after 500 ms without foreground
renewal. Only the main owner touches the actor and face. Native face pointers are
unbound before body destruction; a foreground gap cancels requests/turns, clears
stale observations and freezes review timers without inventing offline progress.
The next foreground body starts with fresh observations. Ordinary temporary
dialogue history survives that body change inside the same Application process.
A missed main-thread renewal also returns the conversation UI from thinking to
idle after authority revocation. A deferred cancellation callback avoids recursive
configuration while the voice HUD changes state.

Actual touch uses `android-touch`; existing physical sensor frames are shared
with the actor rather than captured/drained again. The environmental owner
supplies factual episode IDs and Android source names. Anonymous passive visual
counts remain timestamped, conversation-only and short-lived. Low-priority face
actions report the actual arbiter outcome. Actor attention snapshots join the
existing single character writer and omit conversation, image and web state.
Camera/web capability flags remain false until their host adapters exist.

The host contract comparison now passes **12 groups / 189 vectors**, including
the outer HTTP-response contract. The attention comparison passes **25 groups**,
retaining **1008 full reference snapshots** and adding foreground-pause
invariants. Character tests pass nine groups. The complete host runner passes
**33 suites**.

The initial direct phone probe failed because the OnePlus was on a network that
could not reach the server. The owner corrected its Wi-Fi. A read-only phone
probe then received HTTP 200 and found the configured model. Build
`10eda492a3b33063a5251af18a14631ca68b77c0f10ae089a21ae30097dced78`
passed **19 direct-network device checks**: two fixed public turns completed
local speech, temporary dialogue survived Home/return, the follow-up carried two
prior messages, and the face kept drawing in the same process. No ADB reverse
route was added; no microphone or camera was opened. The test restored exact
original connection files, identity, preferences and sensing permissions.

The final integration APK is
`4ff7eaa2a35b3ee5b5b0c453ce0c26b75b4ffed908a3da8fcece3a9a260046a4`.
That same installed build passes assembly/lint, signature verification and 16 KiB
ZIP alignment, plus all of these independent, sequential phone runs:

- **12 HTTP device checks / 17 internal cases:** valid/Unicode decisions,
  incomplete and malformed output, wrong turn, forbidden ambient/camera/web,
  response/content bounds, invalid UTF-8, timeout, legacy redirects without POST
  replay, redirect loops, explicit cancellation and withheld model lease.
- **23 controlled integration checks:** ordinary connection UI, exact public
  request/history/schema validation, actual local speech, Home/return, and a
  delayed reply across a 1.2-second main-thread stall. Missing renewal releases
  the thinking UI; late completion never speaks. Two subsequent turns complete
  with two explicit model successes and zero explicit-turn fallbacks.
- **19 direct Wi-Fi checks**, repeated on this final APK without an added ADB
  route: two explicit model successes, zero explicit-turn fallbacks, two completed
  spoken turns and exactly two prior messages in the follow-up request.
- All **46 deliberate-microphone/local ASR/offline-reply/playback regressions**,
  with the external model connection off. Room audio and transcripts stay local;
  original denied microphone permission is restored through Android Settings.

Each runner restores its original connection/preferences/permissions and leaves
Pip idle. No Fairphone profile was migrated. An earlier controlled run lost its
follow-up during foreground transitions; its failed report is retained separately.
The final probe waits for the Activity transition to settle, and main-lease
revocation now explicitly cancels the pending UI callback. Final controlled and
direct runs both pass; those results do not establish whole-process/platform
freeze behavior or sustained resource costs.

Reproduction is in the [Android guide](../../companion/android/README.md#live-model-connection-and-director).
Controlled HTTP fixtures exercise the real Application transport via a temporary
test route; their results must remain distinct from direct Wi-Fi evidence.
Reports, logs and source hashes belong under ignored
`companion/android/.evidence/model-director-2026-12-07/`. Explicit camera
conversation, web, remaining tuning, migration and everyday/disconnected
validation remain required for full parity.


## Explicit camera capture adapter — 7 December 2026

`VisionInput` now owns both passive front-camera sensing and explicit rear/front
capture. The modes share the existing camera worker and CameraDevice fields;
there is no second camera acquisition path. Explicit mode bypasses passive
detection/arrival policy. Snapshots carry session, generation and frame IDs,
require a camera timestamp newer than the snapshot request and reject stale
callbacks. Replacing or cancelling a capture cannot publish its old frame.

The adapter packs bounded I420 into one off-main encoding job. A small JNI
encoder uses the already packaged OpenCV runtime to rotate pixels upright and
encode JPEG at the reference quality 75, longest dimension at most 1024 pixels
and at most 512 KiB. It starts from pixel planes, so camera EXIF/location metadata
cannot be copied into the JPEG. CameraImage owns a RAM byte buffer with explicit
clear-on-discard semantics; no path selects an image file. No physical frame
is saved, pulled to the workstation or sent to a model in these proofs.

Foreground and camera-worker leases expire after 500 ms without renewal. A
separate guard closes the same leased CameraDevice even when its normal worker
is stalled. Main continues renewing during normal operation. Expiry clears only
the revoked generation's pending data, and notifies the current caller without
letting a stale callback reopen capture. Passive inference diagnostics now carry
the actual capture generation; the director requires a matching generation
before accepting anonymous counts. Whole-process/platform freezes remain open.

CameraDevice.close is asynchronous. Pending configuration is coalesced and a
new open waits for onClosed, including while a prior open is still completing.
This avoids depending on a permissive camera backend during switches. See the
[Android CameraDevice contract](https://developer.android.com/reference/android/hardware/camera2/CameraDevice#close()).

The first physical proof passed rear/front capture, JPEG rotation and worker
stall recovery, but cleanup stopped on a retained OxygenOS permission subpage.
The original denied permission was restored immediately using its visible
Android control; the helper now follows the current permission page. That failed
report is retained separately. Subsequent verification uses the final same-APK
reports below.

This implements the capture adapter only. Full camera conversation still needs
the native preview/session controls, image delivery through the existing model
owner, exact visual-intent behavior, cached-photo versus fresh-photo handoff,
front/rear retry semantics and automatic half-duplex follow-up listening. The
portable actor already supplies camera session/history/prior-interest policy;
its platform integration remains open. The model still receives camera_available
false and rejects image context until that integration is present.

The final capture-foundation APK is
`16b97b8650cfac69daed57f8725ebdda585a5a58c8b58c5938b298856e5d4997`.
Assembly/lint, signature verification and 16 KiB ZIP alignment pass; lint retains
zero errors and the same seven warnings recorded above. On that same installed
APK, sequential device runs pass **109 checks**:

- **14 capture checks**, including nine internal proofs: public synthetic I420
  tests verify JPEG dimensions, all four pixel rotations and invalid inputs;
  physical rear/rear/front/recovered-rear snapshots have fresh timestamps and
  bounded upright JPEGs. Android reports the camera inactive before the injected
  two-second camera-worker stall ends. The same face continues drawing, and
  explicit frames never enter passive perception, speech or model work.
- **26 passive-camera lifecycle checks**, including disable/re-enable/restart,
  fresh local inference and Home during a confirmed worker stall. OS camera
  release occurs before the worker can resume; offline time does not fabricate
  an arrival.
- **23 controlled model-flow checks**, including two genuine explicit replies,
  temporary history across Home/return, local playback and cancellation/recovery
  across a stalled main thread.
- All **46 deliberate-microphone/local recognition/offline-reply/owned-playback
  regressions**, with the external model connection off.

Every run restores original preferences and ordinary permission choices. No
physical image or room audio is saved or transferred by these proofs. The shared
creature core's 33 source files match the earlier successful 33-suite host run;
the new image encoder is exercised through its compiled ARM64 JNI on-device.
Reports, final source hashes, build/lint/alignment/signature logs and the earlier
cleanup failure are retained under ignored
`companion/android/.evidence/camera-capture-2026-12-07/`. Reproduction is in the
[Android guide](../../companion/android/README.md#explicit-camera-capture-foundation).


## Native manual camera conversation and image inference — 7 December 2026

`CameraConversation` now routes deliberate visual-intent phrases, fresh-photo
requests and ordinary cached-photo follow-ups through the shared attention actor.
`CameraPanel` provides an oriented native TextureView preview, rear/front switch,
fresh-look and close controls, alongside the same procedural face and hold-to-talk
path. Permission grant requires another deliberate start and does not enable
passive vision or microphone capture. Layout changes cancel old physical gestures
before remapping their coordinates. Android 13+ Back uses the platform callback;
the explicit Close control works across the supported API range.

One RAM photo belongs to the session. Normal follow-ups reuse it with fresh=false;
a visual-intent phrase or validated camera tool request captures another. Switching
clears the old photo and generation. A busy switch may retry the current utterance
once; another switch cancels that retry. Actor begin/end-session commands own
temporary history and prior-interest restoration. Settings, Home, process restart
and expired authority close the session without photo or reply replay. The preview
window is secure while camera content is visible.

The existing single model worker now takes an owned copy of the selected RAM
image. Session, camera generation, frame ID, facing, timestamp, JPEG header and
dimensions must match. Extra path metadata, missing bytes and wrong frame/session
authority fail before HTTP; no path selects a file. Visual requests retain the
reference JPEG/one-megabyte/25-second bounds and unchanged prompt/schema/parameters.
Worker copies are cleared without destroying the session's cached source. Image
bytes and dialogue remain excluded from character snapshots and diagnostics.

The first real camera UI test completed a rear-photo spoken fallback but stalled
on the next cached-photo reply. Content-free diagnostics showed all PCM arriving
while the speech engine thread was idle and the client still waited for EOF. The
received Android 13 Bundle can retain the parcel's duplicate pipe writer. The
service now clears that Bundle after extracting request fields, explicitly
recycling the retained parcel while its Job owns the extracted descriptor. See
[AOSP BaseBundle.clear](https://raw.githubusercontent.com/aosp-mirror/platform_frameworks_base/android13-release/core/java/android/os/BaseBundle.java).
The IPC format, voice models and PCM remain unchanged. A same-worker consecutive
synthesis case now joins the broker fault proof. Camera session audio exclusivity
also changes only on ownership transitions, so a UI refresh cannot pause an
already playing reply. Stage and byte-count diagnostics contain no speech text.

After that fix, the full **36-check** manual UI run passed on APK
`f7e45b53610c926df494ee4cc8767349165a455a920ef9ab4d27ad1bace3fc50`.
It exercised real rear/front RAM photos with external inference off, actual local
speech, cached/fresh follow-ups, one busy-switch retry, second-switch cancellation,
Back closure and no session/photo replay after restart. No microphone was opened
and no physical image left the app. Earlier failed reports are retained separately.

The controlled image transport matrix now passes **15 cases**: fresh/cached and
large public JPEGs, pending-request face continuity, stale generation/session/frame,
path injection, missing/unmatched bytes, invalid dimensions/JPEG, oversize rejection,
explicit cancellation and withheld lease. A generated large payload exceeded the
text-only limit and used the visual bound. Only generated pixels reach its fixture
server; private camera output is never used by this network proof.

The configured server also passed a genuine direct-phone Wi-Fi image request on
APK `3d9b82bcd425f3f0d927991c8359d4ee9cea20445fe75b085723bf01e18e088b`: it read
the code from a generated public text card, returned a validated exact-turn reply
and used no fallback, in **2306 ms**. Ten checks passed without an added ADB route.
The phone's enabled awareness/call choices were preserved; only generated pixels
and public fixture context entered this request. Normal model settings stayed off
and unchanged. This proves configured vision inference separately from physical
scene quality and the real-camera/local-playback UI proof.

The final same-APK checkpoint is
`3d9b82bcd425f3f0d927991c8359d4ee9cea20445fe75b085723bf01e18e088b`.
Sequential device runs pass **193 checks**, including the ten direct Wi-Fi image
checks above:

- 11 controlled image-transport checks covering 15 internal cases.
- 32 manual camera conversation checks with camera permission already granted.
- 26 broker checks covering 18 internal cases, including consecutive Amy pipe
  transfers in the same worker and large eSpeak PCM.
- 12 controlled HTTP checks covering 17 internal cases, and 23 integrated
  model/history/local-playback checks.
- 42 deliberate microphone/recognition/offline-reply/playback checks, with
  microphone permission already granted.
- 12 explicit camera checks covering nine internal proofs, and 25 passive-camera
  lifecycle checks.

The capture run initially asserted OS inactivity immediately after the adapter
requested closure. Android still attributed camera use at that sample. The
timestamped failure is retained. The host probe now observes asynchronous release
throughout the original two-second worker stall; it does not extend the stall or
change the APK. The passing run observed OS camera release **622 ms before** the
worker could resume, then verified fresh rear-camera recovery. This separates a
close request from confirmed OS release.

Assembly/lint, APK signature verification and 16 KiB ZIP alignment pass. The 33
portable-core C++ source/header hashes match the earlier successful 33-suite host
run. Original raw preferences, permission choices, model configuration files and
character identity were verified after restoration; awareness and nonverbal calls
remain enabled as the owner had selected. The explicit session is closed, voice
is idle, the speech service is unbound and no ADB reverse route remains. Normal
opted-in passive sensing may run. Reports, logs, source hashes and the earlier
failed observations are retained under ignored
`companion/android/.evidence/camera-model-2026-12-07/`.

The newer Back opt-in adds an intentional UnusedAttribute warning on API levels
below 33; the explicit Close control remains available there. Lint has zero errors
and eight warnings, without suppressing the Back-navigation error that led to the
platform-callback implementation.

Automatic half-duplex camera follow-up listening and microphone pause/resume are
not implemented yet. Those, broader sensor/call coexistence, physical scene/voice
review, web, remaining Motor Lab work, resource/lifecycle coverage and migration
remain required for full ADR-4 parity.


## Automatic camera follow-up listening — 7 December 2026

Camera sessions now start local streaming recognition when their preview is ready
and microphone permission is already granted. Pause microphone cancels capture,
recognition and the current reply; Resume microphone deliberately starts a new
segment. A session without microphone permission still supports preview and
fresh-look controls. Permission requests remain ordinary Android interactions,
and granting permission requires a fresh camera gesture. Passive opt-ins are not
changed. Hold-to-talk remains available alongside the session controls.

The same AudioOutput/AcousticCapture owner opens the only recorder. Streaming
uses its existing foreground and worker leases, mono 16 kHz input, hardware
timestamp validation, self-sound settling and 12-second/384000-byte capture
bound. One synchronized RAM ring feeds the existing speech broker's native Vosk
stream, in chunks at least 125 ms when available and at most 250 ms per request.
There is no Handler queue of captured blocks and no new recorder, engine process
owner or character writer. Segmented text stops recording and closes the native
recognizer before it enters the existing camera/director/model/reply pipeline.

An initial 400 ms queue policy passed its first physical/public-fixture run but
then discarded a valid public utterance during a decoding spike. That failed
report is retained. The queue now preserves the reference's complete bounded
12-second utterance while the same foreground authority remains valid. Hardware
input must still be fresh when captured; revocation clears the pending PCM. The
whole segment also has a 27-second limit, combining the existing Android
12-second capture and 15-second recognition budgets. Per-request speech deadlines
remain enforced. This allows slower local decoding without an unbounded backlog
or permission to execute cancelled work.

An empty final segment restarts after 50 ms without a model turn or spoken
fallback. Successful playback starts a fresh listen after 300 ms. Capture or
recognition failure pauses the microphone until another gesture. Home, session
close, body changes and cancelled generations cannot restart recording. Camera
switching during recognizer preparation cancels that listen; only a genuinely
pending/current reasoning or spoken turn can consume the one permitted retry.
The previous completed utterance cannot be selected merely because a new stream
is preparing.

The pure production PCM ring passes eight JVM groups: small polls, FIFO order,
reference chunk bounds, slow-decoder backlog, whole-utterance bounds, total
processing deadline, final draining and cancellation. Device proofs distinguish
actual microphone ownership from hash-pinned public PCM and generated silence.
Public fixture inputs use the same ring, broker, Vosk stream and reply pipeline,
with the external model off. Debug entry points accept no arbitrary media path
or transcript and require the shell's DUMP permission. No physical media is saved
or transferred by these proofs.

A subsequent photo regression closed a healthy camera session during a reply.
Content-free lease diagnostics identified the cause: the watchdog sampled the
clock and then read a concurrently renewed camera heartbeat, producing a worker
age of **-1 ms** while foreground renewal was only 74 ms old. The old strict
0–500 ms test treated that negative age as expired. The camera guard now captures
its renewal timestamps before its comparison clock and uses that immutable
sample for both the predicate and diagnostics. Passive microphone authorization
had the analogous context-after-clock ordering and now reads its current context
before sampling time. The 500 ms bounds are unchanged. The other audio, speech,
model and haptic admission paths were reviewed for the same ordering issue.

Three additional JVM groups force a renewal during the clock callback, retain
real foreground/worker expiry at 501 ms, and reject a future timestamp already
present in the snapshot. Reintroducing the original clock-before-heartbeat order
in a temporary production-helper copy makes the race regression fail. The
11-group normal run passes. Earlier failed queue, harness-control and camera
lease reports remain separate from the final device reports.

The final listening/lease checkpoint is APK
`4a4689779f8778c808bdd9b0424c0645e12f19ddfbefad654f0763cfb256d67e`.
Sequential runs on that same installed build pass **201 device checks**:

- 35 automatic-listening checks, including real microphone PCM entering Vosk
  incrementally, pause/resume, generated empty segments, public segmented speech,
  half-duplex playback, automatic return to listening, switching during stream
  preparation, audio-worker stall discard/recovery and Home/close cancellation.
- 33 manual photo-conversation checks with the microphone explicitly paused.
- 26 speech-broker checks covering 18 internal cases, and 42 deliberate
  hold-to-talk/recognition/offline-reply/playback checks.
- 12 explicit capture checks covering nine internal proofs, and 25 passive-camera
  lifecycle checks. The OS confirms actual camera release before the injected
  camera-worker stalls end.
- 13 passive-microphone guard checks: actual local PCM delivery, OS-confirmed
  release while the audio worker is stalled, and fresh capture after recovery.
- 15 normal coexistence checks with passive vision, sound awareness and calls
  enabled: explicit rear-camera talk replaces passive capture, microphone pause
  keeps it suspended, a paused camera switch stays muted, and closing restores
  fresh front-camera perception and local sound awareness. No photo was requested
  or captured in this handoff run. No nonverbal clip was active in the observed
  explicit states; a full eligible-call/competing-output matrix remains open.

Assembly/lint, APK signature verification and 16 KiB ZIP alignment pass. Lint
retains zero errors and eight documented warnings. The 11 JVM groups pass,
including rejection of the deliberately reintroduced sampling-order bug. The
33 portable-core C++ source/header hashes still match the earlier successful
33-suite host run. These device runs use the external model connection off; the
earlier direct Wi-Fi text/image evidence remains separately build-attributed.

The exact raw preferences, original permission choices, model configuration
files and character UUID are preserved. Final checks confirm the explicit camera
session is closed, conversation is idle and the speech broker is unbound. Normal
passive camera/audio requests and calls remain enabled as the owner selected; no
ADB reverse route remains. Reports, content-free timelines, source hashes, build
and JVM logs, mutation evidence and retained earlier failures are under ignored
`companion/android/.evidence/camera-listening-2026-12-07/`. Reproduction is in the
[Android camera guide](../../companion/android/README.md#camera-conversation).

Remaining camera parity includes the reference's Interrupt action while a reply
is being prepared/spoken, its brief captured-photo overlay fade (Android
currently flashes white), broader permission/competing-resource and stale-worker
fault coverage, and physical scene/voice review. Web, complete Motor Lab controls,
sustained/disconnected/reboot/update validation, everyday signing and character
export/import/handoff remain required. Full ADR-4 parity is still unfinished.


## Camera Interrupt control and captured-photo feedback — 7 December 2026

The camera microphone control now follows the Fairphone state-dependent action:
Pause during a live listen, Resume when paused, and Interrupt during capture,
reply preparation or playback. Interrupt cancels the current generation and
starts a new listen, rather than muting the session. Hold-to-talk and the separate
Cancel action remain available.

Pending capture cancellation now removes the matching snapshot request. Capture
focus/encoding/timeout errors carry their frame request ID; an error belonging
to an interrupted frame cannot close the newer session pipeline. Camera-device
and foreground failures still revoke the whole camera session. No timeout or
lease bound was widened.

A fresh selected photo now produces the reference brief photo acknowledgement
in place of the white flash. The existing image worker decodes one bounded JPEG
copy, validates its dimensions, clears the compressed copy and posts at most one
UI result. The coordinator rechecks that it is still the selected RAM frame. The
panel checks its session/generation token before displaying it. The actual photo
is fit to the viewport with a dark background, fades over 200 ms and is detached
at 210 ms. Cached follow-ups do not repeat the acknowledgement. Close and camera
switch clear it immediately. If Android disables animations, it remains briefly
visible without fading, following the public
[ValueAnimator policy](https://developer.android.com/reference/android/animation/ValueAnimator#areAnimatorsEnabled()).

The View uses an explicit BitmapDrawable: Android 13's
[ImageView source](https://raw.githubusercontent.com/aosp-mirror/platform_frameworks_base/android13-release/core/java/android/widget/ImageView.java)
shows that setImageBitmap keeps a reusable drawable. Avoiding that setter also
avoids retaining a photo cleared before its first draw. Displayed bitmaps lose
the View's references without manual recycling, following the
[Bitmap recycling contract](https://developer.android.com/reference/android/graphics/Bitmap#recycle());
never-displayed stale results can be recycled immediately. Images remain in RAM,
with no file path, media export or image content in diagnostic reports.

Device proofs count actual ImageView draws rather than a requested animation. A
shell-only DUMP-protected debug hook holds an already decoded photo for 600 ms;
closing the session before publication must reject it by generation before its
one-second decode deadline. Another hook holds real capture encoding and then
fails it; Interrupt must discard that old request's error while the fresh local
listen continues. Both use the external model off and transfer no physical media.

The initial integration APK
`1ced8b548f7e1dc2c88043d5417b906499d96dca87d649bb77de53e7aa52b6fd`
passes **223 same-APK device checks** across eight sequential suites: 43 photo UI,
47 listening/Interrupt, 26 speech broker, 42 hold-to-talk/playback, 12 capture,
25 passive-camera lifecycle, 13 passive microphone guard and 15 coexistence
checks. These extend the preceding listening checkpoint with actual photo-draw,
late-preview, preparation/playback interruption and cancelled capture-error cases.

The final drawable-cleanup APK is
`2cd37edda5488817e1df7a16c1292ef7eafd6c54a838d112d03dd1f457026371`.
Only CameraPanel and CapturedPhotoView differ from that integration build. On
this final installed APK, the affected paths pass **105 focused device checks**:
43 photo UI, 47 listening/Interrupt and 15 normal awareness handoffs. Five newly
selected rear/front photos each receive one actual drawn acknowledgement; a
cached follow-up does not redraw it. A sixth photo is really decoded, then
rejected after session close before its deadline. Interrupt is verified during
real speech preparation and owned AudioTrack playback, followed by fresh OS
microphone capture. A delayed real encoding failure is rejected by its cancelled
request ID without closing the new listen.

Assembly/lint, APK signature verification and 16 KiB ZIP alignment pass on the
final APK. Lint retains zero errors and eight documented warnings. The portable
core's 33 C++ source/header hashes match the earlier successful 33-suite host
run; this change does not alter portable character policy. Final identity, exact
preferences, permission choices and model configuration are verified preserved.
The explicit session is closed, conversation idle, speech unbound, normal opted-in
awareness/calls restored, and no temporary ADB route remains. Reports, source
hashes, per-build logs, timelines and restoration evidence are under ignored
`companion/android/.evidence/camera-controls-2026-12-07/`.

Broader fault and physical review remain open, including binding delayed passive
detector failures to the generation that produced them when explicit camera
ownership has since changed. Web, complete Motor Lab controls, sustained and
disconnected operation, reboot/update coverage, everyday signing and character
export/import/handoff remain required for full ADR-4 parity.


## Generation-scoped passive detector failures — 7 December 2026

Passive detector load/inference errors now retain the Config belonging to the
frame that failed. Loading no longer chooses a camera generation during error
cleanup. The inference owner destroys its failed detector and passes the source
owner/generation to stopUnavailable. That path clears only matching queued input
and anonymous output, and closes a camera only if the current owner, generation
and passive mode still match. Unavailable-generation markers advance monotonically;
a delayed older failure cannot overwrite a newer revocation. Processed/replaced
passive input buffers are cleared without retaining raw frames.

A known failed detector stops requesting passive capture while retaining the
owner's opt-in and permission. Explicit preview, JPEG capture and conversation
bypass that unavailable detector. Relaunch loads it afresh, matching the
reference's unavailable-until-relaunch failure behavior. Failure diagnostics
contain source/current generations and mode, not image data or exception text.
The 500 ms ownership/worker leases and existing capture bounds are unchanged.

A private, fixed debug plan is consumed before camera startup. It holds a real
camera frame after packaged native model loading or actual detector execution,
then throws through production cleanup. A DUMP-protected release action makes
the handoff ordering explicit; a 15-second limit prevents an indefinite probe.
No Activity intent can arm this new fault plan. Four device cases verify current
load/inference failures and both errors released after a newer explicit preview
is ready. The old marker remains on generation 2 while explicit generation 4
keeps receiving frames. Each case completes a fresh physical photo, actual drawn
acknowledgement and local spoken reply with the model off. No physical image is
saved or transferred. Relaunch recovery, sound-awareness resumption, identity,
exact preferences and ordinary permissions are checked.

The final APK is
`4042b6bff46cbb3f58fa7d18f786f7da2a9d71681a2ad5c5254db2d39f6c9c50`.
It passes **223 same-APK device checks** across seven sequential runs:

- 72 checks covering the four real-frame detector-failure cases and recovery.
- Nine public JPEG/I420 fixture checks, including four internal detector cases.
  Prepared bytes match the archived OpenCV 4.11 reference; ARM64 model output
  geometry and confidence remain within the established comparison tolerance.
- 25 normal passive-camera lifecycle checks and 12 explicit capture checks,
  including actual OS camera release during a camera-worker stall.
- 43 photo UI checks and 47 streaming/Interrupt checks.
- 15 normal enabled-awareness handoff checks.

Assembly/lint, signature verification and 16 KiB ZIP alignment pass. Lint retains
zero errors and eight documented warnings. The 33 portable-core C++ source/header
hashes still match the earlier successful 33-suite host run. Final checks confirm
exact raw preferences, original permissions, model configuration and UUID are
preserved; normal detection is healthy after cleanup, the private fault plan is
removed, explicit conversation is closed and speech is unbound. Normal opted-in
vision/audio and calls remain enabled, with no ADB reverse route. Reports, source
hashes, public-fixture/reference results, logs and restoration evidence are under
ignored `companion/android/.evidence/vision-failure-2026-12-07/`.

At that detector-isolation checkpoint, bounded web search/page reading remained
unported. The following section records its native implementation. Broader
permission/competing-resource/native-fault coverage and physical review, complete
Motor Lab controls, sustained/disconnected/reboot/update validation, everyday
signing and character migration remain required for full ADR-4 parity.


## Native bounded web search — 7 December 2026

Android now uses the unchanged attention actor's explicit `web_requested` /
`web_result` handoff. The Fairphone search-phrase grammar provides the direct
path; the configured model can request one lookup for another deliberate
question. The actor permits one search followed by a final answer, with no
ambient web authority. The final reasoning timeout starts again after web
completion, as on the reference client. No rooted device, runtime Python,
shell utility or embedded browser is needed.

Native provider adapters cover the reference's DuckDuckGo, Yahoo, Mojeek and
Startpage set, two bounded provider workers and one Yahoo retry. Their templates
come from hash-pinned DDGS 9.16.1. The canonical Yahoo URL and first-field adapter
are retained. On this phone DuckDuckGo returned HTTP 202 and Mojeek returned 403;
these do not become evidence. Yahoo required its temporary cookie session and a
desktop Chrome user-agent before the native adapter returned usable results.
Provider cookies are bounded, scoped to that provider attempt and never passed
to pages or retained across searches. Provider HTML is capped at 2 MiB, eight
redirect attempts and 8 KiB URLs, including a fully encoded 256-codepoint query.

The page reader resolves once, rejects every nonpublic/mixed DNS answer, pins
the chosen IP and revalidates redirects. HTTPS keeps system trust and the
original hostname for certificate checks/SNI. Pages retain four redirect
attempts, four-second socket/DNS waits, a 512 KiB byte limit and text MIME types
only. The tool returns at most four labelled snippets and two pages, with
160/400-codepoint title/snippet limits, 5,000 codepoints per page and a 30,000-byte
normalized UTF-8 envelope. The parser skips executable/navigation/form content,
prefers main/article text, limits nesting and checks cancellation while reading
input. It executes no scripts and loads no subresources. There is no shared
cookie store, proxy, hidden DNS re-resolution or persistent page cache.

The whole tool has an 18-second deadline and an independent 500 ms foreground
lease. The guard can close actual sockets while the UI thread is stalled. Turn,
owner and epoch fences reject old progress/results. A bounded resolver pool
caps lookups that the OS cannot interrupt. A native source panel shows the query,
progress, source URLs and actual read/snippet provenance while keeping Pip's
face visible. Dismiss/Back returns to the face; opening a source is an explicit
Android browser action. Search text/evidence remains transient and outside
character checkpoints and live diagnostic files. The core continues to discard
conversation decisions as persistent activity/learning summaries.

The parser is jsoup 1.24.1, SHA-256 pinned in `web-runtime.json`; offline builds
package its Java 8 base classes for the API 26 floor, excluding its JDK 11 HTTP
client. Pip owns network access. The APK includes jsoup/DDGS MIT licenses and
runtime/template provenance. Character, body, attention and model contracts are
not replaced by third-party policy.

The final APK is
`285ac94ded28e7d1181daa6584f5d62e959076f51f2a2e0f375a696ece8c7f12`.
It passes **27 JVM web contract groups**, **75 controlled device checks** across
ten cases and **16 direct-Internet device checks**. Controlled cases cover the
explicit fast path, actual model-selected tool request, valid final model reply
and local speech, snippet-only and empty results, private redirects, trusted-CA
but wrong-hostname rejection, oversized Unicode evidence, Home cancellation,
a real main-thread stall and a continuously trickling page stopped by the
whole-tool deadline. The fixture server observes actual TLS closure during
revocation. The native source panel and local playback remain in the same face
process; query, page marker and URLs are absent from the character checkpoint.

The direct phone-network run creates no ADB route and submits only the fixed
public query about Saturn's rings. It obtains four results and one readable
public page through Yahoo, correctly labels read/snippet sources, completes
local speech with the normal model connection off, and rejects a cancelled
second lookup without late speech. No physical media is sent to a provider or
model. The controlled client uses only a one-shot private-cache debug plan and a
hash-pinned public fixture CA, fixed loopback routes and a scoped model fixture;
it changes no system trust, DNS or saved model settings. Activity intents cannot
arm routing or supply arbitrary destinations, certificates or queries. Cleanup
removes the plan, certificate and routes and relaunches ordinary clients.

One earlier expanded run rejected the wrong-hostname pages and received a valid
model reply, but its speech turn was cancelled before completion. That failed
report is retained; the isolated case and final complete matrix pass. The
original interruption was not attributed from the then-available counters.
Content-free cancellation causes are now exposed, and broader resource/lifecycle
attribution remains open rather than treating a retry as proof of its cause.

The same APK also passes the **11-check native source-link dispatch/return**
proof, **23 controlled model-flow checks** and **223 detector/camera/listening/
awareness regressions**, for **348 same-APK device checks** in total. The latter
include all four real passive-detector failure cases, public/reference vision
comparison, passive lifecycle and explicit capture, photo UI, streaming/Interrupt
and normal enabled-awareness handoffs. The source-link proof checks explicit
Android intent dispatch and return to idle Pip; it does not claim the fixture's
example-domain page loads in the external browser. The 33 portable-core source/
header hashes still match the earlier successful 33-suite host run.

Assembly/lint, signature verification and 16 KiB ZIP alignment pass; lint has
zero errors and the eight documented warnings. Reports, the public UI review,
source hashes, parser/template provenance and earlier failed attempts are under
ignored `companion/android/.evidence/web-2026-12-07/`. The normal fresh-test
identity, exact raw preferences, ordinary camera/microphone permissions and model
connection are preserved. Final inspection confirms healthy opted-in local
vision/sound awareness, explicit conversation closed, speech unbound and all
debug fixture/fault plans, scoped trust and ADB routes removed. USB-connected
battery/thermal/main-process-memory snapshots are archived only as observations;
they do not establish sustained or off-USB performance. Full ADR-4 parity still requires complete Motor Lab,
broader resource/native-fault and physical review, sustained/disconnected/reboot/
update validation, everyday signing and controlled character migration.

The current web worker is thread-owned. The reference also has a disposable
process boundary: its owner can terminate an unresponsive tool after the deadline
and start another. Android process-level parser/VM-fault containment and recovery
still require an equivalent worker boundary and device evidence; socket closure,
cooperative parser cancellation and stale-result rejection alone do not establish
that part of parity.
