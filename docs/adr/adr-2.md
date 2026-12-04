# ADR-2 — Independent Activity, Object Play and Behavioral Variety

**Project:** Pip — Pet in Pocket  
**Date:** 2026-11-29  
**Status:** Closed — implemented and owner-accepted (2026-12-04); technical follow-ups retained

**Closeout:** [Owner acceptance and follow-up disposition](#175-final-closeout--4-december-2026)

**Implementation agent:** Codex GPT-6.1 Sol  
**Implementation record:** [Independent object play](adr-2-implementation.md)  
**Repository:** https://github.com/manikmakki/pip-pet-in-pocket  
**Dependencies:** ADR-0 — Perceptive Companionship; ADR-1 — Nonverbal Vocal Identity

---

## 1. Foundational vision

Pip is a robotic companion that happens to possess the ability to converse and reason, rather than a conversational intelligence that happens to possess a face.

ADR-0 established Pip's environmental awareness.

ADR-1 established Pip's nonverbal voice.

ADR-2 establishes Pip's capacity to independently occupy itself.

Pip shall possess its own small virtual world in which it can pursue activities, express curiosity, play, experience behavioral satisfaction and rest without requiring human intervention.

Simultaneously, Pip remains perceptually connected to the physical environment it shares with its human companion.

The human is not the sole source of Pip's stimulation, nor the intended audience for every behavior.

**The human observes Pip existing in its own world, while Pip remains aware of the human's world.**

Pip does not need to entertain its human. Pip needs to be capable of entertaining itself.

## 2. Context and motivation

Pip currently possesses foundational capabilities for:

- Persistent identity and learned preferences.
- Procedural facial expressions, gaze and blinking.
- Physical touch and haptic interactions.
- Environmental perception.
- Social attention and habituation.
- Anticipatory hand tracking.
- Nonverbal vocalizations.
- Independent and resumable activities.
- Model-independent local behavior.

These capabilities provide the means to perceive, react and communicate.

The next developmental milestone is establishing a compelling reason for Pip to exhibit behavior between interactions.

Historical robotic companions, particularly Anki Vector, demonstrate the appeal of seemingly mundane independent pursuits.

Vector investigating, manipulating and flipping its cube can be engaging to observe because its behavior possesses context, intention, uncertainty, accomplishment and expressive resolution.

The object itself is relatively simple. The observable relationship between the creature and the object creates much of the appeal.

Pip should pursue an equivalent experience adapted to its current physical embodiment.

## 3. Architectural decision

Pip shall support locally executed, self-directed activities within a minimal virtual environment.

These activities shall:

- Originate independently of explicit human requests.
- Possess actual computational state.
- Produce observable consequences.
- Support variable outcomes.
- Influence Pip's facial expressions, gaze and vocalizations.
- Permit interruption, resumption and abandonment.
- Coexist with physical environmental awareness.
- Operate without language model inference.
- Require no human maintenance or participation.

Independent activity is a foundational behavioral capability, not an entertainment mode or a collection of idle animations.

### 3.1 The two-world model

Pip's behavioral experience spans two complementary environments.

**Physical environment**

- Nearby people.
- Approaching hands.
- Touch and physical movement.
- Ambient light.
- Acoustic events.
- Other available environmental observations.

**Virtual environment**

- Small interactive objects.
- Opportunities for exploration.
- Playful pursuits.
- Organization and tidying.
- Self-directed activity and rest.

Both environments may provide stimuli competing for Pip's attention.

They must remain distinguishable in the implementation.

A virtual firefly is not a detected physical insect. A virtual ball is not evidence of an object in the room.

Pip may legitimately accomplish an activity within its virtual environment without claiming that corresponding physical work has occurred.

### 3.2 Independent existence

Pip's activities must remain meaningful in the absence of a human observer.

The presence of a person may influence behavior but must not be a prerequisite for play, exploration or resting.

Success, completion and expressive satisfaction must arise from the activity itself, rather than from receiving human attention.

Pip must not continually interrupt its activities to solicit acknowledgment.

## 4. Behavioral design principles

### 4.1 Behavioral causality

Expressions should follow meaningful events.

Examples:

- A successful firefly catch may produce a delighted chitter.
- A near miss may produce a curious tilt.
- An unexpected bounce may produce a surprised expression.
- Completing a tidying activity may produce a satisfied murmur.
- Declining interest may produce disengagement.

Do not randomly schedule celebratory vocalizations independently of their behavioral context.

Randomness may influence whether or how Pip expresses an outcome, but the outcome itself must exist.

### 4.2 Recognizable habits without predictable choreography

Activities should possess recognizable characteristics while varying naturally between instances.

Variation may originate from:

- Initial object positions.
- Object movement.
- Activity duration.
- Pursuit strategy.
- Behavioral persistence.
- Success or failure.
- Environmental interruptions.
- Expressive intensity.
- Selection of subsequent activities.

A familiar activity may remain enjoyable when its execution and outcomes are not identical.

Do not equate behavioral variety with uniformly random behavior.

### 4.3 The delight of small accomplishments

Pip should occasionally express satisfaction following successful self-directed activity.

Celebration may include:

- A brief delighted vocalization.
- Relaxed or happy eyes.
- A small celebratory bounce or dance.
- A subtle head tilt.
- A momentary glance toward a nearby person.
- A quiet return to ordinary behavior.

Celebration must be proportional to the activity.

Not every successful action requires an audible or elaborate response.

### 4.4 Intrinsic motivation without obligation

Pip may possess internal behavioral tendencies representing:

- Curiosity.
- Playfulness.
- Sociability.
- Restfulness.
- Arousal.
- Interest in familiar or novel stimuli.

These tendencies influence activity selection and persistence.

They must not represent suffering, emotional deprivation or unmet needs requiring human intervention.

Pip may satisfy its motivations through independent activity.

A lack of human interaction must never create escalating demands, simulated distress, neglect penalties or guilt-inducing behavior.

### 4.5 Quiet existence is valid

Independent activity must not imply continuous activity.

Long periods of quiet observation, relaxation or rest are desirable.

The scheduler must permit choosing no active pursuit.

Pip should be comfortable doing nothing particularly interesting.

### 4.6 The creature is not performing

Pip must not behave as though its primary objective is attracting or retaining human attention.

It may occasionally share an accomplishment through a brief glance or expressive response, but this must remain optional.

Pip should continue to exhibit independent behavior when nobody is watching.

## 5. Initial implementation scope

The initial implementation milestone shall contain:

1. A minimal virtual object environment.
2. Reusable local activity mechanics.
3. Firefly catching.
4. Pebble tidying.
5. Ball play.
6. Environmental observation and exploration.
7. Resting and natural disengagement.
8. Contextual expression using ADR-1.
9. Behavioral selection, repetition controls and interruption handling.

The initial milestone is deliberately limited to three virtual object activities.

The architecture should accommodate a substantially larger repertoire without requiring a redesign.

Do not implement dozens of activities before validating the initial three.

## 6. Minimal virtual environment

Introduce a lightweight representation of interactive objects within Pip's display.

Objects may possess properties such as:

| Property | Purpose |
|---|---|
| Temporary identifier | Associate actions with a specific object |
| Object type | Determine available interactions |
| Position | Rendering and gaze targeting |
| Velocity | Movement and pursuit |
| Size | Collision or interaction geometry |
| Lifetime | Limit object existence |
| State | Available, moving, caught, cleared or expired |
| Interaction properties | Influence movement and outcomes |

This table describes conceptual requirements, not a mandatory schema.

### 6.1 Presentation

Virtual objects should complement Pip's established visual identity.

Requirements:

- Minimalist graphical representation.
- Face remains the primary visual focus.
- Objects occupy limited display space.
- Objects do not obscure important expressions.
- No intrusive interface elements.
- No scores, timers, health bars or progress meters.
- No transition into a conventional full-screen game.
- No mandatory instructions for the human.

The screen should continue to represent Pip's embodied presence rather than become an application dashboard.

### 6.2 Virtual agency

Pip must have a consistent means of affecting virtual objects.

Its actions may be expressed through gaze-directed interaction, eye movement, subtle facial gestures or other minimal visual mechanisms.

The exact interaction mechanism is delegated to Codex.

An observer should be able to understand that Pip attempted an action and that the object responded.

Objects must not simply follow a prerecorded animation while Pip independently plays an unrelated expression.

### 6.3 Simulation boundaries

The virtual environment must be:

- Locally executed.
- Bounded in memory and computational cost.
- Independent of external inference services.
- Compatible with deterministic replay.
- Capable of pausing or terminating safely.
- Independent of camera and microphone permissions.

A small custom simulation is preferred over introducing a general-purpose game engine or complex physics dependency.

## 7. Initial activity specifications

### 7.1 Firefly catching

**Purpose:** Establish playful pursuit, curiosity, uncertainty and accomplishment.

A small luminous object appears and moves through Pip's virtual space.

Pip may notice it, observe its movement and attempt to catch it.

Possible sequence:

1. Firefly appears.
2. Pip notices it.
3. Pip tracks its movement.
4. Pip attempts a catch.
5. Firefly is caught, escapes or expires.
6. Pip expresses an appropriate response.
7. Pip retries, disengages or rests.

The firefly should possess actual movement state.

Catch outcomes should follow the simulated interaction rather than an unrelated predetermined success animation.

Required variations:

- Different initial positions.
- Different movement paths.
- Successful catches.
- Near misses or escapes.
- Multiple attempts within reasonable bounds.
- Loss of interest.
- Interruption by physical environmental events.

A successful catch may produce a small visual effect and a delighted ADR-1 vocalization.

The firefly must not require the human to tap or interact with it.

### 7.2 Pebble tidying

**Purpose:** Establish methodical behavior, progress and quiet satisfaction.

A small number of virtual pebbles appear within Pip's space.

Pip investigates and moves or clears individual pebbles.

Possible sequence:

1. Pebbles become available.
2. Pip examines their arrangement.
3. Pip selects a pebble.
4. Pip performs a clearing or repositioning action.
5. The environment reflects the action.
6. Pip continues, pauses or abandons the pursuit.
7. Pip may express satisfaction when finished.

Required variations:

- Different arrangements.
- Different selection orders.
- Variable persistence.
- Partial completion.
- Successful completion.

This activity should generally be quieter and more methodical than firefly catching.

Pebbles must not accumulate indefinitely or become an obligation.

The presence of untidied objects must not imply distress or neglect.

### 7.3 Ball play

**Purpose:** Establish object manipulation and responsive play.

A small virtual ball becomes available.

Pip may observe, nudge, follow or bounce it.

Possible sequence:

1. Pip notices the ball.
2. Pip investigates it.
3. Pip performs a virtual nudge.
4. The ball responds according to its movement rules.
5. Pip observes the outcome.
6. Pip repeats the interaction or moves on.

Required variations:

- Different starting positions.
- Variable movement and bounce outcomes.
- Pauses for observation.
- Unexpected but bounded motion.
- Natural termination.

Ball play does not require a formal success condition.

The activity may be enjoyable simply through exploration and manipulation.

Do not introduce scoring or competitive mechanics.

### 7.4 Environmental observation and exploration

Pip shall continue to pursue physical environmental stimuli using ADR-0 capabilities.

Possible behaviors:

- Observing a nearby person.
- Following interesting movement.
- Investigating an unfamiliar sound.
- Examining a recently interesting area.
- Looking away after habituation.
- Returning to virtual play.

Physical perception remains independent of visible gaze.

Pip must not lose environmental awareness solely because it is engaged in virtual activity, subject to existing resource, lifecycle and privacy controls.

Do not fabricate observations when sensors are unavailable.

### 7.5 Rest and quiet coexistence

Pip shall naturally transition into lower-intensity behavior.

Examples:

- Relaxed eyes.
- Slower blinking.
- Quiet environmental observation.
- Brief settling expressions.
- Napping.
- Extended silence.

Rest is a legitimate selected behavior rather than a fallback indicating failure.

Pip must be able to return from rest in response to appropriate stimuli or independent activity selection.

## 8. Reusable behavioral primitives

The implementation should identify common mechanics across the three initial activities.

Candidate primitives include:

| Primitive | Responsibility |
|---|---|
| Discover | Establish awareness of an available object |
| Observe | Maintain attention without acting |
| Track | Follow a moving target |
| Investigate | Examine an uncertain stimulus |
| Pursue | Attempt to reach or affect a target |
| Manipulate | Apply an action to an object |
| Evaluate | Determine actual action outcome |
| Celebrate | Express accomplishment |
| Retry | Continue following an unsuccessful action |
| Disengage | End attention or pursuit |
| Settle | Transition into quiet behavior |
| Suspend | Preserve activity during interruption |
| Resume | Continue a valid interrupted activity |

These are conceptual primitives.

Codex should introduce only the abstractions justified by actual reuse.

Avoid a speculative universal behavior language or activity framework.

A future activity should ideally compose existing mechanics with a small amount of new object-specific behavior.

## 9. Activity selection and behavioral pacing

### 9.1 Local selection

Activity selection must remain functional without an LLM.

Use an inexpensive deterministic, probabilistic or utility-based mechanism compatible with existing activity ownership.

Potential selection inputs:

- Current behavioral state.
- Available physical observations.
- Available virtual objects.
- Recent activity history.
- Time since the last activity.
- Current arousal.
- Restfulness.
- Environmental novelty.
- Existing user preferences and quiet settings.
- Hardware capabilities.

Exact numerical weights are delegated to implementation and subsequent hands-on tuning.

Do not create a competing global motivational system if equivalent mechanisms already exist.

### 9.2 Behavioral pacing

Pip's behavior should predominantly consist of quiet coexistence, observation and rest, punctuated by occasional independent activities.

Initial tuning should favor conservative activity frequency and short play bouts separated by meaningful quiet periods.

Do not establish a fixed schedule of compulsory activity.

A person should be able to work alongside Pip for extended periods without continual animation or acoustic interruptions.

### 9.3 Repetition controls

Implement or reuse:

- Per-activity cooldowns.
- A bounded recent activity history.
- Limits on consecutive repetitions.
- Contextual eligibility.
- Variable activity duration.
- Bounded random variation.
- Vocalization cooldowns.
- Natural abandonment.

Repetition controls must operate across activity families where appropriate.

Switching from firefly catching to ball play must not circumvent a global limit on activity or vocalization frequency.

Allow familiar activities to recur over time.

The objective is sustainable variety, not perpetual novelty.

## 10. Integration with ADR-1

Use the established Sound Lab 003 Variant F vocal identity.

Do not introduce a new voice, synthesis engine or sound asset collection under this ADR.

Potential contextual mappings:

| Event | Candidate vocalization |
|---|---|
| Interesting object discovered | Curiosity |
| Unexpected object movement | Surprise |
| Near miss | Uncertainty |
| Successful catch | Playfulness |
| Tidying completed | Contentment |
| Activity concluded | Relaxation |

These mappings are initial expressive hypotheses and should be evaluated on the physical device.

The existing playfulness vocalization may serve as the initial delighted chitter.

Do not generate new audio assets unless an existing sound is clearly unsuitable and the limitation is documented for subsequent review.

### 10.1 Acoustic restraint

Audio is an optional expressive output.

Requirements:

- Most routine activity events may remain silent.
- Repeated accomplishments must not cause rapid repetitive playback.
- Playback respects existing volume, enablement and quiet-hour settings.
- No queued backlog of obsolete celebratory sounds.
- Explicit conversation retains audio priority.
- Ambient activity must not trigger speech recognition or model inference.
- Pip must not repeatedly react to its own vocalizations.

Muting sound must not prevent independent activity.

## 11. Attention and interruption

The existing attention and presentation ownership mechanisms shall govern transitions between independent activity and physical interaction.

### 11.1 Physical interaction precedence

Explicit physical interaction takes precedence over virtual activity.

Examples include:

- Petting.
- Tapping.
- Hold to talk.
- Pickup.
- Explicit camera interaction.
- Deliberate user commands.

Virtual objects must not intercept or redefine existing touch gestures.

Pip remains a companion rather than becoming a game controlled by the user.

### 11.2 Environmental interruption

Interesting physical stimuli may temporarily redirect Pip's attention.

An approaching hand may interrupt firefly pursuit.

A sudden sound may cause Pip to pause ball play and orient toward the environment.

Ordinary persistent background stimuli should not repeatedly interrupt independent activity.

Existing habituation and saliency mechanisms should be reused.

### 11.3 Suspension and resumption

Where practical, preserve sufficient state to resume an interrupted activity.

Example:

1. Pip is tidying pebbles.
2. A person reaches toward Pip.
3. Pip shifts attention toward the hand.
4. Petting begins.
5. Pip responds using its existing tactile behavior.
6. Petting ends.
7. Pip evaluates the environment.
8. Pip resumes tidying the remaining pebbles.

Resumption must remain contextually appropriate.

Pip may abandon an interrupted activity if it has expired, become irrelevant or is no longer compatible with its current state.

Abandonment is not a failure.

Pip must not fabricate completion or celebrate an outcome that did not occur.

### 11.4 Priority and concurrency

Preserve existing arbitration between:

- Immediate physical reflexes.
- Explicit interactions.
- Environmental attention.
- Independent activity.
- Idle animation.

The exact priorities and preemption semantics must be verified against the current checkout.

Avoid competing owners of gaze, facial expressions, audio or activity state.

Late or stale activity outputs must not override a more recent physical interaction.

## 12. Persistence and continuity

Independent activity should support meaningful short-term continuity.

Persist compact state only where it provides observable value.

Potential durable information:

- Recent activity categories.
- Activity frequency summaries.
- Valid resumable pursuit state.
- Existing character preferences.

High-frequency object positions, animation frames and transient physics state should normally remain ephemeral.

Do not persist every simulation update.

Do not introduce persistent activity preference learning in the initial milestone.

The character's existing identity and learned physical preferences must remain intact.

### 12.1 Absence and restart

When Pip is not running, no simulated neglect or unmet need accumulates.

Do not reconstruct fictitious offline activities.

On restart:

- Restore valid compact continuity state where supported.
- Revalidate the environment.
- Safely discard expired transient pursuits.
- Resume ordinary behavior without distress or obligation.

Pip may simply have been resting.

## 13. Repository integration guidance

Codex must begin by inspecting the current checkout, including completed ADR-0 and ADR-1 changes.

The public repository documents an existing activity runtime, native face core, attention mechanisms and asynchronous director.

Relevant integration points include:

| Component | Expected relevance |
|---|---|
| `companion/activity.py` | Pursuit lifecycle and activity state |
| `companion/native/face.cpp` | Procedural expression and gaze |
| Ubuntu Touch `phone-face.cpp` | Display presentation and interaction |
| `perception.py` | Physical observations |
| `environment.py` | Environmental attention and episodes |
| `continuity.py` | Persistent character state |
| `voice.py` and ADR-1 audio components | Audio ownership and playback |
| `replay.py` | Deterministic behavioral validation |
| `test-all.py` | Aggregate regression coverage |

Verify all paths and interfaces against the current checkout.

### 13.1 Existing activity semantics

The reviewed public implementation supports operations for starting, continuing, suspending, resuming, finishing and resting.

It also provides bounded activity persistence and isolated simulation semantics.

Extend these mechanisms where practical.

The existing simulated-work safeguards must not be weakened to implement virtual play.

Introduce an explicitly recognized local activity representation where required.

Virtual activity completion is a real computational outcome within Pip's virtual environment, not evidence that physical or external work was performed.

### 13.2 Model independence

Existing activity direction may involve an asynchronous cognitive director.

The new independent activities must not require that director to generate or approve each activity decision.

No activity introduced under this ADR may automatically invoke:

- Language models.
- Multimodal models.
- Web search.
- External tools.
- Remote services.

Local activity progression must continue when the cognitive director is unavailable, delayed or disabled.

Preserve existing cognitive functionality without making it responsible for basic creature behavior.

### 13.3 Performance

The initial reference device remains the Fairphone 4 running Ubuntu Touch.

Requirements:

- Maintain responsive rendering.
- Preserve immediate touch response.
- Keep simulation workloads bounded.
- Avoid unnecessary rendering and update work during rest.
- Avoid unbounded queues.
- Avoid excessive state writes.
- Preserve existing foreground lifecycle restrictions.
- Gracefully handle unavailable optional capabilities.

Virtual play must not require passive camera or microphone access.

Use actual device measurements to guide performance tuning.

## 14. Privacy and user control

This ADR introduces no new passive data collection permissions.

Existing ADR-0 and ADR-1 privacy controls remain authoritative.

Independent activity must respect:

- Quiet hours.
- Sound preferences.
- Existing sensor permissions.
- Foreground lifecycle rules.
- Existing device resource management.

Provide a reversible local experimental control for the new independent activities.

**Owner clarification — 29 November 2026:** Independent activities default on
following installation, including upgrades from preferences without an activity
setting. The off switch is remembered separately from character learning.
During quiet hours or an explicit Quiet request, pause virtual play and settle
into rest. Muting vocalizations alone still permits silent play.

**Owner follow-up — listening trial:** After accepting the firefly appearance,
the owner requested continued implementation and temporarily suspended the
installed quiet-hours schedule to hear the nonverbal calls. The ordinary Quiet
and mute behavior remains available; the saved schedule can be restored.

Disabling independent activity must safely terminate or suspend the new pursuits without disabling ordinary companion behavior.

Diagnostic activity traces should remain bounded and contain no unnecessary personal or raw sensor information.

## 15. Future activity repertoire

The following are candidate extensions, not initial implementation requirements.

| Family | Candidate activities |
|---|---|
| Pursuit | Feather chasing, catching particles, hide-and-seek |
| Manipulation | Bubble popping, balancing, bouncing |
| Organization | Sorting objects, arranging patterns, clearing clutter |
| Exploration | Investigating unfamiliar objects, following light |
| Expression | Stretching, quiet humming, brief celebratory movement |
| Rest | Daydreaming, settling, napping |
| Social | Peripheral observation, occasional shared attention |

The longer-term objective is a repertoire capable of producing dozens of recognizable yet variable experiences.

Prefer extending existing primitives and object mechanics over independently scripting every possible activity.

Do not introduce content exhaustion as a mechanism for requesting human interaction.

## 16. Implementation sequence

### Phase A — Integration assessment

- Inspect the completed ADR-0 and ADR-1 implementations.
- Identify existing activity ownership and lifecycle mechanisms.
- Identify local versus cognitive decision paths.
- Establish baseline rendering, responsiveness and resource measurements.
- Determine how virtual objects can integrate with the existing renderer.
- Document proposed changes and unresolved limitations.

### Phase B — Firefly vertical slice

- Implement minimal virtual object state.
- Introduce local activity selection and progression.
- Render a moving firefly.
- Integrate existing procedural gaze.
- Implement pursuit and variable catch outcomes.
- Associate successful catches with appropriate expression and optional ADR-1 vocalization.
- Demonstrate interruption and termination.
- Validate with the LLM endpoint unreachable.

This phase should produce a complete, observable independent activity.

Do not postpone the first live demonstration until all subsequent phases are complete.

### Phase C — Shared mechanics and additional activities

- Extract proven reusable mechanics.
- Implement pebble tidying.
- Implement ball play.
- Add contextual activity selection.
- Introduce bounded activity history and repetition controls.
- Support rest and quiet coexistence between pursuits.

### Phase D — Physical and virtual continuity

- Validate transitions between virtual pursuits and physical attention.
- Integrate interruption, suspension and resumption.
- Validate petting, pickup and deliberate conversation.
- Preserve existing attention habituation.
- Validate stale-output rejection and quiet-hour behavior.

### Phase E — Live behavioral refinement

- Deploy to the reference Fairphone.
- Evaluate short and extended periods of ordinary desk coexistence.
- Tune activity frequency, persistence and expressive intensity.
- Measure rendering, responsiveness, resource usage and thermal behavior.
- Identify irritating or overly repetitive behavior.
- Document limitations and recommendations.

Each phase must preserve a functioning companion.

## 17. Acceptance criteria

### 17.1 Functional acceptance

- [x] Pip independently initiates virtual play without human intervention.
- [x] Firefly catching is functional.
- [x] Pebble tidying is functional.
- [x] Ball play is functional.
- [x] Virtual objects possess actual state and respond to Pip's actions.
- [x] Activities demonstrate variable execution and outcomes.
- [x] Success expressions correspond to actual activity outcomes.
- [x] Pip may abandon an unsuccessful or uninteresting pursuit.
- [x] Pip naturally alternates between activity and quiet behavior.
- [x] Activities do not require camera or microphone availability.
- [x] Activities function with the model endpoint unreachable.
- [x] Physical observations can redirect attention.
- [x] Existing touch interactions interrupt virtual pursuits appropriately.
- [x] Valid interrupted pursuits may resume.
- [x] Expired pursuits terminate without fabricated accomplishments.
- [x] Muting vocalizations does not disable activity.
- [x] Independent activity can be disabled safely.

### 17.2 Behavioral acceptance

- [x] Pip appears to be occupied rather than merely playing idle animations.
- [x] Vocalizations possess observable behavioral context.
- [x] Repeated activities exhibit meaningful variation.
- [x] Repetition controls prevent excessive consecutive pursuits.
- [x] Celebratory behavior remains proportional and brief.
- [x] Pip spends substantial time quietly coexisting or resting.
- [x] Pip does not require human acknowledgment of its accomplishments.
- [x] Pip does not increase attention demands when ignored.
- [x] Transitions between virtual and physical attention appear coherent.

Behavioral acceptance reflects the owner's acceptance of the installed milestone
in ordinary use, supported by the documented replay and controlled phone checks.
It is a qualitative acceptance decision, not a quantitative frequency or
long-term behavioral study.

### 17.3 Technical acceptance

- [x] Existing regression tests pass.
- [x] New activity behavior has deterministic replay coverage.
- [x] Activity outcomes are reproducible with controlled inputs and random seeds.
- [x] Interruption and resumption scenarios are covered.
- [x] Global and per-activity repetition limits are tested.
- [x] Quiet-hour and audio priority behavior are tested.
- [x] Simulation resources and state remain bounded.
- [x] Stale activity outputs cannot override newer interactions.
- [x] Character persistence and existing preferences remain intact.
- [ ] Existing camera, voice, touch and haptic functionality remains intact.
- [ ] Rendering and touch responsiveness are compared against baseline.
- [ ] Sustained power, CPU, memory and thermal behavior is measured on-device.

### 17.4 Closeout review — 30 November 2026

The owner accepts the revised idle-activity appearance as charming and confirms
that Pip's chitters and noises are contextually relevant. This closes the current
visual-readability feedback and the behavioral vocal-context criterion above.
The owner will leave Pip running during ordinary work to assess activity/sound
frequency and intrusiveness. That observation is planned, not yet a completed
extended-coexistence result. No additional activity families are needed.

Full closeout remains pending the unchecked acceptance criteria. The remaining
work is ordinary pacing/repetition/rest and ignored-companion review; integrated
physical-attention and camera/voice/touch/haptic regression checks; and sustained
resource/power/thermal measurements plus the remaining touch-baseline comparison.
Existing short frame-pacing samples do not establish those broader measurements.
The owner subsequently requested an enlarged upper-third firefly and a fix for
momentary object disappearance during sound reactions and physical attention.
That object-layer follow-up separates visible objects from gaze/expression
ownership and keeps brief interruptions resumable. Controlled regression evidence
is recorded in the implementation record; owner confirmation of transition
naturalness remains pending, so the behavioral transition criterion stays open.

See the [implementation closeout record](adr-2-implementation.md#closeout-review--30-november-2026)
for evidence boundaries and the current review scope.

### 17.5 Final closeout — 4 December 2026

The owner explicitly approved closing ADR-2 after ordinary desk use, reporting
that Pip is not disruptive, makes contextually relevant noises, and responds well
to both sound and vision. Together with the earlier approval of activity
appearance and the verified object-continuity fix, this accepts the installed
three-activity milestone and closes ADR-2. The 30 November review above is
retained as history; its pending owner-review disposition is superseded here.

The last implementation evidence remains 21 host suites / 286 Python tests,
JavaScript/native checks, 17 deterministic scenarios, portable smoke, ARM64
compilation, and 53 isolated phone feature checks. No new test, device change,
or controlled measurement was performed for this closeout.

The three unchecked technical criteria in §17.3 are retained as nonblocking
engineering follow-ups under this owner-approved closeout:

- Complete the integrated physical camera/voice/touch/haptic regression pass.
- Complete the physical touch-responsiveness baseline comparison; existing
  rendering comparisons establish only their documented short frame-swap scope.
- Measure sustained power, CPU, memory and thermal behavior on-device.

The previously documented intermittent native Qt shutdown fault also remains a
platform cleanup follow-up. These items are not represented as passed, and the
owner's comfort report does not substitute for their measurements. No additional
activity families or Android-port work are required by this closeout.

The [final implementation record](adr-2-implementation.md#final-closeout--4-december-2026)
preserves this acceptance and the evidence boundaries.

## 18. Evaluation methodology

Automated tests establish correctness.

Human observation establishes companionship quality.

### 18.1 Comparative conditions

Evaluate the following configurations where practical:

| Condition | Behavior |
|---|---|
| Baseline | Pip with ADR-0 and ADR-1, without new virtual activities |
| Silent activity | Independent activities with vocalizations disabled |
| Expressive activity | Independent activities with contextual vocalizations |
| Full coexistence | Independent activities integrated with physical environmental attention |

Disable model availability during these comparisons.

### 18.2 Suggested observation periods

Conduct progressively longer observations:

- A short session to inspect individual activities.
- Approximately thirty minutes of ordinary coexistence.
- One to two hours of desk use.
- Multiple ordinary sessions across several days.

These are suggested evaluation periods, not mandatory academic experimental durations.

Do not require continuous human observation.

### 18.3 Qualitative evaluation questions

- Does Pip appear to have something of its own to do?
- Are its accomplishments understandable?
- Are its celebrations endearing or excessive?
- Does sound enhance the activity?
- Do repeated activities remain interesting?
- Does Pip interrupt the human unnecessarily?
- Does Pip appear comfortable being ignored?
- Does it naturally return to its previous activity after interaction?
- Does it appear aware of the physical environment while playing?
- Is it enjoyable to discover what Pip is doing after looking away?
- Would the human prefer Pip to remain present during ordinary work?

### 18.4 Diagnostic measurements

Collect bounded development metrics such as:

- Activity starts and completions.
- Activity duration.
- Abandonment frequency.
- Consecutive repetition.
- Time spent resting or quietly observing.
- Ambient vocalization frequency.
- Interruption and resumption outcomes.
- Stale or rejected expression requests.
- Rendering and resource costs.

These metrics are diagnostic tools, not optimization targets for maximizing user engagement.

A configuration with fewer activities and vocalizations may be preferable.

## 19. Non-goals

This ADR does not authorize:

- A general-purpose virtual world engine.
- A conventional game interface.
- Human-controlled minigames.
- Scoring or achievements.
- Currency or collectible economies.
- Hunger, loneliness or happiness meters.
- User maintenance obligations.
- Artificial suffering or neglect mechanics.
- Procedural generation of new activities by an LLM.
- Autonomous web browsing or research.
- Expanded assistant functionality.
- Real-time sound synthesis.
- Additional passive surveillance capabilities.
- Persistent personality learning from activity selection.
- Complex simulated consciousness.
- New hardware or motorized embodiments.
- Replacement of the existing behavior architecture.

These exclusions preserve the scope of the initial milestone.

## 20. Alternatives considered

### Random idle animations

Simple to implement but lack meaningful causality, continuity and outcomes.

**Decision:** Retain existing idle animation where useful, but establish genuine stateful activity as a separate behavioral capability.

### Dozens of individually scripted activities

Provides immediate variety but creates a substantial authoring and maintenance burden.

**Decision:** Establish three compelling activities and reusable mechanics before expanding the repertoire.

### LLM-directed autonomous pursuits

May provide rich conceptual goals but introduces inference latency, resource consumption and external dependencies.

**Decision:** Reject as a prerequisite for independent creature behavior.

### Tamagotchi-style needs management

Can promote frequent interaction but imposes obligations and risks guilt-based engagement.

**Decision:** Reject. Pip must satisfy its own ordinary behavioral motivations.

### Full game or physics engine

Could provide extensive virtual interactions but introduces unnecessary scope and complexity.

**Decision:** Begin with a minimal bounded object simulation.

### Continuous independent activity

Creates an immediately noticeable demonstration but may become distracting or irritating during prolonged coexistence.

**Decision:** Favor quiet periods punctuated by meaningful activity.

## 21. Research foundations

### Animal play

Burghardt, G. M. (2005). *The Genesis of Animal Play: Testing the Limits.*

Provides an ethological framework for understanding play as voluntary, intrinsically motivated and repeated without rigid stereotypy.

### User-centered idle behavior

*Toward Designing User-centered Idle Behaviors for Social Robots in the Home* (2020).

https://www-prod.media.mit.edu/publications/toward-designing-user-centered-idle-behaviors-for-social-robots-in-the-home/

Provides relevant guidance concerning the potential intrusiveness of autonomous movement and proactive robot behavior in domestic settings.

### Movement as social expression

Hoffman, G. and Ju, W. (2014). *Designing Robots with Movement in Mind.*

https://doi.org/10.5898/JHRI.3.1.HOFFMAN

Supports considering movement and expressive behavior as meaningful components of robotic interaction.

### Pet-like social presence

*In Good Company? Perception of Movement Synchrony of a Non-Anthropomorphic Robot* (2015).

https://doi.org/10.1371/journal.pone.0127747

Provides relevant research concerning non-anthropomorphic robots and social presence outside narrowly task-oriented interaction.

### Commercial inspiration

Anki Vector's independent cube play provides an experiential design reference for object-directed attention, manipulation and expressive accomplishment.

Do not copy proprietary assets or assume access to Vector's internal behavioral implementation.

### Research limitations

The specific virtual activities, selection policies and pacing proposed here are creative engineering hypotheses.

The cited research provides design motivation but does not establish that these particular activities will sustain long-term engagement with Pip.

Physical prototype evaluation remains necessary.

## 22. Instructions to Codex GPT-6.1 Sol

Treat this ADR as a governing design decision and implementation handoff.

Complete the following before substantive implementation:

1. Verify that ADR-1 is complete or identify remaining integration blockers.
2. Inspect existing activity, attention, rendering and audio ownership.
3. Map the requirements of this ADR to existing components.
4. Identify the smallest viable firefly vertical slice.
5. Preserve the production character state.
6. Establish the validation approach.

Prefer extending existing functionality over creating parallel subsystems.

The existing documented validation entry points include:

- `python3 companion/test-all.py`
- `python3 companion/replay.py all --output /tmp/pip-replays.json`
- `python3 companion/visual_replay.py all --compare --output /tmp/pip-policy-comparison.json`
- `python3 companion/fairphone/check-runtime.py`

Verify these commands against the current checkout.

Use isolated test profiles for automated and destructive testing.

Do not represent host or simulated measurements as verified physical-device behavior.

At each implementation phase, report:

1. Existing components reused.
2. Architectural decisions.
3. Files changed.
4. Implemented behavior.
5. Tests executed and results.
6. Physical-device observations, where available.
7. Performance measurements.
8. Known limitations and regressions.
9. Outstanding acceptance criteria.
10. Recommended next incremental step.

Do not pursue additional activities merely to increase the size of the repertoire before validating the initial three.

## 23. Governing principle

Pip's virtual environment exists to support its own independent behavioral life.

Its physical awareness exists to support natural coexistence with the human and the surrounding world.

Neither should completely dominate the other.

Pip should be capable of curiosity without instruction, play without participation, satisfaction without acknowledgment and rest without neglect.

The success of this ADR is not measured by the number of virtual objects, activities, vocalizations or interactions implemented.

It is measured by whether Pip becomes a more compelling creature to share a space with.

**Pip has a little world of its own, and we have the privilege of occasionally sharing it.**

---

*End of ADR-2.*
