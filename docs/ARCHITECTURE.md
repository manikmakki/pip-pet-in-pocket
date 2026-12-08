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

## Native Android implementation (ADR-4, in progress)

The Android host in [`companion/android/`](../companion/android/README.md) reuses
the C++ face through JNI and the platform-neutral
[`core/character.*`](../companion/core/README.md) continuity/development policies.
An Application-owned character session survives Activity/body recreation. Native
mutation belongs to the main thread after worker initialization; observations,
time, timezone quiet status and physical provenance enter through adapters.

The Android checkpoint worker owns a file lock and atomic, fsynced JSON snapshots
with last-good recovery. It keeps the existing version-1 character schema and
ADR-3 subtree. Storage, profile loading and clip preparation run outside the
render/input path. Foreground loss cancels the transient body and requests a
checkpoint; restart retains learned character state without offline experience.

The Android shared core now also owns firefly, pebbles and ball activity. A
portable native presentation adapter keeps renewable object visibility separate
from face/gaze ownership. The draw callback returns a current receipt and observed
gaze; stale, expired or preempted receipts cannot commit actions. Brief physical
attention freezes the visible world, while deliberate UI hides it and background
loss terminates it. Eligible natural outcomes feed the same ADR-3 learner.
Only compact character/development state is checkpointed; worlds remain in RAM.

The shared breathing-purr model runs on its own Android worker. A coalesced
physical stroke input renews a short lease; finite motor requests preserve the
release and continuous-contact bounds. Settings, foreground loss and ordinary
OS vibration policy revoke output. Hardware feel and integrated self-noise
exclusion still require evaluation.

The current Android slice covers character continuity, touch learning, contextual
style, independent play, local face cues, purr, nonverbal output, environmental
light/motion sensing and passive local vision, with separate persistence. An
Application-owned audio worker runs the shared nonverbal policy, approved static
PCM clips and ordinary audio-focus arbitration. Short-lived body/event context
is rechecked before submission; foreground/settings loss can immediately silence
the track, and a new body retains Application cooldowns. Optional sound awareness
now uses this same owner's microphone; deliberate capture/speech must join it in
the remaining implementation.

An Activity-owned sensor worker registers ordinary light/accelerometer listeners
only while foreground and enabled. Coalesced per-source slots bound delivery to
the main-thread environmental/perception runtime. Capture time remains explicit;
receipt time orders factual updates, including marked on-change caches. Lifecycle
generations revoke callbacks and publish disconnected unknowns. A main-thread
timer keeps calibration current independently of face draws; modal Settings blocks
reactions while observations continue. Main delivery/clock gaps invalidate facts
and require fresh revalidation, with no inferred offline episodes.

The Application's separate environmental session owns device-specific robust
baselines and an atomic, file-locked `files/body/calibration.json` store. A hardware
description signature detects body changes. Foreign/corrupt calibration is
preserved and recalibrated without changing character identity. Episode/factual
buffers remain bounded and transient; only version/counter/baselines persist.
Purr motor requests publish a cross-worker self-vibration mask. Accepted local
environmental expressions freeze visible play and revoke stale acknowledgements;
eligible calls use the existing audio owner and consume their claim once. No
environmental event trains character habits.

One Application-owned Camera2 adapter captures bounded foreground front-camera
YUV frames for passive vision. Capture/inference workers share one newest-frame
slot; single-threaded CPU YuNet/palm inference supplies normalized anonymous
geometry to the shared local visual policy. Generation/revision/deadline gates
precede native face leases. Touch and deliberate UI take priority; accepted visual
attention freezes visible play. Anonymous arrival evidence requires observed
absence and fresh confirmation, with offers consumed once by the same audio owner.
Visual tracks remain transient; no camera frames, landmarks or biometric identity
are persisted. Default-off awareness and Android permission are separate gates.
Explicit camera conversation preempts passive capture through this
same coordinator.

The shared acoustic model consumes bounded in-memory 16 kHz PCM and retains only
level/floor, coarse signatures, cooldown and transient habituation. One private
capture component of the audio owner acquires/reads/releases AudioRecord, yielding
before speaker playback and around haptic output. A separate watchdog only stops
that same recorder if foreground/consent or worker-renewal leases expire. Late
buffers are discarded; resumed capture warms a fresh room envelope. The main
thread's separate acoustic reflex actor preserves the original local response
interval across bodies and rejects stale ownership/interaction/provenance. It
cannot identify sounds, infer direction, transcribe, open a model request or
train the character. Default-off sound awareness and Android permission are
separate gates; an amber indicator reflects actual authorized capture.

A separate speech service now owns a lazy offline Vosk C API adapter,
using the unchanged reference English model and bounded batch/stream utterances.
Model bytes are verified in replaceable code cache, independent of character
storage. Monotonic cancellation tokens and checks between decoding blocks reject
old results. Its Application constructs no body or checkpoint owners. The worker has no microphone, speaker, face or learning authority;
deliberate recording joins the existing audio owner. Only a debug, hash-pinned
public fixture can enter the test conversation path.

The same remote speech worker has a local Amy/Piper synthesis adapter, retaining
the original model/data, phoneme/ID mapping and per-sentence normalization with
single-threaded CPU inference. A separately built private eSpeak 1.51 library
retains the original fallback dictionaries, en-us voice and 155 WPM. Voice caches
are independently verified and repairable; native-active cancellation drops
output and never speaks a cancelled request through fallback. The engines return
bounded RAM PCM and have no AudioTrack, microphone or character authority.

A main-thread broker binds the unexported `:speech` service for explicit work.
One request is in flight, with a persistent token for streaming feeds. Binding
epochs, process-instance IDs and body authority reject obsolete callbacks;
large PCM uses a bounded reliable pipe. A remote control thread enforces fresh
foreground leases independently of native engine execution. Settings/Home,
cancellation, death or timeout revoke work and close the worker, without queued
replay on return. The face does not load Vosk, ORT or eSpeak. Both processes share
the app UID, so this is fault containment rather than a security sandbox.
An Activity-scoped `ConversationSession` now coordinates deliberate hold-to-talk,
local recognition, the validated director reply or reference offline fallback, synthesis and owned
speech playback. Capture reuses the sole recorder path with a bounded RAM
utterance, 100 ms minimum and 12-second automatic release. Playback reuses the
audio owner's track/focus path at the original 0.75 speech gain, independently of
nonverbal-call preferences. A separate watchdog can pause that same speech track
when UI/audio-worker authority expires. Native `voice_state` hides play and
revokes old presentation receipts; touch, Settings and foreground loss cancel
the session generation. No conversation PCM/text is persisted. The wider
failure/resource matrix remains open.

The portable `Attention` actor now retains the reference scheduling state machine:
one request/result slot, timeout/stale-result handling, selective/coalesced wakes,
activity suspension/resumption, physical touch reconciliation, bounded action
outcomes and offline-neutral persistence. Hosts can supply an environmental
episode wake with its factual ID, while configured episode sources suppress
redundant raw-sensor wakes. The actor retains temporary conversation history,
explicit camera sessions/prior interests and web provenance; those do not enter
persistent activity episodes. Independent play remains its existing owner.
The application-owned main-thread `DirectorSession` now hosts that actor and
borrows the current face pointer only while its body is alive. It forwards genuine
touch, existing sensor readings/factual episode wakes and fresh anonymous visual
counts; face actions retain the normal arbiter and report actual outcomes.
One model HTTP worker receives copied JSON and posts validated completions back
to the actor. A separate lease guard revokes stale foreground authority. Body
loss unbinds native pointers, pauses timers, clears observations and cancels work;
resume requires fresh observations. Temporary ordinary dialogue survives body
replacement within the process. Compact attention state joins the existing
character snapshot writer; conversation/image/web state is excluded.
Endpoint configuration is atomic and separate from character/body settings.

Activity-scoped `CameraConversation` and `CameraPanel` now manage native preview,
fresh-image intent, one cached RAM photo, camera generations and bounded switch
retry. The shared actor owns temporary camera dialogue and prior-interest
restoration. Photos are passed as matched RAM buffers through the same model
HTTP worker, without filesystem paths or image data in checkpoints/diagnostics.
The existing conversation/speech/output owners deliver replies. Camera session
refreshes do not reassert audio exclusivity during an already playing reply.
The session microphone control pauses capture, resumes a paused session, or
interrupts capture/reasoning/playback and starts a fresh listen. Snapshot errors
carry their individual frame request IDs, so cancelled capture failures cannot
close a newer pipeline. Captured-photo feedback decodes a bounded JPEG copy on
the existing image worker, then displays the selected frame briefly in a native
ImageView. Pending and displayed images are fenced by session/generation/frame
authority; no preview bitmap cache is kept. An explicit BitmapDrawable avoids
ImageView's reusable setImageBitmap cache, and displayed bitmaps are detached
rather than manually recycled while Android may still reference a display list.
The speech service explicitly clears each received request Bundle after field
extraction: Android's lazy parcel can otherwise retain a duplicate pipe writer
and prevent EOF on consecutive PCM transfers.

Camera follow-up listening feeds the same remote Vosk stream from the sole audio
owner through one bounded 12-second utterance PCM ring. Main drains up to 250 ms per request;
there is no queue of Handler messages carrying microphone blocks. Hardware
timestamps reject delayed microphone input; foreground revocation clears the
queue. A slow decoder can consume the authorized utterance backlog within the
existing 12-second capture plus 15-second recognition budget. A recognized segment first stops
AudioRecord and ends the recognizer stream, then submits the text to the existing
camera/director route. Empty segments resume after 50 ms; completed playback
resumes after 300 ms. Microphone pause cancels the current pipeline and generation;
failures require another gesture. Camera readiness, permission, foreground and
body authority gate every restart. Raw PCM remains transient and local.
Camera lease snapshots read their renewed timestamps before the comparison clock;
passive microphone checks read their current authority before sampling time. This
avoids treating a concurrent renewal as a negative-age expired lease, while
retaining the 500 ms guard bounds.
Passive detector cleanup carries the failed frame's original owner/generation.
It clears only matching observations and closes only that still-current passive
camera owner; it cannot revoke a later explicit session. Unavailable markers
advance monotonically. A failed detector disables passive acquisition until
relaunch while leaving explicit camera/voice operation independent.

Android web uses that same actor's one-search explicit-turn handoff, with native
provider/page adapters and an in-window source panel. One tool worker owns a
bounded pair of provider workers and an independently guarded 500 ms foreground
lease; the whole lookup has an 18-second deadline. Page sockets pin a validated
public DNS answer while retaining original-hostname TLS verification, and every
redirect is checked again. Pages are bounded text with no scripts, cookies or
subresources. Temporary provider cookie sessions remain separate from pages.
The parser consumes bounded input with depth/cancellation checks. Query, page
text and source presentation remain transient, outside character checkpoints
and content-free diagnostics. Only a deliberate source tap opens a browser.

The preceding complete service map describes the Fairphone reference. Remaining
Android tuning, lifecycle/resource coverage and migration work is tracked in the
[full parity ledger](adr/adr-4-implementation.md).
