# ADR-1 implementation and validation

29 November 2026. Base revision: `b1494ad`. The experimental build is installed
on the tested Fairphone 4 / Ubuntu Touch 24.04-1.6 target. The owner accepts the
current reactions and comfortable petting-call volume. Formal measurement
closeout remains open in [ADR-1](ADR-1.md); this record does not claim every
acceptance checkbox is complete.

Fresh profiles default to voice off. The owner's installed profile has voice on,
Clear selected, the existing passive camera/sound opt-ins active and the tuned
breathing purr retained. Character, calibration and sensor/purr preferences were
preserved through installation and the final gain patch.

## Implemented behavior

| Context | Call and selection |
| --- | --- |
| First real petting stroke in a held contact | Contentment alongside existing expression/haptics; synthetic gestures cannot trigger it |
| Validated sustained brightening | Curiosity only after the associated face expression is accepted |
| Anonymous face arrival | Recognition after 10 seconds of valid face-free frames, then 1 second of confirmed face presence and accepted gaze |
| Validated unusual dynamic movement/pickup | Surprise only after the existing calibrated episode produces an accepted surprised expression |

Startup, camera restart and unknown frames do not count as face absence. Brief
face loss, routine return glances, track-ID churn and hand attention cannot
produce repeated greetings. Hand attention consumes an arrival opportunity
quietly. Ordinary rotations, haptic-only acceleration peaks, carrying and
settling do not produce additional surprise calls. No sensor thresholds,
identity recognition, camera sampling or inference path was added.

All automatic English outside deliberate hold-to-talk/camera conversation is
suppressed, including when experimental voice is off. Mind consumes unmapped
remarks silently, the model schema requires `ambient_reply=null`, and voice
rejects legacy ambient senders. Explicit conversation retains Piper/eSpeak.
Playfulness, uncertainty and relaxation are packaged without behavioral hooks.

## Playback, controls and final tuning

`VoiceService` remains the sole microphone/audio owner. A separate guarded
`paplay` handle plays the calls without using speech files, speech UI or a model.
Only one call may play; stale/busy offers are dropped with no queue. Capture,
speech, sessions, settings, quiet, backgrounding and shutdown retain priority.
Missing assets/backend/policy degrade to silence; parent-death guards bound
worker lifetime.

| Setting | Final value |
| --- | --- |
| Voice enabled on a fresh profile | Off; independent persisted application preference |
| Low / Gentle / Clear setting | 0.10 / 0.20 / 0.35 linear gain basis |
| Effective contentment gain | 1.5× setting, capped at 0.50: 0.15 / 0.30 / 0.50 |
| Environmental/arrival gain | Half the setting: 0.05 / 0.10 / 0.175 |
| Surprise cycle: pitch / gain multiplier | Original / 1.00; −0.5 semitones / 0.75; +0.5 semitones / 0.90 |
| Maximum effective gain | 0.50 |
| Global inter-call cooldown | 12 seconds |
| Petting / environment / arrival cooldown | 30 / 90 / 120 seconds; curiosity and surprise share environment |
| Physical/arrival / environmental offer expiry | 400 / 500 ms |
| Quiet refresh / lease | 300 ms / 1 second; expired policy silences |
| Playback deadline | WAV duration + 1 second |
| Microphone settling after actual output | 300 ms |

Gains are converted through libpulse's `pa_sw_volume_from_linear`, not multiplied
directly into PulseAudio's nonlinear integer scale. Streams use Ubuntu Touch's
`multimedia` role. An initial mapping bug applied −41.94 dB for intended gain
0.20; the corrected stream measured −13.98 dB. The owner also identified a room
heater masking the low contentment call. Its final Clear boost from 0.35 to
0.50 is about +3.1 dB; the owner confirmed real petting is now comfortable.
These are software levels, not calibrated sound-pressure measurements.

Passive sound capture closes before output and resumes after settling. PTT
starts capture immediately; after a call, up to 9,600 initial PCM bytes (300 ms
at 16 kHz mono s16) are excluded from recognition to reject residual output.
Immediately spoken leading words may be trimmed. No-op cancellation and quiet
heartbeats do not extend this exclusion or suppress existing passive awareness.
Physical tail/exclusion quality remains a follow-up.

## Assets and provenance

All seven supplied F masters and runtime copies match `asset_manifest.tsv`:
mono 16-bit PCM, 44.1 kHz, with unchanged reference bytes. The owner approved
AGPL-3.0 for these ChatGPT-generated DSP sketches; no external recordings or
third-party sound assets are included. Full license, metadata and original DSP
source accompany the runtime. NumPy/SciPy are needed only for optional original
Sound Lab regeneration.

After physical speaker trials, the owner requested slight volume and pitch
variation together for surprise. Two separate derivatives at −0.5/+0.5 semitones
are generated offline by `vocal-assets/source/surprise_variants.py` using Python's
standard library and linear interpolation. Pitch/duration change together:
0.32939/0.31088 seconds versus the 0.320-second original. No gain or EQ is baked
into the derivatives; their separate hashes, original-master hash, method and
license are recorded. They add about 56 KiB and no phone DSP dependency.

The assembler verifies all nine hashes, PCM metadata and derivative provenance,
then packages `assets/vocal/` with notices/source and no bytecode caches.
Original masters remain in `docs/adr/adr1/voice_f/`; the concatenated audition
reference is retained in the handoff but excluded from the runtime.

## Verification

Final workstation checks passed **20 suites / 261 Python checks**, both Node purr
suites and both native executables. This includes 25 vocal policy/ownership
checks, 39 voice IPC checks, 8 arrival-policy cases, sensor-to-call suppression,
model ambient restrictions, asset corruption/provenance rejection and exact
surprise-derivative regeneration. The portable checker passed all 11
deterministic replays plus isolated service/persistence checks. The ARM64 build
passed with warnings treated as errors.

```sh
python3 companion/test-all.py
python3 companion/fairphone/check-runtime.py --output /tmp/pip-runtime-smoke.json
sh companion/fairphone/build-phone.sh
```

The last full isolated Fairphone candidate passed **35 checks** with an
unreachable model: actual playback, offline variant integrity, defaults/settings
persistence, cooldowns, passive microphone exclusion, PTT/disable/quiet/background/
camera preemption, explicit Piper playback and protected-state preservation.
The final contentment-only gain change subsequently passed 25 vocal and 39 voice
IPC checks and the owner's real petting audition; the full 35-check device runner
was not repeated for that small gain adjustment.

That isolated run's three-second baseline was 59.99 fps / 16.87 ms frame p95;
a 1.55-second contentment window was 59.97 fps / 16.75 ms p95. It met the declared
short-trial tolerance of at least 57 fps and no more than 2 ms extra frame p95.
During the audio window, face CPU was 79.25% and voice CPU 2.58% of one core;
RSS was approximately 134.1 / 190.7 MiB. Passive sound capture paused for output,
so this is not an isolated audio-overhead estimate, power measurement or thermal
study. Post-final-gain real-petting inspection reported 17.19 ms frame p95.

| Physical trial | Observation and limit |
| --- | --- |
| Controlled docked departure/return | Valid empty frames armed arrival; 1 vision offer, 1 accepted native gaze/forwarding, 1 completed recognition at gain 0.175; owner heard it. Subsequent gaze/hands/brief face loss did not repeat it. |
| Unusual movement | One calibrated episode (0.88 g peak, 1.11 s evidence), one completed surprise at gain 0.175; owner heard it. Carrying/settling did not repeat it. This audition used the original surprise master. |
| Final real petting | One physical offer and completed contentment at gain 0.50; owner confirmed comfortable volume. Breathing purr reported no fault. |
| English conversation | Owner confirmed audibility; isolated offline fallback completed real Piper playback. Physical microphone interruption/leading-word quality is not established. |

Arrival confirmation-to-player-spawn measured 51.13 ms, surprise's accepted-
episode-to-spawn 55.26 ms, and final petting-to-spawn 28.74 ms. These boundaries
exclude speaker/compositor latency; surprise also excludes sensor persistence.
They are **not acoustic event-to-sound measurements**. The first uncontrolled
arrival report was not accepted as evidence because counters showed zero calls;
the controlled follow-up above provides the actual proof.

For repeatable phone checks, use a separate assembled candidate with quiet hours
disabled only in that candidate's `personality.json`. Stop normal Pip through the
existing control script, copy the test runner to the candidate, then run on phone:

```sh
python3 /path/to/candidate/test-vocal-phone.py --root /path/to/candidate \
  --output /tmp/pip-vocal-proof.json --restore-installed
```

The runner uses temporary character/preferences and direct expiring IPC offers;
it does not pretend those offers are physical petting. Passive camera/mic checks
require the existing corresponding production opt-in. Capture trials are
cancelled before transcription; no PCM/camera images are retained. A settings-
only screenshot is captured for layout review. Normal Pip is restored afterward.

Runtime replacement retains a previous runtime for rollback; the final gain
patch also retains the previous voice module locally. Tested/installed code and
all assets were checked by hash. Raw reports, diagnostic tails and settings
screenshots remain ignored under `local-artifacts/evidence/adr1-voice/`; they
are not publication artifacts. No private model configuration, character state,
recordings, downloaded dependencies or build outputs belong in this commit.

## Remaining closeout

The owner accepts the reactions and comfortable final purr level. No additional
calls are required for the experimental slice. The ADR's remaining unchecked
items stay open:

- Physical hold-to-talk/camera interruption for self-echo and clipped first words.
- Actual acoustic onset/tail measurement and paired touch/resource follow-up;
  current frame-pacing evidence is short and scoped.
- Short voice-off/on desk comparison and longer listening comfort, particularly
  the new surprise derivatives. Independent listeners are optional follow-up.

The existing 22:30–08:00 quiet hours remain in the configured personality timezone.
