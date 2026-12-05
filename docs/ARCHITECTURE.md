# Architecture and data

[README](../README.md) · [Interactions](INTERACTIONS.md) · [Build](BUILD.md)

## Immediate body, asynchronous decisions

```mermaid
flowchart LR
    Input[Touch and sensor callbacks] --> Face[Qt Quick face and local reflexes]
    Face --> Mind[Mind: continuity, attention, episodes]
    Mic[Microphone] --> Voice[Voice and camera-session controller]
    Voice --> Mind
    Mind --> Director[Single asynchronous director]
    Director --> Model[Configured text / vision server]
    Voice --> Web[Bounded local DDGS worker]
    Web --> Mind
    Mind -->|low-priority offers| Face
    Voice --> Speech[Local Vosk / Piper / eSpeak workers]
    Voice --> Calls[Local F WAV playback]
    Camera[Foreground opt-in front camera] --> Vision[Local face/palm worker]
    Vision --> Local[Deterministic visual attention]
    Local --> Face
    Voice --> Acoustic[Optional local acoustic onset policy]
    Acoustic --> Face
```

[`phone-app.py`](../companion/fairphone/phone-app.py) supervises face, mind, and
voice as separate processes. A shared user lock allows one active Pip/Motor Lab
owner; separate character locks prevent concurrent writers. The parent-death
process guard bounds orphaned recording/playback workers.

[`native/face.cpp`](../companion/native/face.cpp) owns parameterized eyes,
expressions, gaze, blinks, and gesture reactions. The Ubuntu Touch frontend in
[`phone-face.cpp`](../companion/fairphone/phone-face.cpp) uploads the 480×320 face
to a Qt Quick texture and presents it at phone resolution. A presentation
coordinator handles search overlays and camera transitions. Local input and
animation do not wait for recognition, HTTP, or model generation. Deliberate
interaction and transitions outrank ambient expression suggestions.

The mind connects [`continuity.py`](../companion/continuity.py),
[`perception.py`](../companion/perception.py), [`environment.py`](../companion/environment.py),
and [`activity.py`](../companion/activity.py). One asynchronous director request
may be active; observations coalesce while it runs. Revision, turn, session, and
camera-generation checks prevent obsolete results from speaking or restoring UI.
Unavailable decisions leave local idle behavior available.

## Attention and continuity

The character remembers a stable identity, familiarity, and bounded aggregate
touch preferences. Absence is rest, not neglect. Completed physical gestures
teach preferences; synthetic control/model gestures do not. Familiarity does not
decay, and no response to a spontaneous gesture causes escalation.

Environmental snapshots describe current facts independently of remembered
experiences. Each observation supplies source, timestamp, confidence, values,
and connection status. Light is normalized 0–1; motion includes direction and
strength. Anonymous face/palm detection now has a separate bounded local visual
attention path; it does not identify people or wake the director. Stale sources become unknown; startup/reconnection
establish a baseline rather than inventing a change.

Thresholds, persistence, novelty, relevance, cooldowns, and habituation determine
attention. The separate environmental episode layer groups darkness, movement,
carrying, and settling; one acknowledgment claim bounds eligible nonverbal calls.
Calibration statistics are stored separately and revalidated after restart.

An activity has a goal and compact progress, with at most one suspended pursuit.
The director can start, continue, suspend, resume, finish, or rest; choose event
subscriptions and an optional review deadline; and offer brief expressions.
Requests include wake cause, factual changes, current observations, pursuits,
action results, relevant memories, character context, and capabilities. Decision
summaries are inspectable explanations, not hidden reasoning transcripts.
The scripted director and explicit simulated work remain available for replay;
production does not fabricate completed work.

[`visual_attention.py`](../companion/visual_attention.py) owns short-lived visual
tracks, interest, habituation, fixation breaks and hand anticipation. The Qt
camera bridge samples front-camera frames into memory; a separate supervised
[`vision.py`](../companion/fairphone/vision.py) performs local CPU inference.
Capture generations, source timestamps and short renderer leases prevent old
frames from controlling gaze after opt-out, backgrounding or camera preemption.
The face core keeps touch and deliberate interaction priority. See
[foreground awareness](PERCEPTION.md) for controls, measurements and limitations.

## Voice, camera, and web ownership

[`voice.py`](../companion/fairphone/voice.py) owns the interactive session, microphone
state, current turn, camera generation, and cancellation. Vosk endpoints streaming
utterances; empty segments cause no model request. Playback/processing closes
capture, followed by a 300 ms settling interval before listening resumes.

### Nonverbal output

[ADR-1](adr/adr1/ADR-1.md) extends this same voice process with a separate bounded
F WAV playback handle. The native physical-petting transition offers contentment;
mind offers curiosity after a validated brightening episode and surprise after
validated dynamic movement/pickup, only when the corresponding expression is
accepted. Existing episode claims prevent repeats during carrying/settling;
haptic-generated peaks retain their existing exclusion. Surprise uses three
bounded gain multipliers with the original and two approved offline surprise
derivatives (−0.5/+0.5 semitones) through the same audio owner. Masters remain
unchanged; no runtime synthesis or pitch processor is involved.
A separate `ArrivalVoice` policy alongside visual attention consumes
valid anonymous counts: ten seconds of observed face absence followed by one
second of face confirmation may attach one expiring recognition offer to face
gaze. Native forwards it only after accepting that current-generation gaze.
The voice owner rechecks fresh opted-in face presence and yields to hand/touch.
Unknown time, startup, capture/interaction transitions and routine glances cannot
rearm arrival; offers are consumed once with a two-minute cooldown. This adds
neither identity inference nor camera/model work. Default-off voice enablement
and gain persist with application preferences. Three masters remain unhooked.

Nonverbal playback is local and independent of model, recognition and synthesis
readiness. Guarded `paplay` plays unchanged PCM masters at conservative gain;
one active call, event expiry, source cooldowns and a global cooldown bound output
without a queue. Speech/capture, explicit sessions, disable and foreground loss
preempt it. Sound awareness closes before playback and remains paused through
the existing 300 ms settling interval, preventing the call from feeding acoustic
attention. A fresh quiet-policy heartbeat is required; absent or expired policy
degrades to silence. Quiet also suppresses calls during deliberate petting.

All automatic English output outside deliberate hold-to-talk and camera
conversations is removed. Unmapped or disabled nonverbal behavior remains silent.
On call interruption, deliberate capture starts immediately; a bounded initial
PCM exclusion (up to 9,600 bytes / 300 ms at 16 kHz mono s16) keeps the residual
speaker tail out of recognition. This can trim words spoken immediately at the
handoff. No-op cancellation and quiet heartbeats do not extend this exclusion or
suspend existing passive sound awareness.
The temporary speech-file cleanup and conversation UI paths do not own these
permanent masters or replace their petting/environmental expression.

### Explicit sessions and sound awareness

A camera-opening decision defers the pending utterance until an image is ready.
Each visual reference includes session/generation/turn identity, frame ID,
timestamp, and facing direction. Local IPC carries metadata and a validated file
reference; [`llm.py`](../companion/llm.py) resolves it and attaches image bytes to
the multimodal request. References must be inside the current runtime. JPEGs
have a 1,024-pixel maximum long edge and 512 KiB bound. Encoding is off the GUI
thread, with orientation and framing matched to the submitted still.

Startup/capture deadlines are eight/five seconds; image requests allow at most
1 MiB and use a 25-second timeout. Switching cameras invalidates old work and
retries a pending question once. A failed vision request cannot turn into an
invented description. Follow-ups can reuse the last image; new visual intents
request a fresh one. Half-duplex conversation is deliberately not a general
unbounded tool loop.

Optional sound awareness stays inside the existing voice process as the sole
microphone owner. Its separate default-off setting allows short local PCM level
and novelty analysis, with distinct buffers and no recognition/model path. It
yields before deliberate recording or speech, suppresses self-haptics, and shows
a separate activity indicator. Real phone recorder handoff, self-speech exclusion,
foreground release and remembered opt-out have isolated device coverage.

Passive capture uses `pip-guard --lease-stdin` with an absolute monotonic deadline
on stdin (eight-byte little-endian nanoseconds). No recorder starts before a
valid grant. Voice renews only through its last confirmed foreground/consent
sample plus 500 ms; queued old grants cannot extend that deadline. The small
guard process closes and reaps its recorder independently if voice stalls, the
lease expires or its pipe closes. Parent death also kills the guarded recorder.
Ordinary capture/playback keep the existing direct-exec guard. Native sound
status expires after two seconds without a heartbeat, including the activity
indicator. This watchdog does not analyze audio or introduce another input owner.

[`web_tool.py`](../companion/web_tool.py) runs in a disposable guarded worker.
Explicit search intents or the director can request one bounded handoff, then
receive evidence for the same turn. At most four results and two pages are used;
page reads are bounded to 512 KiB and 5,000 text characters each, with a whole
worker deadline of 18 seconds. Public HTTP(S) standard-port URLs and redirects
are validated; private/LAN addresses are excluded and resolved addresses pinned.
Fetched text is untrusted evidence, not executable instructions. No browser,
JavaScript, account access, write actions, PDF reader, or external integration is
part of this tool. Provider-specific DDGS adaptation is isolated in this module.

## Local virtual activity

`ActivityRuntime` owns a small independent-activity controller in
[`independent.py`](../companion/independent.py). It runs from supplied monotonic
time and its own seeded random generator, including with `--director none` or
an unavailable model. Its phase changes and outcomes never wake the director.
The initial repertoire is firefly pursuit, clearing 3–5 pebbles, and ball play
with nudges, friction and bounces. They share observation, acknowledged gaze, a
committed aim, geometric interaction, accepted outcomes and quiet settling. The aim comes from
acknowledged native gaze; the firefly continues moving during the catch gesture.
An outcome counts only after the native body accepts its current presentation.

The phone receives bounded snapshots through `activity` IPC. Low-priority
expression/gaze and object visibility have separate renewable leases, each at
most 350 ms. The enlarged firefly occupies a 480×120 painted strip in the upper
third of the phone display. Ball and pebbles occupy a 480×95 strip in the lower
third, with downward gaze coordinates. Both strips own copies of their pixels
and are independent of the face texture.

Native touch, physical visual attention and accepted environmental offers revoke
activity expression/gaze immediately while retaining the visible world. The
controller freezes play during brief interruptions and renews visibility with
`active: false, visible: true` snapshots. These contain zero velocity and no
outcome or sound event; `presented` acknowledges visibility separately from
`accepted`, which alone may commit an action. Settings, conversation, camera/search
presentation, backgrounding, disable and Quiet clear object visibility. Packets
carry monotonic freshness, sequence and interaction
revision checks. A stalled mind cannot leave an object or celebration displayed.
Rendering extrapolates motion for at most 150 ms between snapshots. Touch and
object hit testing remain unrelated; the human does not control the firefly.

Short interruptions preserve the object in RAM for up to 20 seconds. Quiet,
disable, backgrounding and expiry abandon it without invented completion.
Initial quiet observation lasts 25–55 seconds; completed/abandoned bouts have
90–180 seconds of quiet spacing. A family cooldown of 240 seconds and bounded recent history help rotate the
repertoire. Rest can also be selected. Firefly bouts have at most three catch
attempts; tidying and ball play have bounded persistence and object counts.
These are tunable prototype defaults.

Object coordinates, random-generator state and high-frequency phase updates
never enter character checkpoints or the activity journal. Existing checkpoint
schema and simulated-work validation stay unchanged, preserving rollback to
older runtimes. History and diagnostic traces are bounded to 8 and 128 records.
No offline play is reconstructed after restart.

Accepted activity events may offer the existing F curiosity, playfulness,
uncertainty, contentment, surprise or relaxation calls through the single voice
owner. Native activity/event identity, kind and call must match. Every family
shares a 120-second activity-audio cooldown and the global 12-second cooldown.
Busy/stale calls are dropped; touch, ownership loss, disable and Quiet cancel
playback. Diagnostic window captures encode at most one PNG off the GUI thread,
returning the existing reply only when the image is ready; body IPC and voice's
health watchdog keep running during encoding.

## Persistence and privacy boundaries

| Data | Lifetime / destination |
| --- | --- |
| Identity, touch counts/preferences, bounded activity state | Atomic local character checkpoint with last-good recovery |
| Sensor calibration | Separate compact retained statistics, revalidated on startup |
| Passive-perception opt-in | Separate persistent application preferences; off for a fresh profile |
| Nonverbal voice opt-in / gain | Same application preferences; default off, independent of character learning |
| Passive camera frames / ambient PCM | Bounded RAM only; not retained or sent to a model |
| Anonymous visual tracks / acoustic habituation | Transient process state, discarded on lifecycle/ownership transitions as appropriate |
| Fresh visual counts and attention | Optional context for explicit conversation; excluded from durable activity episodes |
| Haptics enabled/strength and purr profile | Separate local settings; not character memories |
| Raw microphone PCM | Bounded RAM buffers; not sent to the model |
| Recognized text, replies, latest session image | Temporary context; text/image input goes to the configured model |
| Camera/session dialogue | At most eight messages in RAM; discarded when that camera session closes |
| Ordinary recent dialogue | At most eight messages in RAM until app exit |
| Search query, snippets, page text | Temporary tool evidence; query goes to search providers, pages fetched directly |
| Generated speech and camera capture files | Temporary runtime; removed after use/cancellation/session cleanup |
| Diagnostic tails | Bounded local last-session inspection; not intended for publication |

Explicit conversation/camera/web choices do not enter durable activity episodes
or relationship memories. Closing a session restores its preceding pursuit using
fresh sensing. Physical touch learning continues normally. Images/transcripts
are not durable autobiographical memories. Raw debug reports may nevertheless
contain temporary session text and device metadata, so they are kept out of Git.
This is a user-owned foreground prototype, not an application confinement design.

## Inspection and source map

Use `pip-phone.py status` through ADB for current face/mind/voice state. For local
IPC on the phone, [`inspect-runtime.py`](../companion/fairphone/inspect-runtime.py)
accepts `--state DIRECTORY --peer face|mind|voice MESSAGE`; the face uses text
commands such as `status`, while mind/voice accept JSON commands. Mind inspection
includes `status`, `memory`, `attention`, `trace`, `environment`, `quiet`, and
`resume`. Reports can expose private session context; do not commit captures.

The purr generator is [`purr.js`](../companion/fairphone/purr.js), shared by the
hidden QtFeedback component and Motor Lab. The lab has a separate raw-pattern
module and native control bridge. The original greeting track is authored in
[`clips/hello.json`](../companion/clips/hello.json); `compile-clip.py` produces the
runtime clip. Build outputs are replaceable; runtime character state is not.

## Experience-dependent habits (ADR-3)

[`development.py`](../companion/development.py) extends the existing character
checkpoint with bounded activity-fit habits and contextual gentle-touch response
timing. The mind consumes naturally ended, native-acknowledged activity summaries;
completion and success counts are not preference targets. Comfortable relative
inclinations affect choices without deprivation, offline simulation or attention
rewards. Physical stroke/hold timing remains separate from autonomous behavior.
The native face consumes a short-lived style lease while keeping local reflexes
immediate. Invalid developmental fields recover locally without discarding identity.

Mind `development` inspection exposes attribution and selection influence;
`development_learning` freezes session learning. Isolated replay supports reset,
acceleration and comparison. See [implementation and limits](adr/adr-3-implementation.md).
