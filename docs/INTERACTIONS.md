# Interaction and tuning

[README](../README.md) · [Build](BUILD.md) · [Architecture](ARCHITECTURE.md)

## Settings and passive awareness

Touch the screen to reveal the bottom-right settings gear. The gear hides after
eight seconds without interaction. Opening it shows a face overlay with purr
controls and separate **Passive vision**, experimental **Sound awareness**, and
**Voice · experimental** toggles. Each starts off and remembers its choice across
launches. Ordinary touch continues to elicit the existing face response; settings
buttons consume their own interaction.

With vision enabled, a green **Camera awareness** indicator remains visible
while the camera runs. Place Pip upright in its portrait cradle. Local anonymous
face/palm detection can inform brief pursuit, glances, habituation and hand
anticipation. Existing touch and motion decide whether contact or pickup occurs.
Explicit camera conversations preempt passive vision; it resumes afterward if
still enabled and foreground. Backgrounding stops passive capture.

Sound awareness has its own amber activity indicator and local novelty policy.
It yields to conversation, playback and Pip's haptics. The microphone stays off
until separately enabled. Real acoustic thresholds/self-noise handling still
need validation; automated audio tests use synthetic PCM and mocked recorders.
Isolated phone tests also verify real recorder handoff, self-speech exclusion,
opt-out and release after a stalled voice worker. They do not assess which desk
sounds should interest Pip.

Passive images/audio are not saved or sent to the model. Fresh anonymous visual
counts and attention can inform an explicitly requested conversation. See
[foreground awareness](PERCEPTION.md) for verified results and remaining review.

## Touch and conversation

Tap to attract Pip's gaze; drag/pet to elicit contentment; hold gently for a
settled nuzzle; double-tap for a playful reaction. Both the full face and the
miniature camera face react locally. Bright gaze marks have soft gradient edges
and increased travel, while staying clipped by the eyelids.

Hold **Hold to talk**, speak, and release. Recognition and synthesis are local;
the configured model receives recognized text. Pressing again interrupts the
preceding response and starts a new recording. The microphone is closed while
idle, processing, or playing speech. Ordinary touch continues during model work.
Local recognition has a 12-second utterance bound and can make errors.

## Experimental nonverbal voice

Enable **Voice · experimental** in settings to trial Pip's original F utterances.
Real petting can produce one contentment call alongside the existing face and
tactile purr. A validated, sustained brightening can produce a quieter curiosity
call when Pip accepts the associated expression. With passive vision enabled,
a confirmed face arriving after at least ten seconds of valid frames without a
face can produce one recognition call alongside accepted gaze. This acknowledges
anonymous arrival, not identity. Startup, camera restart, brief detection gaps
and routine return glances stay silent. Keep hands out of view for this trial;
hand attention takes priority. Validated unusual dynamic movement can produce a
short surprise call alongside its accepted surprised expression. Slow rotations,
ordinary small nudges, settling and haptic-only vibration do not trigger surprise.
The other three masters await later trials.

Automatic English lines outside deliberate hold-to-talk and camera conversations
are silent, including when this experiment is off or a call has no appropriate
mapping. Deliberate conversational speech remains available. Quiet hours and an
explicit quiet request mute every experimental call, including petting.

| Setting | Initial trial value |
| --- | --- |
| Voice volume presets | Low 0.10, Gentle 0.20 (default), Clear 0.35 |
| Configurable volume bound | 0–0.50; environmental and arrival calls use half the selected gain |
| Minimum gap between all calls | 12 seconds |
| Additional source cooldown | Petting 30 seconds; environment 90 seconds; arrival 120 seconds |

The low contentment/petting call gets a 1.5× gain boost, capped at 0.50.
Effective Low/Gentle/Clear petting gains are 0.15/0.30/0.50. Other calls retain
their existing levels; this does not change the WAV or tactile breathing purr.

Surprise shares the environmental cooldown with curiosity. Its unchanged F
master and two offline derivatives cycle through (pitch, gain multiplier):
(original, 1.00), (−0.5 semitones, 0.75), (+0.5 semitones, 0.90). They provide
slight level/pitch variation below the ambient gain ceiling. Durations are
0.320, 0.329 and 0.311 seconds; no phone synthesis or live pitch processing is
used. Suppressed offers do not advance that cycle.

Gain values are linear amplitude scalars converted through libpulse, not raw
PulseAudio percentages or calibrated sound-pressure measurements.
At Gentle, contentment gain is 0.30 and environmental gain is 0.10. Calls never loop
or queue. Turning voice off, backgrounding, deliberate capture or conversational
playback cancels output. Passive sound awareness pauses through each call and
300 ms of settling afterward; utterances do not open the microphone themselves.
Interrupting a call starts deliberate capture immediately, but excludes up to
300 ms of initial audio from recognition to reject the speaker tail. Words spoken
immediately during that handoff can lose their leading edge; physical microphone
and speaker timing still need hands-on review.

## Camera conversations

Ask “What's this?”, “Look at this,” or “What am I looking at?” to open the rear
camera. The model can also request opening for less direct visual questions.
Pip widens its eyes and shrinks into the lower-left while the preview fades in.

| Control/action | Result |
| --- | --- |
| Speak when **Listening** appears | Hands-free follow-up, without a wake word |
| “Why?” or an ordinary follow-up | Reuse the recent conversation/image context |
| “Look again” / “What about this one?” | Request a fresh frame; the model may also request one |
| **Flip** | Switch rear/front, invalidate the old camera generation |
| **Pause mic / Resume mic** | Stop/restart session listening |
| **Interrupt** during work or speech | Cancel the turn and return to listening |
| **×**, backgrounding, or locking | End camera/listening and return to the face |

The actual analyzed still briefly crossfades over the preview after capture.
It adds no second photograph; the OS may play its normal shutter sound.
Continuous autofocus is selected where supported. Preview orientation/focus
quality should still be checked with actual subjects and lighting.

Turn-taking is half-duplex: listening resumes after playback plus 300 ms. Speech
barge-in and echo cancellation are not implemented. Silence causes no model
requests or attention-seeking prompts. Reopening the app never silently resumes
hands-free recording. A new camera session defaults to the rear camera.

## Web searches

Ask for a search or current information. The director can also choose one when
needed for an explicit conversation. Environmental events cannot launch searches.
In face mode, Pip lowers its eyes and opens a thought bubble with the query,
search/reading state, up to four source titles, and a short reply caption.
The full reply is spoken; the bubble closes four seconds after speech ends.

Tap a source to open its actual URL. **[page]** means fetched page text was
available; **[snippet]** means only the search extract was supplied. Links are
retrieved sources, not proof that every generated claim is supported. **×**
cancels pending work or dismisses results; another interaction supersedes it.
Camera-session searches work hands-free and do not take another photo.

DDGS and page fetching run on the phone's ordinary internet connection, without
a paid search API. Wi-Fi was tested; cellular routing was not. Cellular internet
also does not make a LAN-only model server reachable. Free search providers can
challenge, throttle, or fail, and the fallback explains when evidence is missing.

## Environmental awareness

Light and accelerometer callbacks feed meaningful episodes rather than repeated
model polling. Initial calibration takes 30 quiet seconds; retained baselines
need ten seconds of fresh revalidation. Stable readings slowly adapt rolling
median/noise estimates; unusual windows are excluded.

Light changes normally need eight seconds of settled persistence. Brief flicker
and light changes during handling update context quietly. Change-only light
sensors remain known when cached readings and health signals are valid. Movement
requires sustained evidence rather than isolated nudges; pickup, carrying, and
settling share one episode. Twenty seconds of low acceleration rearm detection.
UPower changes add charger context but unplugging alone is not a pickup.

An episode can produce a local expression and, for the mapped brightening case,
at most one nonverbal acknowledgment. The director may interpret it, but cannot
add automatic English speech or revive an expired acknowledgment. Observations
never establish human identity, a destination, bedtime, or intent. Repetition
does not cause escalating calls.

Camera sessions, conversation, searches, quiet hours, explicit quiet, and
foreground loss suppress environmental calls. Suppressed calls are discarded.
The default quiet hours are 22:30–08:00 in the configurable personality timezone.

## Breathing purr

The shared cadence generator's defaults are **24.5 Hz peak**, **3.7-second
breaths**, and **100% depth**, following physical tactile review. At full depth,
nominal cadence ranges from 5 Hz to the peak. Rise takes 40% of a breath and fall
60%, using smooth cosine curves. Pulse width stays fixed during a breath.
The graph shows requested cadence, not measured motor amplitude.

Motor Lab has **Breathing Purr** and **Manual** tabs. Hold the pad with one finger
and adjust with another; releasing the pad works independently of the slider.
Main changes blend over 250 ms without resetting pulse or breath phase.

| Control | Range / default |
| --- | --- |
| Peak rate | 10–30 Hz / 24.5 Hz |
| Breath length | 2–6 s / 3.7 s |
| Depth | 0–100% / 100%; zero gives a steady texture |
| Fixed pulse length, Advanced | 3–15 ms / 9 ms for new profiles |
| Trough pauses, Advanced | Occasional / 120 ms, configurable 80–200 ms |
| Whole-breath variation, Advanced | 5%, configurable 0–10% |

Pauses occur at a trough every two or three breaths, beginning with the second;
they fit inside the breath. Advanced changes start at the next breath boundary.
Zero depth disables pauses. The 5 Hz floor and fixed pulse length prevent the
old high-depth startup delay caused by tiny/rounded-to-zero pulse widths.

**Save profile** saves only the lab target. **Apply & return to Pip** requires
release, writes the profile atomically, and restores normal Pip. The applied
profile has no additional Soft/Medium/Firm multiplier. The quick menu offers
Off, On · tuned purr, and Original purr; reverting restores legacy strength
controls. No operation silently enables disabled feedback.

The prototype's selected profile retained its previously saved 3 ms pulse length;
new profiles default to 9 ms. Other settings are the same defaults above. Existing
profiles take precedence, so a previously saved original-purr selection stays
original. Version-1 profiles preserve width-based behavior until upgraded in the
lab; version-2 profiles use cadence. The enclosing saved-file version remains 1.
Malformed profiles report an error and fall back to the original purr.

Petting renews a 260 ms lease. Release eases cadence out over 180 ms. Gaps shorter
than one second retain breathing phase and the original bout deadline. Caps are
10 seconds in Pip and 20 seconds in the lab; continued contact cannot rearm them
without physical release and a fresh stroke/press. STOP, drag-off/cancel,
backgrounding, disabled feedback, errors, and shutdown stop new submissions.
Self-vibration is masked through the final pulse's settling window, while genuine
orientation changes remain observable. Synthetic/model gestures cannot purr.

On this phone the QtFeedback/HFD backend ignores positive amplitude/envelope
settings and reports no native periodic effect. It accepts duration requests and
cannot cancel a pulse already submitted. Breathing requests are bounded to
15 ms; physical spin-down is unmeasured. Rate is command repetition, not the
motor's carrier frequency. Faster settings exhibit service jitter. See
[measurements](VALIDATION.md) and [backend guidance](ACKNOWLEDGEMENTS.md).

## Independent object play

Pip occasionally catches a firefly in the upper third of the screen, clears a few
pebbles, or nudges and follows a ball. The ball and pebbles sit beneath the eyes
in the lower third
of the screen, with larger shapes to make them easier to distinguish. Pip looks
down toward them. A contracting focus ring marks an attempted action.
The firefly can escape the committed aim, pebbles disappear only after accepted
clears, and the ball's motion and bounces follow actual nudges. Long quiet gaps
are intentional. No tap, score, feeding or acknowledgment is required.

Some discoveries, catches, misses, tidying completions, bounces and settling
moments use the existing F calls. Most events stay silent, and all three
activities share the same audio cooldown; switching objects does not queue more
sound. Touch and deliberate conversation retain priority.

**Independent play** is on by default, including after upgrading old settings.
Touch the face to reveal the gear, then use **Pip settings → Independent play**
to turn it off. The choice is remembered independently of character learning.
Voice mute leaves silent play available. Quiet hours and an explicit Quiet
request pause play so Pip can settle. Camera and microphone permissions are not
required. Existing petting, gestures and deliberate conversations take priority.

The initial delay is 25–55 seconds, followed by short bouts separated by 90–180
seconds of quiet. A family cooldown and recent history encourage rotation.
A short interruption may resume the same object state, including partially
cleared pebbles. During brief sound reactions, physical attention or petting,
objects remain visible in their own layer while play pauses. Pip can return to
the same pursuit afterward. Quiet, disabling play, backgrounding and expired
interruptions clear the objects; deliberate conversation, settings and camera/
search views hide them. An expired pursuit disappears without invented completion.
For a diagnostic summary, send `{"command":"independent"}` to mind through the
existing runtime inspection tool. This is a bounded virtual-activity trace and
does not represent observations of insects in the room.

For the current owner-requested listening trial, the installed quiet-hours
schedule is suspended and voice remains enabled at the existing 0.35 setting.
The former schedule is saved in `~/.local/state/pip-phone/quiet-hours-before-trial.json`.
Explicit Quiet still pauses play and calls. This temporary installed-profile
change does not alter the repository's normal quiet-hours defaults.
