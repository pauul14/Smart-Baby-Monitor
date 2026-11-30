# Candidate C4 — short-time spectral patches (DECLARED 2026-11-27, before any C4 feature set, model or score)

Hash of this file: `ml/reports/c4_protocol_declared.json`. Changes after declaration go in "Amendments" with a reason
and may not use validation, dev-evidence or test outcomes.

## Why
HW-10 PCM R2 (Codex, `bca182_pcm_snapshot_r2_20261126/RESULT.md`): at ~30 cm the board's raw audio keeps a
recognisable band-energy pattern of all four quieter cries, but the frozen detector (BMFEAT1 one-second statistics,
2-of-3 at 0.94) alerted on 0/4 quiet and 1/4 standard cries (offline replay). Full-band, the quiet cries are at the
room level (≈ −53.5 dBFS); only in 250–4000 Hz are they ≈ 3–5 dB above it. Two pipeline facts follow:
1. the one-second aggregates (mean/std per band) dilute short cry bursts;
2. the training labeller (c2/sim.cry_labels) requires FULL-BAND window SNR ≥ −3 dB, so cries like these were never
   trained as cry (excluded, −1).

## Front end (unchanged firmware code)
`tools/host/feat_cli.c --frames` → per frame (512-sample Hann, hop 256 = 16 ms) 32 log-mel, log-energy, harmonicity,
f0, centroid, computed by the unchanged `src/audio/features.c` (`bm_feat_frame_logmel`, stateless per frame).

## C4 patch features (stateless; one decision every 16 frames = 256 ms; patch = last 64 frames = 1.024 s)
For the 64×32 log-mel matrix M, log-energy E (64) and harmonicity H (64) of a patch:
- `ref_b` = 13th smallest of the 64 values of band b (≈ 20th percentile; exact order statistic, C-implementable);
- `R = M − ref` averaged over non-overlapping groups of 4 frames → 16 × 32 = 512 values (64 ms resolution);
- H averaged over the same groups → 16;
- spectral envelope: per-band mean of M over 64 frames minus its mean over the 32 bands → 32;
- `e_hi` = 58th smallest E, `e_rng` = `e_hi` − 7th smallest E → 2.
Total 562 inputs. Model: MLP 562→32→1 (ReLU, logistic), sklearn, `select_c2.make_model(32, 0.01)` and
`select_c2.fit` (global positive oversampling, seed 182) — the existing recipe; ≈ 18 k weights (≈ 72 KB float32).
Fixed a priori; no architecture or hyper-parameter search. Training rows (memory limit, laptop has < 1 GB free):
label-1 patches with (patch index + rendition id) % 3 == 0 and label-0 patches with (patch index + rendition id)
% 8 == 0; label −1 never. Every patch is scored for evaluation. Features stored as float16 chunks.

## Data
- **Training/selection:** `train` split only, MINUS the six source groups of the HW-10 snapshots
  (dac:03addcfb…, dac:2294e2b2…, dac:7a864194…, dac:2ee636fb…, esc50:109759, esc50:34119), so the 12 snapshots
  stay group-disjoint from training. Renditions per clip exactly as `ml/c2/build.py` (B0, B1, B2, B3 + broad
  augmentation cry 6 / non-cry 2 / silence 2, same seeds), PLUS (new) a quiet condition **BQ** (active level
  −62 … −56 dBFS, room-noise floor −56 … −52 dBFS, band-limit/reverb as B1/B2) and quiet training augmentation
  `augq` (same ranges; cry 2, non-cry 1, silence 1 per clip).
- **Patch labels:** non-cry renditions 0. Cry renditions from the clean cry component as `sim.cry_labels`, with ONE
  change: audibility is measured in the **250–4000 Hz band** (2nd-order Butterworth band-pass applied to the signal
  and noise components): label 1 if patch cry energy ≥ clip max − 3 nats AND band SNR ≥ −3 dB; 0 if the cry
  component < 1e-4 × its max (padding); else −1 (excluded). B0 (no noise): energy rule only.
- **Validation (sim):** `val` split rendered as B0, B1, B2, B3, BQ (fixed seeds; env noise from val clips). Used once,
  after the freeze, for candidate and frozen baseline on IDENTICAL renditions. (The val split was used for earlier
  C2/C3 comparisons; it is a re-used offline check, not fresh evidence.)
- **Dev evidence:** the 12 HW-10 PCM R2 snapshots (4 quiet cries, 4 standard cries, 2 non-cry, 2 room), scored ONCE
  after the freeze, each from a reset (C4 is stateless per patch). Not used for training, selection or tuning.
- **Never read:** test split, final playlists (`playback_final_next*.csv`), reserved HW-09 validation blocks, the
  reserved ambient holdout, HW-07 outcomes. The frozen baseline (`ml/freeze.py --verify`) is not modified.

## Decision rule and selection (training data only)
Streaming rule: alert if ≥ k of the last n decision scores ≥ t, anywhere in the rendition/snapshot.
Grid: (k, n) ∈ {(3,5), (2,3), (2,4), (1,1)}; t ∈ {0.30, 0.35, …, 0.95, 0.97, 0.98, 0.99}.
5-fold group CV on the train split (fold = sha256(group) % 5, as before). Selection: maximise out-of-fold pooled
playback recall (B1+B2+B3) subject to non-cry FA ≤ 1.2 % pooled playback and ≤ 0.8 % clean (B0); if no point
qualifies, predeclared fallback ≤ 2.5 % / ≤ 1.5 % (reported as not meeting the engineering targets); if none,
C4 fails and nothing is frozen. Tie → stricter rule order above, then higher t. Also require out-of-fold BQ
non-cry FA ≤ 2.5 % and synthetic-silence FA = 0 at the chosen point (if not, the next point by the same key).

## Offline checks (ALL must pass to "clear"; fixed now)
Sim validation, candidate vs frozen baseline (BMFEAT1 windows, 2-of-3 at 0.94) on identical renditions:
- V1 pooled B1–B3 cry recall: candidate > baseline;
- V2 quiet recall (B2 and BQ each): candidate > baseline;
- V3 pooled B1–B3 non-cry FA ≤ 2.5 % and ≤ baseline's; BQ non-cry FA ≤ 2.5 %; silence FA = 0;
- V4 clean (B0) FA ≤ 1.5 % and B0 precision ≥ baseline − 0.02.
Dev evidence (12 snapshots, reported separately: quiet-cry recall, standard-cry recall, overall cry recall, false
alerts on the 4 controls):
- D1 controls (2 room + 2 non-cry): 0/4 alerts;
- D2 quiet cries ≥ 2/4; D3 overall cries ≥ 5/8 (frozen baseline replay: 0/4 quiet, 1/8 overall).
- P1 float32 forward pass (numpy, the arithmetic a C port would use) equals the sklearn probabilities within 1e-4.
Small-n caveat: D1–D3 are four-item checks on recordings from ONE setup; they screen, they do not estimate accuracy.

## If C4 clears
Prepare (do not run) a short hardware evaluation at measured 30 cm and 40 cm with FRESH clips (val-split cry and
non-cry groups never played on the board and not among the 12 snapshots; no test/final clips), ambient trials, a
predeclared alert criterion, and the C4 firmware port with parity tests. Firmware upload only after explicit approval.
The board is OFF with the PCM R2 diagnostic image (b69914bd…) installed.

## If C4 fails any check
Recorded as failed with all numbers; no re-tuning against the validation renditions or the 12 snapshots.

## Amendments
(none)
