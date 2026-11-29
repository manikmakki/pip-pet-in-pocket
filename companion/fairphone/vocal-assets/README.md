# F nonverbal voice masters

These seven WAVs are unchanged copies of the approved Sound Lab 004
`F_reference` masters in `docs/adr/adr1/voice_f/`. The supplied hashes also
identify the Sound Lab 003 F reference. They are mono 16-bit PCM at 44.1 kHz;
no conversion, normalization, pitch change or looping is applied for packaging.
`manifest.json` records their hashes, format, duration and supplied peak levels.

The sounds and DSP scripts were generated with ChatGPT during Pip's original
Sound Lab experiments. They contain no external audio recordings or third-party
sound assets. The project owner confirmed the repository's **AGPL-3.0** license
for these assets on 29 November 2026. The full license is in `LICENSE.txt`.

`source/` retains the original Python DSP scripts. Offline regeneration requires
Python, NumPy and SciPy: from that directory, run
`python3 experiment.py ./regenerated`; F masters are written under
`regenerated/individual/F_reference/`. These dependencies are unnecessary for
phone playback. The assembler verifies the masters and copies this directory
to `assets/vocal/`, including provenance, license and regeneration source.

The concatenated audition file and tuned experimental variants are excluded
from the runtime. Packaging all seven references does not enable all seven
behavioral mappings. The initial trial uses bounded contentment and curiosity;
the subsequent docked-arrival slice adds recognition after accepted face gaze.
Validated unusual movement adds surprise. After the owner requested slight
volume and pitch variation together, two derivatives were prepared offline:
`04_surprise_low.wav` (−0.5 semitones, 0.329 s) and `04_surprise_high.wav`
(+0.5 semitones, 0.311 s). The original `04_surprise.wav` stays unchanged.
`manifest.json` separately lists their hashes, transformation, original-master
hash and owner request. All retain AGPL-3.0.

Run `python3 source/surprise_variants.py [OUTPUT_DIRECTORY]` to regenerate the
derivatives with Python's standard library. Linear interpolation changes pitch
and duration together, with no EQ or gain baked into the files. Playback cycles
original/low/high at gain multipliers 1.00/0.75/0.90; no live DSP is added.
