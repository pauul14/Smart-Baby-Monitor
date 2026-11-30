# Candidate C5 — C4 patches + one-second context + fold-internal hard negatives (DECLARED 2026-11-27, before any C5 feature, model or score)

Hash: `ml/reports/c5_protocol_declared.json`. C4 stays FAILED (`ml/c4/PROTOCOL.md`, `ml/reports/c4_cv_diag.json`).
Changes after declaration go in "Amendments" with a reason and may not use validation, dev-evidence or test outcomes.

## Why
C4's level-normalised patches recovered simulated quiet cries (out-of-fold BQ recall 0.58 at 3-of-5 @ 0.99) but 4–5 %
of non-cry patches scored ≥ 0.99, mostly voiced/harmonic sounds (speech, cat, siren, hen, sheep, bells), so no rule
point met the false-alarm caps. C5 changes two things and nothing else:
1. **Context inputs:** the existing one-second BMFEAT1 statistics (72 values, `src/audio/features.c` `finalize`
   definitions) computed over the SAME 64 frames as the patch, appended to the 562 C4 inputs → 634 inputs. They are
   inputs only: there is NO mandatory gate by the old detector (that would discard the quiet cries C4 recovers).
   Computed in numpy from the frame outputs (mel mean minus band-average level, mel std, log-energy mean/std,
   high/low voiced fractions with harm > 0.6 and log-energy > −12, mean harm, mean flux, centroid/8000, active-frame
   fraction within 4.605 nats of the maximum). A test checks them against the C extractor on aligned windows.
2. **Hard negatives, mined inside each fit's own training groups only:** the fit's training groups are split in two
   halves (sha256("c5inner:" + group) % 2). An inner model (C5 inputs, C4 recipe, C4 row rule) is fitted on each half
   and scores every label-0 patch of NON-CRY renditions in the other half. Hard negatives = those with inner score
   ≥ 0.5 that are not already training rows; the N_HARD = 15 000 highest (ties: lower index) are added once to the
   fit's training rows. For an outer CV fold, the fold's held-out groups are never used for mining; the final
   (freeze) fit mines over the whole training set the same way. The C4 categories list is NOT used for selection
   (it was computed over all folds); the mined composition is reported.

## Unchanged from C4
Front end (`feat_cli --frames`, unchanged firmware code), the 562 patch features, decision hop 256 ms, band-limited
quiet-cry labels, renditions and seeds (train split minus the six HW-10 source groups; B0–B3, BQ, aug, augq), C4
cached patches reused (re-render only to compute the context; each re-rendered rendition must reproduce its cached
patches, else STOP), regular row rule (label 1 every 3rd, label 0 every 8th), model MLP →32→1 alpha 0.01 with
`select_c2.make_model` and global positive oversampling (seed 182), 5-fold group CV (sha256(group) % 5), rule grid.

## Selection (training data only)
Caps as C4: playback FA ≤ 1.2 % and clean FA ≤ 0.8 % (primary), else ≤ 2.5 % / ≤ 1.5 % (fallback, reported as not
meeting targets); and BQ non-cry FA ≤ 2.5 %, synthetic-silence FA = 0. Among qualifying points: **maximise
out-of-fold quiet-cry (BQ) recall**, then pooled playback recall, then stricter rule order {(3,5),(2,3),(2,4),(1,1)},
then higher threshold. If no point qualifies, C5 FAILS: nothing frozen, sim val and the 12 snapshots NOT scored.

## Offline checks (only if frozen; ONCE; identical to C4's V1–V4, D1–D3, P1)
Sim val (renditions identical to C4's val build; frozen baseline BMFEAT1 2-of-3 @ 0.94 on the same renditions):
V1 pooled B1–B3 recall > baseline; V2 B2 and BQ recall each > baseline; V3 pooled playback FA ≤ 2.5 % and ≤ baseline,
BQ FA ≤ 2.5 %, silence FA = 0; V4 clean FA ≤ 1.5 % and B0 precision ≥ baseline − 0.02.
12 HW-10 snapshots (from reset, context from the snapshot's own frames): D1 controls 0/4 alerts; D2 quiet cries ≥ 2/4;
D3 cries ≥ 5/8. P1 numpy float32 forward pass = sklearn within 1e-4. Reported separately: quiet-cry recall,
standard-cry recall, overall cry recall, false-alert counts.

## Data never read
Test split, final playlists, HW-09 validation blocks, reserved ambient holdout, HW-07 outcomes. Frozen baseline unchanged.

## If C5 clears
Prepare (not run) a short board comparison (C5 vs frozen baseline) at measured 30 and 40 cm with fresh clips
(val-split groups never played on the board, not among the 12 snapshots, no test/final clips), ambient trials, a
predeclared criterion and a firmware port plan with parity tests; any upload only after explicit approval.
## If C5 fails
Report and stop. No re-tuning.

## Amendments
(none)
