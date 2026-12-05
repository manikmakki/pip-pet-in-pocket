# ADR-3 implementation — comfortable inclinations and learned habits

## Interpretation agreed with the owner

All three independent activities are enjoyable. Choice reflects temperament,
comfortable momentary inclinations and experience-shaped habits. There are no
unmet needs, distress thresholds, attention rewards or deprivation clocks.
Movement, order and exploration are behavioral control dimensions, not diagnoses
or claims about subjective feelings. Existing playfulness, gentleness and curiosity
provide the respective starting weights. These associations are an experimental
implementation choice, not a validated psychological model.

## Minimal mechanism

`development.py` owns a versioned optional subtree of the existing character
checkpoint. It contains three bounded affinity estimates, two gentle-gesture
response estimates, three relative inclination balances, a 64-ID duplicate window
and at most 16 factual update summaries. It contains no object physics, raw
sensor content, dialogue, model output or person identity.

`IndependentActivities` remains the local activity owner. At bout start it samples
the current inclination fit. A natural ending with at least one native-acknowledged
action qualifies a single observation. The affinity target is 1.5 times that
initial relative fit, clipped to 0–1. Success rate, number of actions, duration and
completion are not the target. A geometrically accepted miss can qualify real
participation. An interrupted/expired/unpresented bout does not teach affinity.
A brief interruption followed by a natural ending can qualify the resumed bout.

An eligible bout updates affinity at rate 0.04 and gently shifts the comfortable
inclination balance: the exercised inclination multiplies by 0.72 and the others
by 1.08, bounded to 0.5–2.0. Balance persists across restart and never changes
because time passes. This is a deliberately simple activity-effect model. It is
not learned competence or proof of enjoyment. Random exploration can expose Pip
to actual experiences; random draws alone never update the checkpoint.

Selection multiplies the existing inverse-recent-frequency weighting by a
bounded habit factor (0.85–1.15) and inclination factor (0.8–1.2). Evidence ramps
habit influence over five bouts. Cooldowns, recent-family exclusion, optional
rest, activity disable, foreground rules and attention ownership remain intact.
All eligible activities retain nonzero probability; there is no forced training.

Completed physical `stroke` and `hold` gestures independently learn a contented
release duration. The target is `2.8 + 1.4 * min(1, gesture_seconds / 6)`, seconds,
with rate 0.04 and five observations before use. The character's existing learning
interval applies. A short gentle stroke gradually favors a shorter response;
a sustained gesture favors lingering. Native Qt publishes UUID-session/sequence
IDs; control gestures cannot teach this pathway. Native consumes the durations
through a renewable five-second `social_style` lease. Only a physical gentle
release uses them; immediate reflexes, petting, activity behavior and audio
ownership retain their existing policies. No new calls or vocal-rate changes
are introduced. Existing spontaneous preference-shaped expressions are unchanged.

## Persistence, recovery and controls

The mind remains the sole checkpoint writer. Development never performs I/O on
touch/render paths. Existing bounded save intervals, atomic replacement, backup
recovery and writer locks apply. Missing/invalid/incompatible developmental data
recovers to neutral *within the extension*, retaining character identity and old
touch preferences. Valid extension dictionaries retain their object reference
across checkpoint validation so the learner and checkpoint cannot diverge.
Production bout IDs use a fresh 128-bit session seed and sequence. Active worlds
and controller RNG state remain transient; no offline experience is reconstructed.

Existing perception habituation, persistent/revalidated environmental calibration,
visual tracks and acoustic habits are reused. This slice adds no environmental
learner, sensor activation, model work or network dependency.

Mind inspection commands:

```json
{"command":"development"}
{"command":"development_learning","enabled":false}
```

Learning disable is session-local and freezes learning while retaining acquired
behavior. Inspection shows initial/current relative inclinations, habit and final
selection multipliers, evidence counts, response durations and bounded summaries
with event ID, eligibility, target and before/after values. These controls are
for developers, not the ordinary companion interface.

`Development(..., isolated=True, rate=...)` supports accelerated isolated tests.
`reset()` rejects production instances and clears only this developmental state.
Synthetic experiences are accepted only in isolated learners. Production command
handlers do not expose a reset or experience injection API.

## Reproduction and evaluation

```sh
python3 companion/test-all.py
python3 companion/fairphone/check-runtime.py --output /tmp/pip-adr3-runtime.json
python3 companion/development_replay.py --output /tmp/pip-adr3-comparison.json
sh companion/fairphone/build-phone.sh
```

The comparison runs initially identical, seeded playful-touch, gentle-touch,
environmental-control and no-human profiles plus a frozen-learning control. Every
profile is executed twice and compared exactly. The implemented gentle pathway
changes in its context. Playful taps retain their old reflex; no additional playful
learner is claimed. The environmental profile is the unchanged-environment control;
new persistent environmental differences are deferred. Counts and learned
multipliers are reported separately, so a change in probability is not confused
with a guaranteed different finite random sample. A separate same-seed selection
test verifies that opposing qualifying fit histories change actual choices while
preserving all families.

The phone runner uses a copied candidate runtime, isolated character/preferences,
model disabled and passive sensors off. Normal Pip is stopped for foreground
ownership, then restored. Its native object trials are controlled simulations;
its ordinary startup bout runs through real native acknowledgement. Neither is
claimed to establish human perception or real physical touch adaptation.

## Limitations and owner review

Affinity is currently a learned contextual-fit proxy, not inferred enjoyment.
Activity associations and balance effects are deliberately explicit and require
longitudinal tuning. No optional competence adaptation was added. Bounded event
IDs supplement authoritative single-consumption producer lifecycles; they are
not an unlimited historical event archive.

Review ordinary desk use for comfortable pacing, recognizable habits and retained
variety. Repeated completed gentle strokes, separated by at least two seconds,
should gradually alter only the contented release timing. Shorter versus longer
physical gestures should lead to different timing, within 2.8–4.2 seconds.
Physical touch and subjective noticeability require owner observation. Restart
checks do not substitute for an actual device reboot trial. Short rendering
samples do not establish sustained CPU, power, thermal or physical input latency.
The previously documented intermittent native Qt shutdown fault remains a
separate engineering follow-up.

## Verification and installation — 4 December 2026

The final source passed **22 host suites / 294 Python tests**, including the
sanitized native face tests and JavaScript checks. All 17 existing deterministic
scenarios passed the portable runtime check on both host and ARM64 phone. Five
isolated developmental profiles passed exact repeatability comparisons; the new
selection test demonstrates experience-dependent choice differences. ARM64
compilation passed with warnings as errors. The eight developmental contract tests
also passed directly on the phone.

The full isolated phone trial passed **58 checks**, including learning from a
naturally selected and native-acknowledged bout, developmental persistence across
app restart, learning disable/reenable, synthetic-touch exclusion, all three object
families, visible interruption/resumption, audio ownership and protected-state
preservation. Mind, face, voice and vision exited 0 in that trial. This does not
resolve the earlier intermittent Qt shutdown fault.

The short controlled rendering sample measured **60.00 fps / 16.826 ms frame p95**
with activity, versus **60.00 fps / 16.797 ms** with play disabled. These are short
frame-swap samples, excluding compositor/panel latency; they are not sustained
resource or physical-touch measurements.

The five-file patch (`mind.py`, `continuity.py`, `development.py`, `independent.py`
and `phone-face`) is installed with source/build-matching hashes. The replacement
preserved character checkpoints, preferences, calibration, model configuration and
personality byte-for-byte while stopped. Normal foreground restart confirmed the
same identity, retained touch history, voice idle, independent play enabled and
production learning enabled. No developmental history was backfilled. The full
prior runtime remains at
`~/.local/share/pip-companion.before-adr3-20261204`; the existing `.previous`
backup was also retained. No production setting was changed for this install.

Raw isolated reports, the comparison, hash manifest and readiness booleans are
kept under ignored `local-artifacts/evidence/adr3/`. Developmental attribution is
available through explicit local inspection and is not added to model context.
Owner physical-touch observation, an actual device reboot and longer ordinary-use
assessment remain open. ADR-3 is implemented for evaluation; technical/subjective
acceptance is not declared complete by these controlled tests.

### Live physical-touch follow-up

The owner then completed gentle physical petting on the installed build. Local
inspection confirmed **six eligible completed strokes**, checkpointed under the
original identity. Stroke-response timing moved from **3.500 to 3.456 seconds**;
hold remained at 3.500 seconds with zero evidence. Attribution summaries confirmed
that physical updates affected only the stroke context. During the subsequent
read-only checkpoint check, an ordinary autonomous pebble bout also contributed
one activity observation; its attribution was separate from physical touch.

This verifies real physical experience ingestion and persistent contextual
parameter change. The owner confirmed performing the gestures but did not yet
supply subjective naturalness or noticeability feedback. Those observations,
longitudinal habit assessment, actual device reboot and sustained performance
measurements remain open; the initial small timing change is intentional.
