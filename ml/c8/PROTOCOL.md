# C8 — clip-level scorer for quiet misses after a strong window (DECLARED 2026-11-30, before any C8 score is computed)

Hash: `ml/reports/c8_protocol_declared.json`. Offline, development only. ONE variant, run ONCE, no grid and no fallback.

## Seen before declaring
The C6, C7 and Codex results listed in the C6 and C7 protocols, including the corrected live alert counts, and the C7
report. These development groups have now been used by C6, Codex's screens, C7 and C8, so even a pass is PROVISIONAL.
Nothing about the reference's missed clips was examined beyond the counts in C7.

## Data
- Cached inputs only: the 1,075 C6 development groups (148 cry, 927 non-cry) from `ml/data/c6/dev_*.jsonl`, the files
  hashed for C7. Each group has `clean` and simulated `quiet` audio, three windows (starts 0, 7680, 15360), the
  YAMNet cry score with label-blind gain, and the 72 BMFEAT1 features. C7 had already matched these against
  re-rendered audio exactly. No audio is opened. The frozen-detector scores, C7's eight class scores, category weights
  and condition labels are not model inputs. Clean and quiet audio use the same inputs, model and threshold.
- Never read: Codex's fresh non-cry set (`bca182_fresh_eval_20261130`; only `cry_review_queue.json` in that folder was
  opened, for the separate source research), C6 check files, the `test` split, final playlists, HW-07 outcomes, HW-09
  validation, the ambient holdout, board recordings and `features_test.npz`.

## Splits (same folds as C7)
fold = sha256("context-screen:" + group) % 5. For outer fold k: fit on three folds, set the threshold on fold
(k+1) % 5, score fold k. Both conditions and all windows of a group stay together. Neither the threshold fold nor
fold k is used to fit either stage.

## Arms
**Window model (both arms):** Codex's unweighted context model (`fit_context`, weight 1: YAMNet cry logit + 72
features, L2 logistic regression, C = 0.1), giving p1, p2, p3 for the three windows.

**`reference`:** highest of p1–p3 (C7's `strongest_unweighted`). It must reproduce C7's alert for every clip and C7's
thresholds (within 1e-9), or the run STOPS.

**`candidate`:** L2 logistic regression with one row per clip and condition. C = 0.1, class-balanced, inputs
standardised on the fitting rows, clean and quiet pooled, and the clip label as target. It uses the window logits
(p clipped at 1e-6). m is the strongest window (first if tied). Its neighbours are the adjacent windows: one at either
end, two in the middle. The 14 inputs are:
1. the strongest window's logit;
2. the highest neighbour logit;
3. the mean logit of the two windows other than m;
4. to 11. the measured features of window m: mean log-energy, log-energy spread, high-pitch voiced fraction, low-pitch
   voiced fraction, mean harmonicity, mean spectral flux, spectral centroid, active-frame fraction (BMFEAT1 64–71);
12. to 14. window m minus the mean of its neighbours, for mean log-energy, high-pitch voiced fraction and mean
    harmonicity.

Its fitting rows need window scores from a model that did not see their group. Within the three fitting folds, the
window model is fitted on two folds and scores the third, in rotation. A window model fitted on all three folds then
scores the threshold fold and fold k. Known approximation: the scorer is fitted on scores from two-fold window models
but applied to scores from three-fold models. The threshold is set on three-fold scores, like the ones it is applied to.

**Threshold (both arms):** the lowest threshold with at most floor(n × cap) false alerts in BOTH conditions on the
threshold fold (caps 1.5 % clean, 2.5 % quiet). This is C7's `cut_for`.

## Decision (pooled counts)
- **Gates, ALL required:** clean cries ≥ 126/148, quiet cries ≥ 89/148, clean false alerts ≤ 13/927, quiet false
  alerts ≤ 23/927.
- **Improvement:** the candidate stays within both false-alert limits and the clean-recall limit AND finds more quiet
  cries than the reference (82/148). If not, the variant is **skipped**: nothing is frozen, and it is not proposed
  for the fresh set. An improvement that misses a gate is recorded but is also not frozen.
- **Reported for both arms:** counts, Wilson 95 % intervals, false-alert categories, counts by fold and thresholds. Also
  reported: paired cry gains and losses, paired false-alert changes, and the candidate's coefficients per fold.
  Paired p-values are not used because the two arms can have different false-alert rates.
- **Target subset (descriptive):** quiet cries the reference missed although their highest window had p ≥ 0.5 from the
  reference's window model for that fold. Reported: the subset size, how many the candidate finds, and how many
  non-cry quiet clips also had p ≥ 0.5 without a reference alert, with the candidate's alerts among them.

## Afterwards
- **All gates and the improvement pass:** freeze only this variant in a separate, hashed step before any fresh clip is
  scored. The threshold comes from five-fold out-of-fold scores on all development groups, with the same nested steps
  inside each set of fitting folds. Both stages are then refitted on all development groups. Status: PROVISIONAL.
- **Otherwise:** record the result, freeze nothing and stop.
- No second variant, retuning, new YAMNet run, playback, recording, board work, upload or Git action.
