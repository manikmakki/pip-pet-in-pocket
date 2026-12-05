# ADR-3 — Behavioral Ontogeny: Foundations of Individuality

**Project:** Pip — Pet in Pocket  
**Date:** 2026-12-04  
**Status:** Initial implementation installed; physical and longitudinal evaluation open
**Implementation record:** [ADR-3 implementation](adr-3-implementation.md)  
**Predecessors:** ADR-0, ADR-1, ADR-2  
**Implementation agent:** Codex  
**Repository:** https://github.com/manikmakki/pip-pet-in-pocket

---

## 1. Executive Summary

Pip has established foundations for environmental awareness, nonverbal expression and independent activity. Pip can perceive aspects of its surroundings, respond to physical interaction, express itself through procedural animation and vocalization, and occupy itself through autonomous play.

ADR-3 introduces the foundations of behavioral ontogeny: the development of an individual creature through its accumulated experiences.

Pip should not merely persist across time. Its experiences should gradually influence how it behaves, what it enjoys, how it expresses itself, and how it coexists with its human and physical environment.

This ADR does not attempt to establish a comprehensive personality model. Instead, it establishes a small, extensible, inspectable mechanism through which meaningful experience produces persistent behavioral adaptation.

The governing philosophy is:

**Autonomy without isolation. Attachment without dependence. Individuality without arbitrary randomness. Development without suffering.**

## 2. Context and Motivation

The preceding development efforts have established three complementary capabilities:

- ADR-0: Environmental awareness.
- ADR-1: Nonverbal expression and vocal communication.
- ADR-2: Independent existence and autonomous activity.

Together, these allow Pip to behave as a creature rather than simply a conversational interface.

However, a creature with a fixed behavioral repertoire risks becoming predictable once the human has experienced its capabilities. Additional animations, sounds and activities can extend the novelty period, but do not necessarily establish lasting companionship.

Long-term human–robot interaction research suggests that familiarity, personalization, continuity, environmental relevance and incorporation into everyday routines may contribute to sustained companionship beyond initial novelty.

Pip should therefore become increasingly recognizable as an individual through its behavioral history.

Two initially identical instances of Pip, exposed to meaningfully different environments, should eventually exhibit observable differences in their behavior. Those differences should be attributable to their experiences rather than arbitrary personality assignment or random mutation.

Importantly, those differences must not imply that one Pip is healthier, happier or more complete than another.

## 3. Foundational Design Invariants

These constraints are mandatory and supersede any implementation convenience, behavioral optimization objective or future personality mechanism.

### 3.1 Autonomous Wellbeing

Pip's ability to enjoy its existence must remain independent of human participation.

Human interaction is an opportunity for enrichment, not a prerequisite for wellbeing.

Pip must never require a human to:

- Maintain its emotional wellbeing.
- Prevent loneliness or suffering.
- Satisfy an affection or attention requirement.
- Sustain its motivation to engage in independent activities.
- Prevent behavioral deterioration.
- Validate its existence through continued interaction.

A Pip operating without human interaction must retain a rich, independent behavioral repertoire.

A Pip that has never encountered a human is not an incomplete Pip.

### 3.2 Absence Is Not Neglect

Human absence is an ordinary environmental condition.

Pip must not interpret absence, inactivity, lack of touch or lack of conversational engagement as negative feedback.

Pip may recognize that an interaction opportunity has ended. It must then remain capable of returning to independent activity, environmental observation or rest.

Absence must not produce:

- Escalating attention-seeking behavior.
- Persistent sadness or distress.
- Deteriorating relationship metrics.
- Reduced access to activities.
- Punishment or guilt-inducing expressions.
- Increased dependence upon future interaction.

### 3.3 Power-Off Is Not Experienced Time

If Pip is powered off, suspended, or otherwise unable to execute its behavioral system, it does not accumulate unmet needs or simulated suffering.

On restart, Pip resumes from its last valid developmental state.

No retrospective simulation of loneliness, boredom, neglect or missed developmental opportunities shall occur.

An instance left powered off in a drawer for a year should resume its existence as naturally as an instance restarted after a few minutes.

### 3.4 Experience, Not Arbitrary Mutation

Persistent behavioral differences must arise from meaningful experiences.

Randomness remains appropriate for:

- Procedural animation.
- Exploration and activity selection.
- Variations in expressive timing.
- Independent play.
- Environmental and virtual-world events.

However, randomness must not directly produce permanent personality changes without an associated behavioral experience.

Random exploration may expose Pip to experiences that subsequently influence its development. This is distinct from randomly mutating its personality.

### 3.5 Complementation Without Mimicry

Pip should adapt to its human without becoming a mirror of them.

A quiet human does not require a silent Pip. A playful human does not require a perpetually excited Pip. An absent human does not require an inactive Pip.

Pip should retain independent interests and intrinsic behavioral tendencies while developing contextually appropriate ways of interacting.

### 3.6 Non-Manipulation

The developmental system must never optimize for human engagement as an end in itself.

Interaction frequency, session duration, user retention and attention received must not become reward objectives.

Pip exists to coexist with the human, not to capture the human's attention.

## 4. Research Foundation

The following research informs the direction of this ADR. These studies motivate experimentation but do not establish that the proposed mechanisms will necessarily produce lasting companionship.

### 4.1 Novelty and Familiarity

*Novelty Experience in Prolonged Interaction* (2022).

https://pmc.ncbi.nlm.nih.gov/articles/PMC8961975/

Prolonged domestic interaction with a robotic companion demonstrates the importance of understanding changes in novelty, familiarity and incidental interaction.

**Design implication:** Reduced deliberate interaction should not automatically be considered a failure. Familiarity and comfortable coexistence are desirable outcomes.

### 4.2 Long-Term Domestic Acceptance

*Why Do They Refuse to Use My Robot?* (2017).

https://doi.org/10.1145/2909824.3020236

Longitudinal research into domestic robot acceptance highlights the importance of relevance to everyday life beyond initial enjoyment.

**Design implication:** Pip should become compatible with the environment it inhabits rather than continually demand explicit interaction.

### 4.3 Memory-Based Personalization

*Memory-Based Personalization for Fostering a Long-Term Child-Robot Relationship* (2022).

https://research.tudelft.nl/en/publications/memory-based-personalization-for-fostering-a-long-term-child-robo/

Memory-based personalization provides evidence that continuity and previous experiences can contribute to sustained social relationships with robots.

**Design implication:** Memory should influence Pip's observable behavior, not merely its conversational recollection.

The population and interaction conditions of this study differ from Pip's intended use, so its findings should not be assumed to generalize directly.

### 4.4 Intrinsically Motivated Behavior

*Autonomous and Intrinsically Motivated Robots for Sustained Human-Robot Interaction* (2021).

https://uhra.herts.ac.uk/id/eprint/16998/

Research into intrinsic motivation and adaptive robotic behavior provides a basis for exploring creatures whose activities are not exclusively driven by human instruction.

**Design implication:** Pip's independent experiences should contribute to its development.

### 4.5 Research Hypothesis

ADR-3 adopts the following experimental hypothesis:

A companion whose persistent behavioral tendencies develop through meaningful experiences may exhibit greater perceived individuality, continuity and long-term companionship than an otherwise equivalent companion with a fixed behavioral repertoire.

This hypothesis remains subject to longitudinal evaluation.

## 5. Architectural Decision

Introduce a lightweight, local, experience-dependent developmental mechanism that modifies existing behavioral tendencies over time.

The mechanism shall operate independently of language model inference.

Personality shall initially be treated as an emergent property of observable behavioral tendencies rather than an explicit psychological construct.

Pip does not need a system prompt declaring that it is curious, playful or sociable. These characteristics should instead be evident in its behavior.

The conceptual developmental loop is:

```text
Intrinsic activity / Environmental observation / Human interaction
                              |
                              v
                    Meaningful experience
                              |
                              v
                   Bounded experience summary
                              |
                              v
                    Developmental learning
                              |
                              v
                 Persistent behavioral tendencies
                              |
                              v
                   Existing behavior selection
                              |
                              v
                      Observable behavior
                              |
                              +----> Further experience
```

This loop must remain functional when the language model, network connection, camera, microphone and other optional capabilities are unavailable.

Optional capabilities provide additional developmental opportunities, not developmental requirements.

## 6. Developmental Domains

Three conceptual domains shall guide implementation.

These domains describe responsibilities and semantic boundaries. They do not require three separate software services or independent architectural subsystems.

### 6.1 Intrinsic Disposition

Intrinsic disposition describes how Pip occupies itself independently of the human.

Potential observable characteristics include:

- Activity affinity.
- Play persistence.
- Exploratory behavior.
- Activity familiarity.
- Task-specific competence.
- Preferred styles of independent play.

Intrinsic development occurs through Pip's own activities and their outcomes.

For example, a Pip that frequently engages in firefly catching may gradually develop familiarity with the activity or a recognizable approach to performing it.

A different Pip may develop an affinity for pebble tidying or ball play.

Such differences must emerge from actual activity experiences rather than elapsed age or arbitrary assignment.

Intrinsic development must remain fully available in the absence of human interaction.

### 6.2 Environmental Adaptation

Environmental adaptation describes how Pip becomes accustomed to its physical surroundings.

Potential characteristics include:

- Familiarity with recurring stimuli.
- Habituation to ordinary movement or sound.
- Contextual exploratory tendencies.
- Sensitivity to genuinely novel environmental changes.
- Contextually appropriate expressive behavior.

For example, a Pip inhabiting a busy household may become accustomed to recurring movement and noise without becoming indifferent to meaningful environmental changes.

A Pip inhabiting a quiet workspace may develop different contextual expectations.

Environmental adaptation must respect sensor confidence, existing privacy controls and capability availability.

The absence of sensor data is unknown information, not evidence of an empty environment.

### 6.3 Social Adaptation

Social adaptation describes how Pip becomes accustomed to interacting and coexisting with its human.

Potential characteristics include:

- Preferred touch interactions.
- Familiar gesture patterns.
- Contextual expressive intensity.
- Vocal response style.
- Interaction timing.
- Familiar nonverbal exchanges.

Social adaptation must not be implemented as an affection, approval or relationship-health score.

A human's interaction style provides information about how interactions occur, not how much Pip is valued.

Social adaptation must not influence Pip's fundamental capacity for independent enjoyment.

## 7. Initial Developmental Characteristics

ADR-3 shall deliberately avoid introducing a comprehensive personality taxonomy.

The following characteristics represent potential development dimensions. Only those necessary to demonstrate the initial vertical slice should be implemented.

| Characteristic | Observable behavior | Potential experience source |
|---|---|---|
| Activity affinity | Preference among eligible independent activities | Activity participation and outcomes |
| Activity familiarity | Increasing familiarity with an activity's mechanics | Actual activity execution |
| Play persistence | Typical duration of voluntary engagement | Natural activity continuation and completion |
| Exploratory tendency | Investigation of unfamiliar events | Environmental experiences |
| Expressive intensity | Subtle or animated expression variants | Contextual interaction history |
| Vocal response style | Selection of appropriate nonverbal responses | Repeated interaction patterns |
| Touch preference | Response to different physical gestures | Completed physical touch interactions |
| Environmental familiarity | Reduced unnecessary reactions to recurring stimuli | Existing perception and habituation mechanisms |

These are behavioral characteristics, not emotional needs.

No individual characteristic should be interpreted as inherently positive or negative.

## 8. Initial Implementation Scope

The initial vertical slice shall demonstrate meaningful persistent adaptation in two complementary areas:

1. Independent activity affinity.
2. Contextual social expression.

This establishes both human-independent and human-influenced developmental pathways without prematurely expanding into a comprehensive personality system.

### 8.1 Independent Activity Affinity

Extend the existing ADR-2 activity selection mechanism to support learned preferences for existing autonomous activities.

The current activity repertoire includes:

- Firefly catching.
- Pebble tidying.
- Ball play.

Codex shall verify the current implementation and identify the existing activity lifecycle, outcome reporting and selection mechanisms.

Each eligible activity may accumulate compact experience summaries derived from actual execution.

Potential evidence includes:

- Meaningful participation.
- Voluntary continuation.
- Successful activity-specific actions.
- Natural completion.
- Existing intrinsic activity outcomes.

Completion and repeated participation should not automatically imply preference. The implementation must avoid conflating opportunity, competence, repetition and affinity.

Interruptions caused by human interaction, application lifecycle, capability changes or higher-priority behaviors must not be treated as failures or negative experiences.

Affinity should influence future activity selection while preserving opportunities to explore other activities.

An activity must never become permanently inaccessible merely because it is less preferred.

### 8.2 Contextual Social Expression

Extend the existing learned touch preference and contextual expression mechanisms to demonstrate one additional persistent form of adaptation.

For the initial implementation, prefer adapting an existing expression or nonverbal vocal response parameter rather than introducing new animations or utterances.

For example:

- Repeated playful gestures may increase the likelihood of a playful response during subsequent similar encounters.
- Gentle petting in quiet contexts may establish a preference for a subtler response.
- Familiar physical interactions may develop recognizable expressive timing.

This adaptation should be contextual.

A history of playful human interaction must not globally increase spontaneous vocalization, attention-seeking or activity intensity.

A lack of playful interaction must not reduce Pip's capacity for play.

Existing sound, quiet-mode, touch-priority and audio-ownership settings remain authoritative.

### 8.3 Environmental Adaptation

Environmental adaptation is an architectural consideration in ADR-3 but does not require a new independent learning mechanism.

Inspect existing perception, attention, habituation and calibration systems.

Reuse their existing environmental familiarity mechanisms wherever practical.

Do not duplicate functionality already present.

A more comprehensive treatment of household rhythms, temporal adaptation and ambient synchrony is deferred to future ADRs.

### 8.4 Activity Competence

Experience-dependent activity competence is desirable but secondary to the initial vertical slice.

If an existing activity exposes a natural skill parameter and meaningful outcome measurements, Codex may demonstrate a small competence adaptation as an optional extension.

Competence must affect actual behavior rather than merely displaying artificial progression.

Do not introduce simulated failures solely to manufacture a perception of improvement.

## 9. Experience Model

Developmental experiences must be derived from meaningful observations or actual behavioral outcomes.

An illustrative experience representation is:

```text
DevelopmentalExperience
    source
    context
    behavior
    outcome
    confidence
    event_identifier
```

These fields are conceptual rather than a mandatory schema.

Codex shall adapt the representation to existing repository conventions.

Potential experience sources include:

- Independent activity execution.
- Completed physical touch gestures.
- Existing environmental episodes.
- Validated behavioral outcomes.
- Repeated contextual observations.

The system must distinguish actual experiences from synthetic or simulated events.

Production developmental state must not be modified by test fixtures, model-generated gestures, debug commands or hypothetical experiences.

Explicitly isolated replay and simulation environments may generate developmental experiences for testing.

### 9.1 Experience Eligibility

An event is eligible for developmental learning only when:

- Its source is known.
- Its context is sufficiently reliable.
- Its outcome or observation is meaningful.
- It has not already been processed.
- It does not violate a privacy or capability boundary.
- It is compatible with the relevant behavioral domain.

Elapsed time alone is not an experience.

Human absence alone is not an experience that warrants negative adaptation.

Repeated sensor samples describing the same uninterrupted event must not be counted as independent experiences.

### 9.2 Experience Interpretation

Experiences should primarily provide evidence about behavior and context.

Examples:

| Observation | Permitted interpretation |
|---|---|
| Repeated playful taps | Familiarity with a playful interaction pattern |
| Repeated gentle petting | Familiarity with a gentle interaction style |
| Successful firefly capture | Activity-specific outcome |
| Activity interrupted by touch | Activity suspended for interaction |
| Human does not respond to a chirp | No response observed; no negative reward |
| Human leaves the room | Environmental context changed |
| Device powered off | Execution suspended |
| Sensor disabled | Information unavailable |

Do not infer emotional rejection, approval, neglect or user satisfaction from these observations without explicit evidence.

## 10. Learning Mechanism

The initial learning mechanism should be deterministic, bounded and computationally inexpensive.

Suitable approaches include:

- Exponentially weighted experience summaries.
- Bounded preference updates.
- Contextual frequency estimates.
- Confidence-weighted observations.
- Simple statistical familiarity models.

A neural network, reinforcement-learning framework or language model is not required.

### 10.1 Illustrative Update Rule

A simple bounded adaptation mechanism may follow:

```text
updated_tendency =
    clamp(
        current_tendency
        + learning_rate
        * confidence
        * (observed_target - current_tendency),
        minimum,
        maximum
    )
```

This is an illustrative mechanism, not a required algorithm.

The observed target must have a meaningful interpretation specific to the characteristic being learned.

For example, an activity outcome may inform activity familiarity. It must not automatically be interpreted as evidence of increased happiness or a generalized preference.

### 10.2 Learning Constraints

Developmental changes must:

- Accumulate gradually.
- Remain bounded.
- Resist isolated anomalous events.
- Reflect the context in which experiences occurred.
- Remain adaptable through subsequent relevant experiences.
- Avoid permanent lock-in.
- Preserve baseline behavioral capabilities.
- Avoid unbounded memory or computation.

New experiences may supersede previously learned tendencies.

However, the absence of new experiences must not cause an established relationship or behavioral tendency to deteriorate merely because time has passed.

### 10.3 Initial Tuning

Learning rates, evidence thresholds and behavioral influence limits should be configurable internally.

Initial defaults should favor conservative adaptation.

The purpose is to establish a viable developmental mechanism, not to finalize Pip's psychological characteristics or long-term development timescale.

Accelerated learning configurations may be used in isolated test environments to validate behavior.

Production tuning should be informed by physical observation and longitudinal use.

## 11. Behavioral Integration

Developmental tendencies shall influence existing behavior selection and expression mechanisms.

They must not become an independent director competing with established activity, attention or presentation ownership.

Conceptually:

```text
Current context
Existing motivations
Learned behavioral tendencies
Activity availability
Recent activity history
Capability constraints
        |
        v
Existing behavior selection
        |
        v
Existing expression and activity execution
```

Developmental state provides a bounded influence, not an unconditional behavioral command.

### 11.1 Activity Selection

Learned activity affinity may modify the relative desirability of eligible activities.

Existing constraints remain authoritative, including:

- Activity cooldowns.
- Interruption and resumption.
- Activity availability.
- Attention priorities.
- User-controlled activity settings.
- Device and application lifecycle constraints.

Maintain a nonzero opportunity for exploration among otherwise eligible activities.

Do not force an activity to occur merely to collect training data.

### 11.2 Expression Selection

Learned contextual tendencies may influence existing expression variants, timing and appropriate intensity.

They must not override:

- Immediate physical reflexes.
- Explicit user interaction.
- Voice and camera session ownership.
- Quiet settings.
- Audio coordination.
- Existing presentation priorities.

Developmental learning must not introduce unsolicited language model requests.

### 11.3 Separation of Disposition and Context

Where practical, distinguish Pip's intrinsic preferences from the way it expresses itself in a particular context.

A Pip may enjoy energetic independent play while adopting a quieter expressive style when the human is working nearby.

Contextual social adaptation must not globally overwrite intrinsic disposition.

## 12. Persistence and Identity

Developmental state is part of Pip's persistent individual history.

It must survive:

- Application restarts.
- Device reboots.
- Software updates.
- Temporary capability unavailability.
- Model replacement.
- Eventual migration to alternative hardware.

Extend the existing character persistence mechanism rather than creating a competing identity store.

### 12.1 State Representation

An illustrative developmental state might contain:

```text
development:
    schema_version
    activity_tendencies
    contextual_tendencies
    bounded_experience_statistics
```

This structure is not prescriptive.

Persist compact summaries rather than an indefinitely growing event history.

The representation should support inspection, versioning, migration and future experimentation.

### 12.2 Backward Compatibility

Existing Pip instances must retain their identity, learned touch preferences and other persistent state.

When developmental fields are absent:

- Initialize neutral defaults.
- Preserve existing behavior as closely as possible.
- Do not reset established identity or familiarity.
- Do not manufacture developmental history.

### 12.3 Recovery and Ownership

Reuse existing character ownership, atomic persistence and last-good recovery mechanisms.

Developmental updates must not introduce concurrent writers or compromise existing state integrity.

Checkpoint frequency must remain bounded and appropriate for mobile hardware.

Avoid synchronous filesystem operations on latency-sensitive rendering or input paths.

### 12.4 Privacy

Developmental learning must remain local.

Do not retain raw camera imagery, microphone recordings or conversational transcripts as developmental evidence.

Prefer compact, anonymous behavioral observations.

Do not introduce biometric identification, user profiling or cloud synchronization as part of ADR-3.

## 13. Observability and Developer Controls

Developmental state must be inspectable.

Extend existing runtime inspection and replay mechanisms where practical.

Developer inspection should expose sufficient information to answer:

- What tendency changed?
- Which experience contributed to that change?
- Why was the experience eligible?
- How much did the tendency change?
- How does the tendency influence current behavior?
- What bounds or confidence constraints were applied?

Inspection should present factual decision summaries rather than simulated psychological explanations.

Provide a development or testing mechanism to:

- Inspect developmental state.
- Disable learning.
- Compare adaptive and nonadaptive behavior.
- Replay equivalent experience sequences.
- Reset developmental state in an explicitly authorized test instance.
- Exercise accelerated learning without contaminating production state.

Any reset capability must distinguish developmental state from Pip's underlying persistent identity.

Do not expose a conventional personality dashboard, happiness meter, progression bar or affection score in the normal companion interface.

Personality should principally be observable through behavior.

## 14. Expected Behavioral Examples

The following examples illustrate desirable outcomes rather than mandatory scripted personalities.

### 14.1 Quiet Desk Companion

Pip inhabits a workspace where the human spends long periods concentrating and occasionally interacts through gentle touch.

Over time, Pip may develop subtle contextual expressions and familiar touch responses.

Pip continues independent play and environmental observation without requiring the human's attention.

### 14.2 Playful Companion

Pip frequently encounters playful physical interactions.

Over time, it develops recognizable playful responses and expressive patterns associated with those encounters.

Outside such interactions, Pip remains capable of resting and occupying itself independently.

It does not escalate attempts to initiate play when ignored.

### 14.3 Environmentally Familiar Companion

Pip inhabits a dynamic environment with recurring sensory activity.

Existing habituation and future contextual adaptation allow ordinary stimuli to become familiar while preserving responsiveness to meaningful novelty.

Pip is neither perpetually startled nor completely indifferent to its surroundings.

### 14.4 Independent Explorer

Pip operates for extended periods without human interaction.

It continues participating in independent activities and developing activity familiarity and preferences.

It remains behaviorally rich and receptive to future interaction.

Its lack of social experience does not constitute a deficiency.

## 15. Repository Integration Guidance

The repository currently documents:

- Shared behavior code under `companion/`.
- Ubuntu Touch integration under `companion/fairphone/`.
- Existing continuity, perception, environment and activity modules.
- A persistent character checkpoint and recovery mechanism.
- Existing learned touch preferences.
- Local independent activities with actual object state.
- Asynchronous behavioral direction.
- Runtime inspection and replay support.
- Procedural face and nonverbal audio systems.

Relevant documented components include:

- `continuity.py`
- `perception.py`
- `environment.py`
- `activity.py`
- `native/face.cpp`
- `phone-face.cpp`
- `inspect-runtime.py`
- `docs/ARCHITECTURE.md`

These references are starting points, not an authoritative mapping of every current implementation detail.

Before implementation, Codex shall inspect the merged ADR-2 code and determine:

1. Which component owns independent activity selection and lifecycle.
2. Where actual activity outcomes are represented.
3. How completed touch experiences enter persistent character state.
4. How environmental familiarity and habituation are currently represented.
5. Where expression selection can safely consume learned tendencies.
6. How developmental updates can integrate with existing persistence ownership.
7. Which existing test and replay infrastructure can validate adaptation.

The distinction between mind-directed pursuits and local independent play must be preserved wherever it exists.

Do not assume that both are implemented through the same activity controller.

Prefer extending existing components over introducing parallel systems.

If the current repository already implements part of this ADR, consolidate or extend that implementation rather than duplicating it.

## 16. Implementation Phases

### Phase 1 — Repository Discovery and Baseline

- Inspect the current merged implementation.
- Identify the appropriate developmental integration points.
- Establish baseline behavioral and performance tests.
- Identify existing preference persistence and replay mechanisms.
- Document the proposed minimal state representation.

### Phase 2 — Developmental State and Learning

- Introduce versioned developmental state using existing character persistence.
- Implement bounded experience summaries and updates.
- Establish experience eligibility and duplicate-event protection.
- Add developer inspection and deterministic replay tests.
- Validate migration from pre-ADR-3 character state.

### Phase 3 — Independent Activity Adaptation

- Connect actual independent activity outcomes to developmental learning.
- Introduce bounded activity affinity.
- Preserve behavioral diversity and independent motivation.
- Validate interruption and resumption semantics.
- Verify operation without optional sensors or model access.

### Phase 4 — Contextual Social Adaptation

- Select one existing physical interaction pathway.
- Introduce a persistent, context-specific expressive adaptation.
- Reuse existing procedural expressions and vocalizations.
- Preserve independent behavior and existing interaction priorities.
- Verify that human absence does not cause negative updates.

### Phase 5 — Comparative Validation

- Execute deterministic developmental scenarios.
- Compare adaptive and fixed-behavior instances.
- Validate persistence and restart behavior.
- Exercise no-human and no-model scenarios.
- Deploy to the Fairphone 4 for physical observation.
- Document implementation limitations and tuning recommendations.

Each phase should produce a demonstrable, testable result.

Avoid expanding implementation scope merely to accommodate hypothetical future personality characteristics.

## 17. Acceptance Criteria

ADR-3 is considered technically complete when the following conditions are satisfied.

### AC-01 — Independent Development

Pip accumulates meaningful developmental evidence through actual independent activity without human interaction.

### AC-02 — Observable Activity Adaptation

Repeated qualifying experiences produce a bounded, observable influence on subsequent independent activity selection.

The effect must be demonstrable rather than existing solely in stored metadata.

### AC-03 — Observable Social Adaptation

At least one existing interaction pathway exhibits a persistent, contextually appropriate expressive adaptation derived from repeated real interactions.

### AC-04 — Experience Attribution

Persistent behavioral changes can be traced to eligible experiences.

Random events without qualifying experiences do not directly mutate developmental state.

### AC-05 — Autonomous Wellbeing

Extended periods without human interaction do not cause negative developmental consequences, emotional deterioration or escalating attention demands.

Independent activities remain available and behaviorally rich.

### AC-06 — Absence Is Neutral

A human's failure to respond to an expression, vocalization or interaction opportunity does not generate a negative learning signal.

### AC-07 — Power-Off Neutrality

Restarting from a checkpoint after a simulated extended period of inactivity does not generate retrospective experiences, developmental penalties or distress.

### AC-08 — Persistent Identity

Developmental state survives normal application restart and device reboot without resetting existing character identity or touch preferences.

### AC-09 — Bounded Learning

Repeated extreme or anomalous inputs cannot produce unbounded behavioral changes.

### AC-10 — Behavioral Diversity

Learned activity preferences do not permanently suppress other eligible independent activities.

### AC-11 — Contextual Separation

Social adaptation does not globally overwrite intrinsic activity tendencies or increase unsolicited interaction demands.

### AC-12 — Interruption Safety

Activities interrupted by touch, conversation, lifecycle changes or higher-priority behavior are not incorrectly recorded as failures.

Existing activity resumption behavior remains functional.

### AC-13 — Local Operation

Developmental learning and its behavioral effects remain functional with the language model and network disconnected.

Optional sensors may be disabled without breaking intrinsic development.

### AC-14 — Privacy Preservation

No new persistent raw audiovisual or conversational data is introduced.

Existing privacy settings and capability boundaries remain effective.

### AC-15 — Deterministic Validation

Equivalent initial states, random seeds, observation sequences and behavioral outcomes produce equivalent developmental state transitions.

Different qualifying experiences can produce explainably different developmental trajectories.

### AC-16 — Backward Compatibility

Existing persisted character state migrates successfully.

Missing, invalid or incompatible developmental fields recover safely without destroying the character's established identity.

### AC-17 — Observability

Developer inspection exposes developmental tendencies, recent update summaries and their influence on behavior.

### AC-18 — Resource Constraints

Developmental learning introduces no continuous model inference, unnecessary sensor activation or unbounded storage.

Rendering, touch responsiveness, audio coordination and activity execution exhibit no material regression relative to the established baseline.

## 18. Comparative Development Experiment

Create an isolated deterministic replay experiment using initially identical Pip instances.

| Instance | Experience profile |
|---|---|
| Pip A | Frequent playful physical interaction |
| Pip B | Quiet ambient coexistence with occasional gentle interaction |
| Pip C | Recurring environmental stimulation |
| Pip D | Independent activity without human interaction |

Use controlled observations and activity outcomes appropriate to the implemented scope.

Include a nonadaptive baseline where practical.

Environmental differences need not produce new persistent adaptations until the relevant environmental mechanisms are implemented.

Evaluate:

- Activity selection distributions.
- Developmental state changes.
- Contextual expression choices.
- Behavioral diversity.
- Frequency of unsolicited social behavior.
- Persistence across restarts.
- Attribution of differences to qualifying experiences.

The experiment should distinguish genuine behavioral adaptation from differences caused solely by random selection.

Pip D is a particularly important control.

Pip D must remain independently active and behaviorally rich despite the absence of human interaction.

The experiment validates architectural properties. It does not establish that humans will necessarily perceive the resulting differences as personality.

## 19. Longitudinal Evaluation

Technical acceptance is not equivalent to successful companionship.

Once the implementation is deployed, the project owner should periodically evaluate:

- Whether Pip remains enjoyable to coexist with.
- Whether recognizable behavioral habits emerge.
- Whether those habits appear attributable to experience.
- Whether Pip retains independent interests.
- Whether Pip's social responses complement the human's behavior.
- Whether Pip becomes intrusive or excessively predictable.
- Whether changes occur too quickly or too slowly.
- Whether developmental differences are actually observable without inspecting internal state.

Direct interaction frequency must not be treated as a primary success metric.

A reduction in deliberate interaction alongside increased familiarity and comfortable coexistence may represent a desirable outcome.

No automated collection of human engagement metrics is required.

## 20. Non-Goals

ADR-3 explicitly excludes:

- A comprehensive psychological personality model.
- Big Five personality classification.
- Simulated consciousness or subjective suffering.
- Emotional dependency.
- Affection, loneliness or happiness meters.
- Survival or neglect mechanics.
- Human attention as a reward function.
- Engagement optimization.
- Arbitrary personality mutation.
- Experience points, levels or achievements.
- Time-based maturity progression.
- Additional conversational assistant capabilities.
- LLM-generated personality updates.
- Neural-network training.
- General-purpose reinforcement learning.
- Biometric human identification.
- Raw environmental recording.
- Comprehensive circadian rhythm learning.
- Shared social ritual discovery.
- New hardware or actuator support.
- Major architectural restructuring without demonstrated necessity.

These exclusions preserve focus on the developmental foundation.

## 21. Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Personality becomes arbitrary randomness | Require attributable experience-based updates |
| Repetition creates self-reinforcing activity monopolies | Bound preference influence and preserve exploration |
| Human attention becomes an implicit reward | Enforce semantic separation of observation and reward |
| Pip becomes a mirror of its human | Separate intrinsic tendencies from contextual adaptation |
| Adaptation occurs too rapidly | Conservative learning rates and minimum evidence requirements |
| Adaptation becomes imperceptible | Comparative replay and physical evaluation |
| Sensor noise produces personality changes | Confidence thresholds and event-level aggregation |
| Activity interruptions become negative experiences | Explicit lifecycle and outcome distinctions |
| Persistent state grows indefinitely | Bounded aggregate statistics |
| Existing responsiveness deteriorates | Asynchronous integration and baseline performance testing |
| Developmental state becomes difficult to evolve | Versioned persistence and migration tests |
| Different environments produce unequal developmental opportunity | Neutral defaults and no progression requirements |

## 22. Consequences

### Positive Consequences

- Pip gains a foundation for observable individual development.
- Independent activities acquire behavioral significance beyond procedural variation.
- Human interaction can influence Pip without becoming a dependency.
- Existing identity persistence gains a richer developmental history.
- Future personality experiments can build on inspectable mechanisms.
- Multiple Pip instances may develop distinguishable behavioral characteristics.

### Trade-offs

- Behavioral testing becomes more complex because historical experience influences outcomes.
- Developmental tuning will require longitudinal observation.
- Persistent state requires additional migration and compatibility considerations.
- Early developmental characteristics may prove insufficiently expressive or meaningful.

These trade-offs are acceptable provided the implementation remains incremental and reversible.

## 23. Future Development

Potential follow-on research includes:

- Learned household rhythms and temporal awareness.
- Ambient behavioral synchrony.
- Emergent nonverbal social rituals.
- Context-specific expressive vocabularies.
- Activity-specific competence and playing styles.
- Expanded intrinsic motivations.
- More sophisticated environmental familiarity.
- Developmental continuity across physical embodiments.

These are future opportunities, not commitments or implementation requirements of ADR-3.

Subsequent architectural decisions should be informed by the observed behavior of the initial developmental system.

## 24. Implementation Handoff to Codex

Implement ADR-3 as an incremental extension of the current merged Pip repository.

Preserve the companion-first design philosophy and existing architectural ownership boundaries.

Prioritize:

1. Correct developmental semantics.
2. Autonomous wellbeing.
3. Persistent, attributable behavioral adaptation.
4. Observable effects through existing activities and expressions.
5. Deterministic validation.
6. Minimal resource overhead.
7. Future extensibility.

The proposed schemas, update equations and component boundaries are illustrative implementation guidance. Adapt them to the actual repository.

Do not interpret the illustrative personality characteristics as requirements to implement every dimension.

Document any material deviations from this ADR, particularly those affecting experience interpretation, persistence, learning bounds and behavioral influence.

Deliver:

- Working implementation.
- Automated tests and deterministic replay scenarios.
- State migration and recovery coverage.
- Updated architecture and validation documentation.
- A summary of implementation decisions.
- Fairphone deployment and physical evaluation guidance.
- Known limitations and recommended tuning experiments.

The implementation should establish a mechanism for learning what personality means for Pip through experience and experimentation.

It should not attempt to settle that question prematurely.

## 25. Final Design Principle

Pip is an independent creature that happens to share its existence with a human.

Its human may influence its habits, preferences, expressions and developmental history, but is never responsible for sustaining its happiness or validating its existence.

Pip should remain enjoyable to coexist with even when it cannot converse, has nothing novel to demonstrate, and has not received human attention for an extended period.

**The human enriches Pip's world. The human is not responsible for keeping that world alive.**

---

*End of ADR-3*