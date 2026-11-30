# C6 — calibrated combination of the frozen detector and Google YAMNet (DECLARED 2026-11-29, before any C6 clip is scored)

Hash: `ml/reports/c6_protocol_declared.json`. Laptop comparison only. ONE combination; no second attempt on this data.
Seen before declaring: Codex's `scores.jsonl`, `results.json`, `cat_followup.json`
(`bca182_pretrained_benchmark_20261129`). The harness reproduced all 144 published frozen and YAMNet scores exactly.

## Two corrections to the benchmark design
1. **Training overlap.** All 128 benchmark and cat-follow-up clips are in the `train` split that fitted the frozen
   detector, so its scores there are in-sample. The check therefore uses `val` groups, which did not fit its weights.
   Residual optimism for the frozen detector: `val` selected its architecture and its 0.94 threshold.
   On development clips the frozen scores come from **out-of-fold surrogates**: the frozen recipe (`ml/train.py`,
   MLP 32, alpha 0.1, seed 182, same cached features and oversampling) refitted without each fold's groups. They are
   used only to calibrate. The check always uses the real frozen model. Known approximations: surrogates see 80 % of
   the data, and augmented training clips can contain noise taken from a held-out ESC-50 training clip.
2. **Gain.** The benchmark gave YAMNet +30 dB on "quiet" and 0 dB on "clean" clips, which needs the condition label.
   C6 uses one label-blind rule per window: gain = min(10^1.5, 0.98 / window peak). The benchmark setting
   (label-dependent gain, threshold 1/256) is reported on the check as a reference only.

## Clips
One clip per source group: the first eligible clip in the benchmark's hash order. Excerpt = its loudest 2.1 s, at
least 2.1 s long, peak ≥ 1e-4. All non-cry categories are used because the caps were defined on the full mix. The
benchmark's six categories (speech, dog, cat, siren, hen, footsteps) are also reported. Conditions are unchanged:
`clean` as is; `quiet` = `sim.render` at −64…−59 dBFS over a −66…−61 dBFS floor, seeded by clip id.
- **Development:** all eligible `train` groups (including the 128 seen) minus the six HW-10 snapshot source groups.
- **Check:** all eligible `val` groups except the 20 HW-09 validation source groups. No group is in both sets. Some
  check cries were played in the spent v30f capture and in earlier simulated validation; the check is separate from
  C6 development but is not brand-new audio.
- **Never read:** `test` split, final playlists, HW-09 validation captures and their source groups, the reserved
  ambient holdout, HW-07 outcomes, HW-10 recordings, `features_test.npz`.

## Same audio windows
Three windows start at 0, 7680 and 15360 samples (the benchmark's YAMNet grid). At each start the frozen extractor
and model use 16640 samples; YAMNet uses the first 15600 of the same samples. An excerpt alerts when at least 2 of
3 windows reach the threshold (benchmark `window_score`).

## Arms
| arm | definition |
|---|---|
| `frozen` | frozen detector as deployed: 1.024 s hop, 2-of-3, 0.94 (two windows per excerpt, so both must pass). Reference |
| `frozen_shared` | frozen detector on the shared windows, 0.94 |
| `frozen_cal` | frozen detector on the shared windows, threshold from development |
| `yamnet` | YAMNet "Baby cry, infant cry" on the shared windows, threshold from development |
| `either` | `frozen_shared` alerts OR `yamnet` alerts |
| `combo` | logistic regression per window on [frozen logit, YAMNet logit] (clipped to 1e-6 and 1/512; standardised; C = 1; class-balanced; clean and quiet pooled; target = clip label), then 2-of-3; threshold from development |

## Selection rule (development groups only)
Five group folds (sha256(group) % 5). The combination is fitted on four folds and scores the fifth. Every
"threshold from development" is the lowest one whose false alerts stay within floor(n × cap) in BOTH conditions
(caps 1.5 % clean, 2.5 % quiet; benchmark `choose_threshold` logic), using out-of-fold scores for `frozen_cal` and
`combo`. The combination is then refitted on all development windows. Coefficients and thresholds are saved and
hashed (`ml/reports/c6_frozen.json`) BEFORE any check clip is scored. The check then runs ONCE, whatever the
development result is.

## Success on the check (ALL required)
- **S1** `combo` false alerts ≤ floor(n × cap) in clean AND in quiet.
- **S2** `combo` quiet recall beats `frozen`, with exact one-sided McNemar p ≤ 0.05 on the same quiet cries.
- **S3** `combo` finds at least 2 more quiet cries than every other arm that meets S1 itself.
- **S4** `combo` clean detections ≥ `frozen` clean detections − 1.
Reported for every arm and condition: cries detected, false alerts, Wilson 95 % intervals, and false alerts in the
six hard categories. With about 20 check cries, only a large improvement can be confirmed.

## Afterwards
If ALL pass: declare separately and test whether a compact model can learn the combined scores and fit the RT-Spark
RAM and timing budget. If ANY fail: record the result and stop. No retuning, distillation, capture, playback,
upload or Git action.
