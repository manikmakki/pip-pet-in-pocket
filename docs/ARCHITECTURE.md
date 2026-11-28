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
strength. Anonymous presence is supported in replay, not implemented as face
identification on the phone. Stale sources become unknown; startup/reconnection
establish a baseline rather than inventing a change.

Thresholds, persistence, novelty, relevance, cooldowns, and habituation determine
attention. The separate environmental episode layer groups darkness, movement,
carrying, and settling; local and model speech share one acknowledgment claim.
Calibration statistics are stored separately and revalidated after restart.

An activity has a goal and compact progress, with at most one suspended pursuit.
The director can start, continue, suspend, resume, finish, or rest; choose event
subscriptions and an optional review deadline; and offer brief expressions.
Requests include wake cause, factual changes, current observations, pursuits,
action results, relevant memories, character context, and capabilities. Decision
summaries are inspectable explanations, not hidden reasoning transcripts.
The scripted director and explicit simulated work remain available for replay;
production does not fabricate completed work.

## Voice, camera, and web ownership

[`voice.py`](../companion/fairphone/voice.py) owns the interactive session, microphone
state, current turn, camera generation, and cancellation. Vosk endpoints streaming
utterances; empty segments cause no model request. Playback/processing closes
capture, followed by a 300 ms settling interval before listening resumes.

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

[`web_tool.py`](../companion/web_tool.py) runs in a disposable guarded worker.
Explicit search intents or the director can request one bounded handoff, then
receive evidence for the same turn. At most four results and two pages are used;
page reads are bounded to 512 KiB and 5,000 text characters each, with a whole
worker deadline of 18 seconds. Public HTTP(S) standard-port URLs and redirects
are validated; private/LAN addresses are excluded and resolved addresses pinned.
Fetched text is untrusted evidence, not executable instructions. No browser,
JavaScript, account access, write actions, PDF reader, or external integration is
part of this tool. Provider-specific DDGS adaptation is isolated in this module.

## Persistence and privacy boundaries

| Data | Lifetime / destination |
| --- | --- |
| Identity, touch counts/preferences, bounded activity state | Atomic local character checkpoint with last-good recovery |
| Sensor calibration | Separate compact retained statistics, revalidated on startup |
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
