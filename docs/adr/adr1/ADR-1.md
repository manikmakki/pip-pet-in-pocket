# ADR-1 — Nonverbal Vocal Identity

**Status:** Implemented and installed for experimental use; behavior accepted, measurement closeout pending

**Date:** 2026-11-29

**Implementation handoff:** Codex GPT-6.1 Sol

**Repository:** https://github.com/manikmakki/pip-pet-in-pocket

**Predecessor:** ADR-0 — Perceptive Companionship and Nonverbal Communication

## Context and decision

Pip should have a recognizable voice even when it is not speaking. Nonverbal calls should express disposition and attention, not serve as notification chimes or substitute language. The companion must remain enjoyable with the LLM unavailable.

Sound Lab experiments 001–004 explored synthetic, organic and biomechanical timbres, reduced register and harmonics, removal of detuning, and equal-tempered/just-intonation pitch anchors. The project owner prefers the rounded synthetic voice and selects F as the reference. The tuned blind samples were not clearly distinguishable to the owner; broader listener feedback is pending. Do not infer a universal preference or add a tuning engine on that basis.

F is a clean sine-led FM voice, four semitones below the original register, with gentle modulation, integer harmonic enrichment, no detuned secondary oscillator, no nonlinear saturation in the soft path, and continuous pitch contours. The imagined creature size is roughly a cat to a medium dog (8–25 lb), an aesthetic guide rather than an acoustic or biological calibration. Target warmth without bassiness, with birdlike expressive prosody rather than musical compositions.

**Decision:** Ship the seven existing, original F WAV assets for a small live experiment. Treat the samples as reference masters; do not redesign them, quantize pitch, add chords, or implement real-time synthesis at this stage. Use local playback with bounded scheduling and coordinated expression. Silence is a valid and often preferable response.

**Owner clarification — 29 November 2026:** All automatic English speech outside
deliberate hold-to-talk and camera conversations is replaced by these nonverbal
utterances where an appropriate mapping exists, or silence otherwise. Disabling
the experiment leaves those automatic English lines silent; it does not restore
them. Deliberate conversational speech retains priority. The owner confirmed
AGPL-3.0 for the original F sounds, which were generated with ChatGPT from the
supplied DSP scripts, without external recordings.

**Owner follow-up — surprise variation:** After the initial speaker trials, the
owner requested slight volume and pitch variation together for surprise. This
permits two explicitly documented offline derivatives at −0.5/+0.5 semitones for
that call, alongside the unchanged reference master. It does not introduce
real-time synthesis or pitch variation for other calls.

## Scope: first vertical slice

1. Inspect current checkout, ADR-0 progress, packaging, audio ownership and gesture/behavior hooks. Public architecture documentation describes the native face and phone frontend as immediate body/reflex owners, mind as attention/behavior owner, and voice.py as interactive microphone/session owner. Verify actual interfaces; extend them rather than creating a competing behavior or audio service.
2. Add the supplied F assets to the runtime using existing deployment conventions. WAV masters are mono 16-bit PCM at 44.1 kHz; convert only if the playback backend requires it, retain originals and document transformations. No NumPy/SciPy requirement on the phone. Record asset provenance and apply the project's approved licensing policy before distribution.
3. Provide an explicit experimental enable/disable control (default off for initial rollout) and conservative adjustable volume. Reuse existing settings/quiet controls if appropriate. Offer a manual audition mechanism only if useful for debugging. Disabled means no ambient vocal playback and no queued stale sounds.
4. Connect contentment to actual petting and one short call (curiosity or surprise) to an existing meaningful local environmental behavior. Preserve current haptic purr, gesture semantics, and animation timing. This is the first deployable slice; exercise it on Fairphone before wiring every call.
5. Extend to other calls only where existing behavior supplies an appropriate context. Face/hand-related hooks should wait for real ADR-0 observations if not yet implemented; do not fabricate perception. No passive camera or microphone expansion is required by this ADR.

## Reference vocabulary

| Asset | Candidate behavioral context |
|---|---|
| 01_curiosity.wav | Occasional investigation of a novel target or event |
| 02_recognition.wav | Acknowledgment of anonymous arrival or renewed engagement, not identity recognition |
| 03_contentment.wav | Positive petting episode, coordinated with existing breathing/haptic purr |
| 04_surprise.wav | Unexpected validated stimulus, sparingly and quietly |
| 05_playfulness.wav | Existing playful interaction when context supports it |
| 06_uncertainty.wav | Ambiguous observation or hesitation, only if meaningful |
| 07_relaxation.wav | Occasional settling after engagement |

These are candidate mappings, not required one-to-one event notifications. Prefer a call on a meaningful behavioral transition over one per callback, frame, or tap. Do not add negative responses to absence or aborted interaction. A continuous purr should not be implemented by blindly repeating a short asset; begin with one bounded contentment utterance and retain tactile breathing. Investigate phase-matched/looped purring separately if live results warrant it.

## Playback and coordination contract

- Local and model-independent; no LLM, TTS, network, or cloud API for these calls.
- Trigger from accepted behavioral/expressive transitions, not raw sensor data. Reuse attention cooldowns/habituation/quiet policies when applicable. Permit silence, with low ambient frequency and lower gain than direct interaction.
- Existing speech, deliberate push-to-talk, capture, camera sessions, accessibility cues and lifecycle constraints retain priority. Drop or cancel nonverbal playback on conflicting interaction; never block deliberate capture or leak calls into the recognizer. Respect existing half-duplex and settling rules, and do not open the microphone for this feature. If passive acoustic sensing exists in the actual checkout, prevent self-triggering and document suppression.
- One nonverbal playback at a time; no unbounded queue, overlapping chirps, or delayed calls after context expires. Foreground loss and disable cancel pending/active output under existing app lifecycle rules. No orphan processes.
- Align sound onset with the relevant gaze/expression/haptic transition, without blocking the render loop. On cancellation, avoid clicks if feasible; capture priority remains authoritative.
- Begin with unchanged F masters and conservative gain. Avoid additional modulation, random pitch shifts, forced loops, or per-call equalization until physical speaker results are known. Measure instead of assuming acceptable latency and volume. Numerical gain, cooldown, and timing decisions are delegated to Codex and must be documented and easy to tune.

## Acceptance and validation

- [x] F master assets verified against supplied hashes; runtime copies packaged and available offline.
- [x] On Fairphone, real petting can produce one gentle contentment call alongside the existing expression and haptics.
- [x] One existing local environmental behavior can produce a relevant short F call; ordinary repeated stimuli do not chatter.
- [x] Calls still work with model endpoint unavailable; no additional inference requests.
- [x] A disabled/quiet configuration is respected; no stale or repeated sound after cancellation, shutdown, or foreground loss.
- [ ] Hold-to-talk and existing conversation/camera playback work normally, including interruption of a nonverbal call and no self-transcription.
- [ ] Existing face animation, haptics and preferences remain intact; no new measurable regression outside an explicitly documented tolerance.
- [x] Deterministic tests/replays cover call selection, suppression, cooldown, priorities and cancellation; missing device/audio capability degrades to silence.
- [ ] On-device record of event-to-audio latency, gain settings, audible harshness, and any CPU/render impact. Explicitly separate host tests from physical device checks.

## Experiential evaluation

Current evidence and remaining physical checks are in [the implementation record](IMPLEMENTATION.md).

Compare identical Pip behaviors with voice disabled and enabled at a comfortable level. Test deliberate petting and normal desk coexistence, with the model endpoint unavailable for at least one run. Assess whether calls feel like part of the creature, facial timing is believable, vocalizations are pleasant on the phone speaker, interruptions are unobtrusive, and repetition becomes annoying. Ask other listeners independently if possible; informal opinions are not generalizable HRI evidence. Preserve quiet baseline and tune behavior/gain before revising F.

## Non-goals

Real-time procedural synthesis, musical tuning/chord progressions, voice cloning, replacing Piper/eSpeak, new perception subsystems, broad sound vocabulary, automatic personalization of vocal identity, audio-driven attention seeking, and mandatory sounds on every event. No LLM-generated calls. Do not block the first physical trial on wider listener feedback.

## Codex handoff and reporting

Use the existing test/replay and Fairphone install workflow; inspect current build/deployment docs before running commands. Preserve the user's character state and use an isolated profile where appropriate. Report repository revision, files changed, asset integrity, playback ownership/cancellation decisions, test results, actual device observations, failures, tuning defaults, and remaining acceptance criteria. If device access is unavailable, provide reproducible deployment instructions and clearly mark unverified physical tests. Stop after a working, bounded vertical slice for user audition rather than implementing speculative vocal physiology.

Research background: *Designing Sound for Social Robots: Candidate Design Principles* (2022), https://doi.org/10.1007/s12369-022-00891-0; *Artificial Sounds Following Biological Rules* (2020), https://pmc.ncbi.nlm.nih.gov/articles/PMC7184580/. These motivate expressive nonverbal sound but do not validate F's aesthetic or these exact mappings.
