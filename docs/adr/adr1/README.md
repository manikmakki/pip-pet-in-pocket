# Pip ADR-1 handoff

Start with ADR-1.md. `voice_f/` contains the seven approved-for-trial reference masters from Sound Lab 004; verified byte-identical to Lab 003 F. `asset_manifest.tsv` records metadata and SHA-256. `F_reference_audition.wav` is the concatenated listening reference, not a runtime asset.

`source/` preserves the original experiment scripts and requires Python, NumPy and SciPy only for offline regeneration. From that directory run `python experiment.py ./regenerated` to regenerate all Lab 004 variants; reference masters are in `regenerated/individual/F_reference/`. The extra variants are experimental only, not runtime requirements. These are original DSP sketches generated with ChatGPT, with no external audio recordings. The project owner confirmed AGPL-3.0 for the sounds on 29 November 2026; the repository's `LICENSE.md` supplies the full terms.

Unchanged runtime copies, their manifest, license and regeneration source live in
[`companion/fairphone/vocal-assets/`](../../../companion/fairphone/vocal-assets/README.md).
The handoff originally included no code changes or device tests; implementation
and validation status are recorded in [the implementation record](IMPLEMENTATION.md).
