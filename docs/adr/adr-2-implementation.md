# ADR-2 implementation — independent object play

Date: 29 November 2026. Scope: Phase A assessment and Phase B firefly slice.
The initial firefly slice was installed and accepted by the owner. The phase A/B
record below is retained, followed by the three-activity continuation and the
30 November layout feedback.

## Integration decisions

ADR-1 is installed and behaviorally accepted. Its remaining acoustic onset/tail,
physical microphone interruption and extended listening-comfort measurements
remain open in [its implementation record](adr1/IMPLEMENTATION.md).

The existing `ActivityRuntime` owns the new `IndependentActivities` controller.
Local progression is independent of director availability and uses a supplied
monotonic clock and isolated seeded random generator. `--director none` now
retains the runtime, including local observation and play. Local phase changes,
results and diagnostics do not wake the director or invoke tools.

One firefly moves within a narrow strip above the eyes. Pip discovers, tracks,
commits an aim based on acknowledged native gaze, and attempts a catch while
the firefly continues moving. Distance determines catch/miss. A current accepted
native presentation commits the result. A successful catch briefly sparkles and
relaxes into happy eyes; it may offer the existing F playfulness utterance.
Misses may lead to another attempt, loss of interest or escape. There are no
human-controlled object gestures, scores or obligations.

The native face extends its existing attention arbitration with a renewable
350 ms activity lease. Touch, physical attention and deliberate presentation
retain priority. Freshness, sequence and interaction revision checks reject old
packets. Motion extrapolation is bounded to 150 ms; a stalled owner loses the
visible object and its expression automatically. Short interruptions preserve
state in RAM for at most 20 seconds. Missing body status suspends rather than
inventing an opt-out; an authoritative background/disable/Quiet terminates.

Virtual physics, activity history and traces remain ephemeral. The legacy
character checkpoint and simulated-work validator are unchanged. A checkpoint
written during firefly play was loaded with the previous HEAD runtime's actual
validator and Store, preserving identity and preferences. No offline progress
or persistent play-preference learning is introduced.

The existing voice service adds only the packaged playfulness call for activity
outcomes. It checks current activity/outcome identity and has one 120-second
activity-family cooldown, preserving the 12-second global audio cooldown.
It drops unavailable/busy/stale calls. Audio remains optional. Device tests also
exposed a pre-existing delayed-reply issue: voice now rotates its Unix socket
pathname after timeout, so an old acknowledgement cannot become another command's
body status. A real local-socket regression covers that case.

## Controls and initial tuning

The owner's clarified default is **on**, including upgrades from older settings.
The remembered `independent_enabled` application preference has a visible
**Independent play** switch. Quiet hours and explicit Quiet settle Pip and stop
play; muting voice permits silent play. No sensor permission is required.

| Setting | First-slice value |
| --- | --- |
| Initial quiet observation | 25–55 seconds |
| Quiet interval after a bout | 90–180 seconds |
| Firefly active lifetime | 11–17 seconds, plus a brief outcome/settling phase |
| Catch attempts | At most three per bout |
| Catch radius | 15 display pixels |
| Valid interruption | Up to 20 seconds in RAM |
| Recent activity history / trace | At most 8 / 128 records |
| Catch vocalization eligibility | 35% of accepted catches, further limited by audio ownership/cooldowns |

These values are engineering starting points. Catch rate, visual legibility,
frequency and listening comfort require owner evaluation on the phone.

## Source changes and reuse

- `activity.py`, `mind.py`, new `independent.py`: reuse the activity owner,
  character/quiet controls and session/touch lifecycle; add model-independent
  progression and bounded virtual diagnostics without per-frame persistence.
- `native/face.hpp`, `native/face.cpp`, `fairphone/phone-face.cpp`: reuse the
  procedural face, renderer, gaze damping and physical attention; add the small
  object layer, renewable lease and presentation acknowledgements.
- `fairphone/settings-panel.hpp`, `voice.py`, `phone-app.py`,
  `prepare-foundation.py`: extend existing settings, playback owner, optional
  director configuration and runtime packaging. No new runtime dependency or
  audio asset is introduced.
- `independent_replay.py`, `scenarios/independent/`, `test-independent.py`,
  native/voice regressions and `fairphone/test-independent-phone.py`: add seeded
  outcomes, long quiet pacing, interruption/expiry, stale output, absent status,
  persistence compatibility and isolated phone validation.
- README, architecture, interaction/build guides and ADR-2 record the behavior
  and the owner's rollout choices.

## Reproducible validation

```sh
python3 companion/test-all.py --output /tmp/pip-adr2-tests.json
python3 companion/replay.py all --output /tmp/pip-adr2-replays.json
python3 companion/visual_replay.py all --compare --output /tmp/pip-adr2-policy-comparison.json
python3 companion/fairphone/check-runtime.py --output /tmp/pip-adr2-runtime.json
sh companion/fairphone/build-phone.sh
```

The host suite includes the new controller and voice socket regression. Fourteen
deterministic fixtures include three new virtual-world scenarios; the separate
five-policy visual comparison remains a physical-attention harness. Native face
checks use address/undefined-behavior sanitizers. The ARM64 build uses warnings
as errors. All automated state is isolated; host results are not device results.

The isolated phone runner is staged beside a candidate runtime with quiet hours
disabled only in that candidate's personality. Normal Pip must be stopped first:

```sh
python3 /path/to/candidate/test-independent-phone.py \
  --root /path/to/candidate --output /tmp/pip-adr2-phone-proof.json \
  --restore-installed
```

It uses temporary character/preferences, a disabled director and an unreachable
model URL. Passive sensors stay off. It separately checks natural local startup,
controlled nonphysical touch/resumption, Quiet, off-switch persistence, native
ownership/stale packets, a stalled owner, and existing playfulness playback.
Direct native presentation injections are explicitly synthetic and are not
claimed as naturally achieved catches or real touch. Protected production file
fingerprints are compared before/after the trial. Only face/settings screenshots
are retained; no raw sensor content or transcript is recorded.

## Verified results and review installation

The final host run passed **21 suites / 275 Python tests**, plus both JavaScript
checks and the native face/render executables. All **14 deterministic scenarios**,
the **five physical visual-policy comparisons**, and the isolated portable
runtime checkpoint/restart check passed. The final ARM64 build passed with
warnings as errors.

The final isolated Fairphone trial passed **28 feature checks**, including an
existing v1 preference file without the new field, default-on migration,
autonomous startup with director disabled, controlled touch/resumption, Quiet,
remembered disable, stale interaction/sequence rejection, lease expiry, current
catch audio, successful real `paplay` completion and protected-state preservation.
The missing-field reader uses a non-mutating presence check; Qt's non-const JSON
indexing must not turn a missing key into a null value and silently disable play.

| Short reference-phone window | Idle, play off | Controlled firefly presentation |
| --- | --- | --- |
| Window duration | 3.02 s | 4.10 s |
| Frame rate | 60.00 fps | 59.99 fps |
| Frame interval p95 | 17.305 ms | 16.944 ms |
| CPU raster time p95 | 8.254 ms | 8.223 ms |
| Face CPU, percentage of one core | 82.52% | 83.26% |
| Mind CPU, percentage of one core | 1.99% | 2.20% |
| Face RSS | 107.35 MiB | 107.21 MiB |
| Mind RSS | 20.75 MiB | 20.74 MiB |

These are short diagnostic samples across candidate relaunches, not an isolated
incremental overhead, sustained power, thermal or memory-growth study. Voice RSS
varied substantially between those launches (about 257 and 187 MiB), so no
activity-memory conclusion is drawn from it. The frame gate was at least 57 fps
and no more than 2 ms added frame p95. The controlled playfulness call completed
with player exit 0 at gain 0.10; event-to-player-spawn was 42.167 ms, excluding
acoustic speaker onset and compositor/panel latency.

A seeded one-hour headless replay spent about 5.5% of simulated time in active
play. It demonstrated catches, misses and abandonment while retaining bounded
history/trace state. Host simulation throughput is not physical-device evidence.

**Known shutdown limitation:** the native face returned signal 11 on Qt shutdown
in both the candidate and a separate unchanged installed-baseline comparison.
Mind, voice and vision exited 0. The supervisor reaped the processes and ordinary
relaunch worked. The cause is not isolated; this remains an open platform cleanup
issue, rather than a clean-shutdown acceptance claim for this slice.

The tested code is installed in the normal Pip runtime. All seven changed runtime
file hashes match the final build manifest. The installed-build check confirmed
foreground operation, voice idle, independent play enabled, loaded character
identity/learning intact and preserved model configuration/personality. The
original pre-ADR-2 runtime remains at `~/.local/share/pip-companion.previous`.
Existing application preferences, calibration and purr profile were retained.

A later read-only check of the normal installed profile reported 59.81 fps and
an independently initiated bout that reached three misses and abandonment.
It also recorded 18 suspensions/resumptions with the existing physical sensing
configuration. This establishes progression under that configuration, not
naturalness; the frequency and appearance of those physical interruptions need
owner review and subsequent coexistence tuning.

Raw reports, manifests and face/settings screenshots are kept locally under the
ignored `local-artifacts/evidence/adr2-firefly/`. No private configuration,
character state, transcript or sensor recording is added to the repository.

## Remaining acceptance after the firefly slice

Owner review of readability, naturalness, catch frequency and sound comfort is
required before Phase C. Physical hand/pickup/petting and actual conversational
camera/microphone coexistence still need integrated owner trials. Controlled
native tests establish arbitration, not those physical experiences. Longer
CPU/RSS, power and thermal measurements and multiple ordinary sessions remain
open. The broader three-activity acceptance checklist is therefore not complete.

The owner subsequently accepted the firefly appearance and authorized the
three-activity continuation below. Extended physical and subjective acceptance
remains open.

## Phase C/D continuation — 29 November 2026

The owner accepted the firefly appearance and requested continued implementation
and an audible listening trial. Quiet hours are temporarily suspended **only in
the installed personality** by equal start/end times (`00:00`). The prior schedule
is saved in `~/.local/state/pip-phone/quiet-hours-before-trial.json`. Repository
quiet-hour defaults remain 22:30–08:00; explicit Quiet, sound mute and foreground
rules still take precedence. Existing voice enablement and volume 0.35 were
confirmed on-device without changing sensor opt-ins or character learning.

The same local owner now selects firefly, pebble tidying or ball play. Shared
mechanics cover discovery, observation, acknowledged gaze, a committed aim,
manipulation, accepted outcomes, contextual expression, interruption and rest.
Selection weights recent history, prefers a different eligible family, and uses
one global 90–180 second quiet gap plus a 240-second family cooldown. Sometimes
it chooses additional rest. Object/trace/history bounds and the legacy character
checkpoint boundary remain unchanged.

Pebble tidying creates 3–5 small stones. Pip examines and clears them individually
through gaze-directed actions. Clearing requires geometric alignment and native
acceptance; rejected actions leave the stones intact. Partial arrangements
survive short interruptions. Only clearing every pebble earns the satisfied
completion pose and contentment event. Partial abandonment leaves no obligation.

Ball play uses a position, velocity, friction and bounded restitution at the play
space edges. An accepted aligned nudge applies an impulse; real motion produces
bounces. Pip can pause to observe, miss a moving target, nudge again or settle.
There is no score or formal winning condition. At this stage, both new activities
occupied the same small strip above the face and preserved all ordinary touch
gestures. The 30 November layout follow-up below moves them beneath the eyes.

Firefly capture remains geometric, with an 18-pixel catch radius and a shorter
0.20–0.45 second committed gesture. This improves the initial overly low catch
rate without substituting a success coin flip. Most time remains quiet.

Six existing F calls now have activity contexts: curiosity for discovery,
playfulness for a catch, uncertainty for a miss, contentment for complete tidying,
surprise for a real bounce and relaxation for settling. Each request must match
the current native activity/event identity, call and event kind. Events are
considered once and dropped if stale, busy, muted or preempted. All activities
share the existing 120-second activity-audio cooldown and 12-second global audio
cooldown. Ambient tidying contentment uses ambient gain; the petting gain boost
remains exclusive to petting. No masters or derivatives changed.

The phone proof also exposed blocking diagnostic PNG encoding: the GUI could
stall long enough to trigger voice's existing health watchdog. Pixel capture
still happens on the GUI thread, while one bounded worker encodes the image and
returns the existing IPC reply when the file is complete. Idle adds no polling;
concurrent capture requests are declined. Voice's foreground/microphone watchdog
and suppression policy were preserved.

Validation adds per-family and mixed-family replay scenarios, geometric nudge
and clear acceptance, preserved partial tidying, global/family spacing, all six
context/call mappings, event cancellation and unacknowledged-action expiry.
The isolated phone runner's `--objects` mode drives each real local controller
against actual native gaze, captures each object style, and checks that voice
survives diagnostic captures. This is a controlled isolated trial, separately
labelled from ordinary autonomous selection and human physical interaction.

### Continuation results and next review

The final source passed **21 host suites / 282 Python tests**, plus JavaScript
and native face/render checks, all **17 deterministic scenarios**, the existing
five-policy physical visual comparison, the portable runtime smoke check and the
ARM64 build with warnings as errors. The isolated reference-phone proof passed
**39 feature checks**. Its actual-gaze object trials cleared all three pebbles,
produced four accepted ball nudges and four real bounces, and exercised a firefly
miss and natural disengagement. PNG captures were visually inspected for all
three styles; voice remained alive through the captures.

The short controlled activity window measured **60.02 fps / 16.928 ms frame p95**,
versus **60.00 fps / 16.959 ms** with play off. These remain short samples with
the same limitations as the earlier record. The native Qt shutdown signal-11
limitation still occurred; other services exited 0. No new clean-shutdown claim
or sustained power/thermal claim is made.

The three-activity build is installed. Protected state was unchanged during the
swap, and the installed files matched the tested hash manifest. Character
identity/learning, model configuration, personality and existing sensor settings
were preserved, including the temporary quiet-hours suspension. The immediately
preceding, owner-approved firefly runtime is retained as `.previous`; older
runtime backups were retained separately rather than discarded.

A bounded read-only watch of the normal profile confirmed one completed nonverbal
playback at ambient gain 0.175, with quiet policy false, while Pip independently
cleared four pebbles. This is playback/process evidence, not a claim about human
listening comfort or acoustic onset. Raw continuation evidence is stored only
under ignored `local-artifacts/evidence/adr2-variety/`.

Next step: owner desk/listening review of all three activities, especially whether
clearing and nudging are readable, the calls feel contextual, physical attention
interrupts appropriately, and the overall pace is comfortable. Longer camera,
microphone, physical touch and power/thermal comparisons remain open. No further
activity families are needed before this review.

Reproduce the continuation proof with `test-independent-phone.py --objects`
using the same isolated candidate procedure above. The default mode still
validates ordinary autonomous startup; `--objects` additionally selects each
family in the test driver without adding a production activity-selection UI.

## Owner layout feedback — 30 November 2026

The owner found ball and pebble play too small and too high on the display.
Both now occupy the lower third of the full phone window, beneath the eyes.
Their gaze coordinates move from the negative vertical band to the corresponding
positive band. Pebble ellipses grow from 5×3.5 to 10×7 render-pixel radii; the
ball's radius grows from 6 to 12 pixels, with a larger halo and highlight.

The phone paints these objects into a separate 480×95 strip using the existing
procedural renderer. This positions play relative to the full portrait display
instead of the centered face texture. The strip copies its pixels, scales from
its top-left corner, and uses the existing activity visibility/lease predicate.
The firefly keeps its original upper band, motion and drawing. No scheduling,
outcome, sound or interruption policy changes are included.

The owner also observed momentary object disappearance around petting or
attention animations. Transition smoothing and investigation of that behavior
are explicitly deferred at the owner's request; this layout change does not
claim to resolve them.

Validation passed **21 host suites / 283 Python tests**, the JavaScript and
sanitized native checks, all **17 deterministic scenarios**, the portable runtime
smoke check, and the ARM64 build with warnings as errors. The three firefly-only
replays match the preceding installed version exactly. New regression assertions
cover downward object/gaze coordinates, larger visible shapes and lower-band
render clipping.

The focused isolated phone run (`--contracts-only --objects --restore-installed`)
passed **33 feature checks**, including clearing three pebbles, four accepted ball
nudges and four real bounces. Full-window PNG captures were visually inspected:
the enlarged objects sit in the lower third, and the firefly retains its upper
position. This mode does not repeat the earlier natural-start or touch-resumption
trial. An initial run stopped at a test timing race after hiding the window; the
harness now waits for the compositor's asynchronous exposure/deactivation event
to revoke ownership before asserting the result. Production backgrounding and
interruption behavior were unchanged.

Short per-family windows, including a diagnostic capture, measured **59.91 fps /
16.955 ms frame p95** for pebbles and **59.94 fps / 17.062 ms** for the ball.
The play-off baseline was **60.00 fps / 16.929 ms**. These are frame-swap samples,
not sustained power/thermal or display-latency measurements. All services exited
0 in the final isolated run; the earlier intermittent native Qt shutdown fault
is not considered resolved by this observation.

The tested `independent.py` and `phone-face` are installed and their hashes match
the candidate manifest. Protected state was unchanged during the swap, and the
normal foreground runtime passed readiness, character-learning and configuration
preservation checks. Voice remains enabled at **0.35**, independent play remains
enabled, and the owner's quiet-hours suspension is retained. The preceding
three-activity runtime is now `.previous`; older backups were retained. Reports,
hashes and captures remain in ignored `local-artifacts/evidence/adr2-lower-layout/`.

## Closeout review — 30 November 2026

The owner accepts the revised idle activities as charming and confirms that
chitters/noises are contextually relevant. Visual readability and contextual
vocalization review are accepted. Android-port exploration is tabled and adds no
work to ADR-2.

The three-activity implementation is complete and installed for ordinary use.
Full ADR acceptance remains open: the owner plans desk coexistence during work
to assess frequency and intrusiveness, while integrated physical-attention and
camera/voice/touch/haptic regression coverage, the remaining touch-baseline
comparison, and sustained CPU/memory/power/thermal measurements still need
evidence. The prior 21-suite/283-test results, 17 replays and short phone trials
remain valid within their documented scope; no new device test or sustained
measurement was performed for this documentation update.

The owner-observed petting/attention transition discontinuity remains a deferred
follow-up. It has not been fixed or accepted as coherent, and the corresponding
ADR checkbox stays open. The earlier intermittent Qt shutdown issue also remains
documented. Neither limitation should be lost when preparing final closeout.

No activity-frequency, sound, quiet-hours or production settings were changed
for this review. Owner desk feedback can be brief: whether activity/sound is too
frequent or repetitive, whether Pip rests comfortably when ignored, and whether
physical interaction feels natural. Suggested observation durations in the ADR
are guidance, not a requirement for continuous monitoring or a formal study.
