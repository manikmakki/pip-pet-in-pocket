# ADR-0 — Perceptive Companionship and Nonverbal Communication

**Project:** Pip — Pet in Pocket  
**Date:** 2026-11-28  
**Status:** Accepted; current-build hands-on acceptance complete (2026-11-29); technical measurement closeout pending  
**Classification:** Foundational Architecture Decision  
**Implementation agent:** Codex GPT-6.1 Sol  
**Repository:** https://github.com/manikmakki/pip-pet-in-pocket

---

## 1. Foundational vision

Pip is a robotic companion that happens to possess the ability to converse and reason, rather than a conversational intelligence that happens to possess a face.

The creature is the default experience. The assistant is one of its abilities.

Pip should possess an observable awareness of its surroundings, engage in contextually appropriate nonverbal communication, and convey a sense of independent existence between explicit human interactions.

The primary evaluation criterion governing this and subsequent architectural decisions is:

**Would Pip still be enjoyable to have nearby if it couldn't answer a single question?**

Perceived aliveness, contextual awareness, comfortable coexistence and individual personality take precedence over conventional assistant functionality.

## 2. Context and motivation

Pip has progressed beyond its initial proof of concept and currently operates on a Fairphone 4 running Ubuntu Touch.

Existing functionality includes:

- Procedural facial animation, gaze and blinking.
- Physical touch, petting, tapping and holding interactions.
- Breathing purr and haptic feedback.
- Motion and ambient light perception.
- Persistent identity and learned touch preferences.
- Attention management and habituation.
- Asynchronous behavior direction.
- Resumable activities.
- Voice and multimodal conversation.
- Model-independent local fallback behavior.

The next developmental milestone is not greater conversational intelligence. It is the ability to observe, acknowledge and respond naturally to the physical world.

Historical robotic companions such as Furby, AIBO, Pleo, Kismet and Anki Vector demonstrate that meaningful social behavior does not require sophisticated language processing.

Pip should build upon this lineage while retaining its existing cognitive capabilities.

## 3. Architectural decision

Pip shall support three complementary layers of operation.

### 3.1 Reflexive layer

Responsible for immediate, inexpensive, sensor-driven responses.

Examples:

- Orienting toward movement.
- Blinking.
- Startling.
- Responding to touch.
- Tilting the head.
- Following a moving visual target.
- Reacting to changes in physical orientation.

Reflexive behavior must not require an LLM or network connection.

### 3.2 Behavioral layer

Responsible for contextual attention, independent activity and expressive behavior.

Examples:

- Selecting interesting environmental stimuli.
- Habituation.
- Social gaze and gaze aversion.
- Anticipating physical interaction.
- Curiosity.
- Disengagement.
- Resting.
- Coordinating nonverbal responses.
- Resuming interrupted activities.

This layer should primarily use lightweight deterministic, probabilistic or utility-based behavior selection.

### 3.3 Cognitive layer

Responsible for higher-order capabilities when appropriate.

Examples:

- Language.
- Semantic visual understanding.
- Reasoning.
- Tool usage.
- Reflection.
- Selective memory formation.

Cognitive processing must not block or unnecessarily replace reflexive and behavioral operation.

Passive sensor observations may and should inform LLM context when a specific conversation or cognitive task calls for them. The interactions and behaviors in this milestone must remain functional without an LLM; their independence does not prohibit contextual use by the cognitive layer.

These are conceptual responsibilities, not a requirement to create three new processes or rewrite existing subsystems.

## 4. Core design principles

### 4.1 Awareness is independent of attention

Pip may perceive an environmental stimulus without visibly attending to it.

Detecting a human face must not automatically result in continuous visual fixation.

Perception establishes what is present. Attention determines what is currently interesting. Expression communicates selected aspects of that attention.

These responsibilities must remain logically distinct.

### 4.2 Being noticed rather than monitored

Pip should acknowledge human presence naturally and unobtrusively.

Desired behaviors include:

- Briefly noticing someone entering its field of view.
- Occasionally observing a nearby person.
- Reciprocating apparent human attention.
- Breaking eye contact naturally.
- Furtively glancing back.
- Returning to independent activities.

Continuous staring, excessive responsiveness and repeated attempts to solicit attention are undesirable.

Pip should be comfortable sharing a space with someone who is not interacting with it.

### 4.3 Anticipation precedes interaction

Pip should perceive events leading up to an interaction rather than merely respond once the interaction has begun.

A particularly important example is an approaching human hand.

Pip may:

1. Notice a hand entering its visual field.
2. Shift its attention from the environment or a human face toward the hand.
3. Follow the hand as it approaches.
4. Exhibit a subtle anticipatory expression.
5. Transition into the appropriate existing physical interaction once contact occurs.
6. Reacquire the person or observe the retreating hand afterward.
7. Return to its preceding activity when appropriate.

An approaching hand does not establish intent. Physical contact, motion and existing gesture handling remain authoritative for determining whether petting, holding, pickup or voice interaction occurs.

An approaching hand that retreats without making contact must not produce a fictitious interaction.

### 4.4 Perception is continuous across modalities

Visual, tactile, acoustic and motion perception should contribute to a coherent experience.

A hand becoming too close for the camera to observe should not necessarily interrupt an interaction already developing.

Existing touch and motion sensing can provide continuity when visual tracking becomes unreliable or unavailable.

### 4.5 Habituation is essential

Repeated or persistent stimuli should generally become less interesting over time.

Examples:

- A person sitting nearby becomes an expected part of the environment.
- Repeated keyboard sounds gradually become uninteresting.
- A sudden movement may renew interest in an otherwise familiar stimulus.
- A stationary object does not require continuous examination.

Habituation must not be confused with loss of perception.

### 4.6 Expression is communication

Nonverbal expressions are not merely decorative animations.

Gaze, blinking, facial asymmetry, head tilts, haptics and eventual nonverbal vocalizations should communicate aspects of Pip's current attention and behavioral state.

Context and timing are more important than animation complexity.

### 4.7 Companionship without obligation

Pip must never employ:

- Simulated suffering caused by absence.
- Neglect penalties.
- Guilt-inducing behavior.
- Escalating attention demands.
- Artificial dependency mechanisms.

Resting, disengagement and independent activity are desirable behaviors.

## 5. Initial development milestone: The Perceptive Pet

The initial implementation shall prioritize inexpensive local visual perception, contextual attention and nonverbal responsiveness.

### 5.1 Passive front-camera perception

Introduce opt-in foreground perception using the front-facing camera.

The initial reference setup is the Fairphone 4 in a cradle in portrait orientation. Optimize visual attention, coordinate mapping and controls for that placement. Reactive UI layout for device rotation is deferred.

Initial perceptual capabilities:

- Anonymous human face detection.
- Anonymous hand detection.
- Visual target position.
- Visual target movement.
- Temporary target tracking.
- Approximate changes in target proximity where reliable.

Face detection must not be confused with facial recognition or identity determination.

Hand detection must not require comprehensive gesture recognition.

Semantic object recognition may be considered subsequently but is not required for the initial milestone.

### 5.2 Visual target tracking

Perceptual observations should provide sufficient information for behavioral attention selection.

Potential observation attributes include:

| Attribute | Purpose |
|---|---|
| Target type | Face, hand or other supported stimulus |
| Temporary track ID | Associate observations across frames |
| Position | Direct procedural gaze |
| Bounding region | Estimate apparent size and proximity changes |
| Movement | Identify novel or approaching stimuli |
| Confidence | Represent perceptual uncertainty |
| Timestamp | Detect stale observations |
| Availability | Distinguish absence from sensor failure |

These attributes describe an intended observation contract, not a prescribed implementation schema.

Extend existing perception contracts wherever practical.

Temporary tracking identifiers must not become durable biometric identities.

Tracking should tolerate brief occlusion, reject stale observations and avoid erratic gaze changes caused by detection noise.

Camera coordinates must be mapped correctly to the face renderer, accounting for orientation, preview mirroring and device placement.

### 5.3 Contextual gaze

Pip shall use visual observations to inform its existing procedural gaze system.

Required behavioral capabilities:

- Orienting toward newly detected targets.
- Following interesting moving targets.
- Maintaining attention briefly.
- Breaking fixation.
- Looking elsewhere.
- Reacquiring a previous target.
- Habituating to persistent stimuli.
- Returning to independent behavior.

Where multiple targets are present, attention should consider novelty, movement, proximity, current activity and existing social context.

Do not implement continuous nearest-target tracking as the default behavior.

### 5.4 Apparent mutual attention

Investigate lightweight estimation of whether a human is oriented toward Pip.

Head orientation or inexpensive facial landmarks may provide sufficient approximations.

Exact eye tracking is not required.

Pip should be capable of expressing apparent mutual awareness through:

- Brief reciprocal gaze.
- Relaxed blinking.
- Gaze aversion.
- Furtive return glances.
- Subtle changes in expression.

If attention cannot be estimated reliably, fall back to anonymous presence and position rather than inventing mutual eye contact.

### 5.5 Anticipatory hand interaction

Hand tracking is a core requirement of the initial visual milestone.

For the current build, a detected hand holds attention continuously while it is
detected, until a deliberate interaction (tap, petting, hold-to-talk or another
screen control) ends that reach. Do not insert timed gaze aversion, return-glance
sequences, ambient expressions or sound reactions into active hand following.
This is an exception to habituation of a stationary hand during that episode;
social attention and habituation still apply to faces and other ambient stimuli.

Keep the original responsive eye-animation speed. Calmness should come from fewer
competing changes of attention. A fresh observation losing the hand ends following;
sensor failure/staleness also releases it. Contact ends the current reach, which
rearms after the hand withdraws from detection. Do not fabricate contact or treat
any merely visible hand as a physical interaction.

Priority scenarios:

**Approaching hand:** Pip notices and follows a hand reaching toward it.

**Petting:** Visual anticipation transitions into existing petting behavior.

**Hold to talk:** Visual attention precedes the existing deliberate voice activation gesture.

**Pickup:** Hand approach transitions into existing motion-driven behavior.

**Interrupted reach:** Pip briefly observes a retreating hand without fabricating contact.

**Face-to-hand-to-face:** Pip naturally shifts attention between a person and their hand.

**Visual occlusion:** Existing touch and motion perception preserve interaction continuity while vision is temporarily obstructed.

Visual anticipation must not activate microphones for conversation, generate model requests or trigger other consequential actions independently of their existing controls.

### 5.6 Procedural head tilts

Introduce or extend an expressive head-tilt primitive.

On the current stationary hardware, head tilt may be represented through rotation and asymmetry of the rendered eyes.

Potential contexts:

- Curiosity.
- Ambiguous movement.
- Approaching hands.
- Apparent mutual attention.
- Unexpected acoustic events.

The primitive should support smooth transitions, varying magnitude and coordination with existing facial expressions.

Avoid introducing a separate animation system when the current face core can be extended.

### 5.7 Acoustic awareness

Following the initial visual vertical slice, investigate inexpensive acoustic onset and novelty detection.

Pip should eventually be able to acknowledge unexpected sounds without requiring speech recognition.

Examples:

- Briefly widening its eyes.
- Pausing an activity.
- Tilting its head.
- Expressing curiosity.
- Habituating to repeated background sounds.

Passive acoustic perception requires separate user authorization and must respect existing microphone ownership.

Sound direction must not be inferred unless supported by validated hardware and localization capabilities.

Pip should not repeatedly react to its own speech, sounds or haptics.

## 6. Preliminary ethogram

The following catalogue describes observable behaviors and their intended contexts.

It is a living design resource, not a mandatory set of discrete software states.

| Behavior | Apparent meaning | Context |
|---|---|---|
| Orienting glance | I noticed something | Novel stimulus |
| Visual pursuit | That's interesting | Moving target |
| Reciprocal gaze | I see you | Apparent human attention |
| Gaze aversion | Comfortable disengagement | Sustained social attention |
| Furtive glance | Are you still there? | Recent mutual attention |
| Head tilt | What's that? | Novel or ambiguous stimulus |
| Asymmetric squint | Investigation | Uncertain stimulus |
| Anticipatory tracking | Something is approaching | Incoming hand |
| Startle | That was unexpected | Sudden sensory change |
| Contented response | This is pleasant | Positive physical interaction |
| Reacquisition | There you are | Target returns |
| Habituation | That's ordinary | Repeated stimulus |
| Disengagement | I'm occupied elsewhere | Declining interest |
| Resting | I'm comfortable here | Low environmental stimulation |

Behaviors should be interruptible, composable and contextually selected.

Do not implement the ethogram as a collection of rigid, repeatedly played animation sequences.

## 7. Example behavioral scenarios

### Scenario A — Shared workspace

A person sits in front of Pip while working.

Pip notices their arrival and briefly observes them. Their continued presence becomes familiar, and Pip resumes its independent behavior.

Occasional movement renews curiosity, but Pip does not continually stare at the person.

The interaction requires no speech or model inference.

### Scenario B — Being caught looking

Pip briefly observes a nearby person.

The person turns toward Pip.

Pip reciprocates their apparent attention, blinks, looks away and possibly glances back before disengaging.

The precise sequence varies according to subsequent observations and behavioral state.

### Scenario C — Approaching hand

A person reaches toward Pip.

Pip shifts its attention toward the approaching hand and visually follows it.

As the hand approaches the display, the camera loses a reliable view.

Physical touch occurs, and Pip transitions smoothly into its established petting response.

When the hand retreats, Pip may briefly follow it before resuming its activity.

### Scenario D — Aborted interaction

A person reaches toward Pip but withdraws their hand without making contact.

Pip may briefly follow the retreating hand.

No touch interaction is recorded. No voice session is opened. No frustration or attention demand is generated.

### Scenario E — Unexpected sound

An unfamiliar sound occurs while Pip is resting.

Pip briefly becomes alert, tilts its rendered head and appears to listen.

When no further interesting event occurs, Pip relaxes again.

Repeated occurrences of an ordinary sound become less interesting.

## 8. Technical constraints and integration

Codex must inspect the current repository before implementing changes.

The existing architecture is the integration baseline.

Relevant components documented at the time of this ADR include:

| Component | Existing responsibility |
|---|---|
| `native/face.cpp` | Procedural face, gaze and expression |
| `phone-face.cpp` | Ubuntu Touch presentation and device integration |
| `perception.py` | Environmental observations |
| `environment.py` | Environmental episodes |
| `continuity.py` | Persistent identity and experience |
| `activity.py` | Independent and resumable activities |
| `voice.py` | Interactive audio and camera sessions |
| `phone-app.py` | Runtime process supervision |
| `replay.py` | Repeatable behavioral simulation |
| `test-all.py` | Host regression testing |

File locations, interfaces and responsibilities must be verified against the actual checkout.

### Integration requirements

- Extend existing perception and attention systems.
- Preserve established character identity and learned preferences.
- Preserve immediate physical interaction responsiveness.
- Preserve existing asynchronous cognition and cancellation semantics.
- Preserve activity suspension and resumption behavior.
- Maintain explicit ownership of cameras and microphones.
- Avoid unbounded queues and obsolete perception results.
- Keep expensive processing off the rendering path.
- Gracefully degrade when optional capabilities are unavailable.

Explicit physical interaction and deliberate user commands retain precedence over ambient behavior.

Passive camera perception must yield to explicit camera sessions where required by hardware or existing ownership rules.

### Computer vision implementation

Use lightweight, locally executable computer vision appropriate to the target hardware.

The exact detector, tracking algorithm, inference runtime, frame resolution and sampling frequency are delegated to Codex following repository and device inspection.

Evaluate candidates based on:

- Detection reliability.
- ARM64 compatibility.
- CPU and memory requirements.
- Thermal behavior.
- Power consumption.
- Dependency and model licensing.
- Integration complexity.
- Responsiveness.

Do not assume hardware acceleration is available without demonstrating it.

Full multimodal LLM inference is not an acceptable implementation of passive perception.

### Hardware abstraction

The Fairphone 4 is the initial reference platform, not a permanent architectural dependency.

Shared behavioral logic should consume normalized observations rather than depend directly on a particular camera API, device model or operating system.

Discover and expose actual available capabilities.

Avoid building speculative hardware abstraction frameworks beyond what the implementation requires.

## 9. Privacy and user control

Passive perception must be transparent and explicitly authorized. Passive detection and the specified reflexive and behavioral responses must run locally, independently of LLM availability.

Requirements:

- Passive camera perception is disabled until enabled by the user.
- Passive-perception opt-in choices persist across app launches in local settings. Once enabled, passive vision resumes on subsequent app launches and returns to the foreground, subject to sensor availability and explicit camera-session ownership.
- Camera activity is clearly indicated.
- Passive acoustic perception has its own explicit control.
- Raw passive camera frames are not retained.
- Raw passive microphone recordings are not retained.
- Passive sensor observations, including existing light/motion context and new visual observations, may and should be included in LLM context when specifically called for by a conversation or cognitive task. Routine passive interaction and attention do not require model requests.
- No facial recognition or biometric identity database.
- No persistent tracking of individual people.
- No automatic autobiographical memories derived from passive recordings.
- Disabling perception releases relevant sensor resources and invalidates stale observations.
- Foreground loss stops passive capture under the current application lifecycle.
- Debugging must not silently weaken these privacy guarantees.

Explicit user-initiated camera and voice conversations retain their separately established privacy and transport boundaries.

### Settings access

- Provide a shared settings menu for passive-perception opt-in, existing purr configuration and future settings.
- Keep the settings gear hidden while Pip is not being interacted with.
- A simple touch on the screen reveals the gear in the bottom-right corner of the portrait display, while preserving the existing face-touch response.
- Selecting the gear opens a settings overlay over Pip's face, following the existing web-search thought-bubble presentation approach.
- Hide the gear again after inactivity; exact timing is an implementation and usability-tuning decision.
- Persist user settings separately from character identity and learned preferences.
- The camera activity indicator remains visible while passive capture is active, independently of the settings gear's visibility.

## 10. Implementation sequence

Implement incremental, demonstrable vertical slices.

### Phase A — Repository and platform assessment

- Inspect current architecture, tests and replay scenarios.
- Identify existing anonymous-presence support.
- Establish camera acquisition and ownership constraints.
- Evaluate lightweight face and hand detection candidates.
- Measure baseline presentation, touch responsiveness and resource consumption.
- Document integration decisions and unresolved limitations.

### Phase B — Anonymous visual presence

- Introduce the touch-revealed settings gear and face overlay, including existing purr controls and persistent passive-vision opt-in.
- Establish opt-in passive front-camera acquisition.
- Implement anonymous face detection and temporary target tracking.
- Feed observations into existing perception mechanisms.
- Demonstrate procedural gaze toward a detected target.
- Validate lifecycle, resource ownership and failure recovery.

### Phase C — Social attention

- Introduce contextual fixation, disengagement and reacquisition.
- Extend existing habituation mechanisms to visual stimuli.
- Demonstrate natural glances and gaze aversion.
- Investigate inexpensive apparent human-attention estimation.
- Compare contextual behavior against continuous tracking.

### Phase D — Anticipatory physical interaction

- Introduce anonymous hand detection and tracking.
- Implement face-to-hand attention transitions.
- Demonstrate tracking an approaching hand.
- Integrate visual anticipation with existing touch and motion behaviors.
- Validate interrupted reaches and camera occlusion.

### Phase E — Expanded nonverbal expression

- Refine procedural head tilts and asymmetric expressions.
- Coordinate gaze, blinking and existing haptic behavior.
- Investigate separately authorized acoustic novelty detection.
- Introduce bounded acoustic orienting behavior if feasible.

### Phase F — Behavioral refinement

- Tune dwell times, attention priorities and habituation.
- Evaluate naturalness and unobtrusiveness.
- Measure sustained resource consumption.
- Identify behaviors worth extending in subsequent ADRs.

Each phase must preserve a functioning companion.

Do not defer all meaningful behavior until the completion of the entire milestone.

## 11. Acceptance criteria

The user accepted the current portrait-cradle build on **29 November 2026**:
Pip reacts appropriately to hands and faces, and transitions from following to
petting, thinking and talking feel good. This closes hands-on behavior tuning
for ADR-0. Checked items below combine automated/device evidence with that
hands-on review; remaining measurements and physical coverage are recorded in
the [implementation record](adr-0-implementation.md#8-hands-on-acceptance-and-remaining-follow-ups).

### Functional acceptance

- [x] Pip detects and acknowledges a nearby human without invoking an LLM.
- [x] Pip visually follows an interesting moving face.
- [x] Pip disengages instead of continuously staring.
- [x] Persistent human presence becomes less attention-demanding.
- [x] Pip can reacquire a previously observed target.
- [x] Pip demonstrates contextually appropriate return glances.
- [x] Pip detects and follows an approaching hand.
- [x] Visual anticipation transitions into existing petting behavior.
- [ ] Visual anticipation transitions into existing pickup or deliberate hold interactions where applicable.
- [x] Interrupted reaches do not fabricate physical interaction.
- [x] Brief camera occlusion does not produce erratic behavior.
- [x] Sensor failure does not prevent ordinary companion operation.
- [x] Existing identity, preferences and activities remain intact.
- [x] Existing conversation, camera and physical interactions continue working.
- [x] Passive perception can be disabled immediately.
- [x] Passive-vision opt-in survives app relaunch and resumes capture only while foreground and camera ownership permit it.
- [x] A simple screen touch reveals the bottom-right settings gear; it hides again after inactivity.
- [x] The settings overlay exposes passive-perception controls alongside purr configuration.
- [x] Visual attention and settings controls work with Pip in its portrait cradle setup.

Habituation, reacquisition, return-glance bounds, interrupted reaches and brief
occlusion have deterministic policy/replay coverage. Separate physical pickup
or hold validation and broader detection conditions remain coverage follow-ups;
the user's sign-off does not claim those trials were performed.

### Technical acceptance

- [x] Reflexive and behavioral perception operates with the model endpoint unreachable.
- [x] Existing regression tests pass.
- [x] New perception and attention scenarios have repeatable replay coverage.
- [x] Stale observations are rejected.
- [x] Camera and microphone ownership conflicts are handled.
- [x] No unauthorized passive sensor data is persisted or transmitted.
- [x] Specifically requested LLM context can include passive observations without making the specified local interactions depend on the model.
- [ ] Face animation and touch responsiveness remain acceptably close to measured baseline.
- [ ] Sustained CPU, memory, thermal and power behavior is measured on the Fairphone.
- [x] Performance limitations and unsupported capabilities are documented.

The two unchecked technical criteria retain their measurement limits: frame
pacing, ordinary-use touch counters and ten-minute CPU/memory/thermal samples
are available, but paired touch-response and sustained unplugged power/thermal
comparisons remain outstanding.

### Experiential acceptance

The companion should demonstrate:

- Awareness without surveillance-like behavior.
- Curiosity without persistent interruption.
- Affection without obligation.
- Responsiveness without constant stimulation.
- Natural transitions between visual and physical interaction.
- Apparent independent existence.

Human observation is necessary for evaluating these qualities. Passing automated
tests alone is insufficient. The user's 29 November sign-off accepts current
hand/face behavior and interaction continuity; comfort and enjoyment over longer
everyday use remain longitudinal follow-ups.

## 12. Evaluation methodology

Compare the following behavioral conditions on the existing physical prototype:

| Condition | Description |
|---|---|
| Baseline | Existing Pip without passive vision |
| Reactive | Brief acknowledgment of newly detected faces |
| Tracking | Continuous visual target following |
| Social | Contextual attention, habituation and disengagement |
| Anticipatory | Social attention with hand tracking and physical interaction continuity |

Disable language model availability during these comparisons.

Observe Pip during ordinary desk work and deliberate physical interaction.

Evaluation questions:

- Does Pip appear aware of nearby people?
- Does its gaze appear intentional?
- Does it feel like a creature or a tracking interface?
- Does it appear comfortable when ignored?
- Does its presence feel enjoyable or distracting?
- Does watching an approaching hand improve perceived awareness?
- Do transitions between perception and touch feel coherent?
- Does the experience remain enjoyable after the initial novelty diminishes?

This is an exploratory evaluation framework, not a validated academic experimental protocol.

Avoid using interaction frequency or time spent actively engaging with Pip as primary success metrics.

## 13. Non-goals

This ADR does not authorize:

- A general-purpose assistant expansion.
- Continuous multimodal model inference.
- Facial recognition.
- Biometric identity storage.
- Comprehensive gesture recognition.
- Human emotion classification.
- Unrestricted passive recording.
- Autonomous background or locked-screen monitoring.
- Motorized hardware development.
- Replacement of the existing behavior architecture.
- Artificial needs or neglect mechanics.
- Complicated simulated consciousness systems.

Persistent developmental learning and procedural nonverbal vocalization systems may receive separate ADRs.

## 14. Alternatives considered

### Continuous face tracking

Simple to demonstrate but risks creating an unnatural fixation behavior.

**Decision:** Reject as the default behavioral policy. Retain as an experimental comparison condition.

### Continuous multimodal inference

Provides richer semantic understanding but introduces unnecessary latency, energy consumption, external dependencies and privacy concerns.

**Decision:** Reject for routine passive perception.

### Fixed animation sequences

Easy to author but unable to respond naturally to changing circumstances or interrupted interactions.

**Decision:** Prefer composable, procedural and interruptible behavior.

### Human-centric conversational personality

Encourages expectations of linguistic intelligence and continuous verbal responsiveness.

**Decision:** Prefer animal-inspired companionship with optional cognitive abilities.

### Comprehensive architectural rewrite

Could provide cleaner theoretical separation but risks discarding working behavioral foundations and delaying meaningful demonstrations.

**Decision:** Extend the existing implementation incrementally.

## 15. Research foundations

The following research informs the decision.

### Ethorobotics

Miklósi and Gácsi (2012). *On the Utilization of Social Animals as a Model for Social Robotics.*

https://doi.org/10.3389/fpsyg.2012.00075

Supports considering animal-inspired social behavior as an alternative to reproducing human intelligence and communication.

### Context-dependent attention

Breazeal and Scassellati (1999). *A Context-Dependent Attention System for a Social Robot.*

https://www.media.mit.edu/publications/a-context-dependent-attention-system-for-a-social-robot-2/

Provides precedent for integrating perceptual saliency, habituation and internal behavioral context.

### Social gaze

Mishra et al. (2023). *Does a Robot's Gaze Aversion Affect Human Gaze Aversion?*

https://doi.org/10.3389/frobt.2023.1127626

Supports investigating gaze aversion rather than assuming continuous eye contact is socially desirable.

### Visual attention during physical interaction

Faibish et al. (2022). *Human Preferences for Robot Eye Gaze in Human-to-Robot Handovers.*

https://doi.org/10.1007/s12369-021-00836-z

Provides relevant precedent for coordinating robotic gaze across reaching, physical transfer and retreat.

### Research limitations

These studies concern different robots, populations and interaction contexts.

Their findings provide design guidance, not proof that the proposed behaviors will produce equivalent results in Pip.

The application of these findings to an autonomous smartphone-based companion remains an experimental hypothesis requiring evaluation.

## 16. Instructions to Codex GPT-6.1 Sol

Treat this ADR as a governing design decision and implementation brief.

Begin by inspecting the current checkout and mapping the requirements to existing components.

Do not assume that every conceptual responsibility described here requires a new class, service, process or dependency.

Prefer extending existing systems over replacing them.

Exercise engineering judgment when selecting implementation details. Document decisions that materially affect privacy, performance, compatibility or future portability.

Use the existing host test and replay infrastructure wherever practical, including the documented entry points:

- `python3 companion/test-all.py`
- `python3 companion/replay.py all --output /tmp/pip-replays.json`
- `python3 companion/fairphone/check-runtime.py`

Verify these commands against the current checkout.

Perform physical device testing where available. Use isolated test profiles and preserve the user's production character state.

Distinguish simulated results, host measurements and verified physical device observations.

At the completion of each implementation phase, report:

1. Existing functionality reused.
2. Architectural and implementation decisions.
3. Files changed.
4. Tests added and executed.
5. Measured results.
6. Observed behavioral characteristics.
7. Regressions or limitations.
8. Outstanding acceptance criteria.
9. Recommended next incremental step.

Do not represent untested capabilities as functional.

Do not pursue additional assistant features under the scope of this ADR.

## 17. Governing principle for subsequent ADRs

Subsequent architectural decisions must preserve Pip's capacity for autonomous, model-independent companionship.

Perception should support behavior. Behavior should support expression. Cognition should enhance the creature rather than become a prerequisite for its existence.

The purpose of this architecture is not to maximize the number of things Pip can do.

It is to make Pip a creature worth sharing a space with.

**Pip should not merely respond to the world. Pip should appear to inhabit it.**

---

*End of ADR-0.*
