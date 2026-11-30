# C7 — C6 combination plus a small set of YAMNet class scores (DECLARED 2026-11-29, before any new class score is computed)

Hash: `ml/reports/c7_protocol_declared.json`. Offline laptop development screen. ONE candidate, run ONCE.

## Seen before declaring
C6 protocol, development and check results; Codex `results.json`, `confirmation_diagnostic.json`,
`excerpt_supervision_diagnostic.json` and `screen.py` (`bca182_context_screen_20261129`); Codex's 40 cm annotation,
which also lists the corrected live alert counts. The development groups have been used by C6 and by Codex's
screens, so a pass here is a development result, not independent evidence.

**Check-set leakage found.** Codex's seven triple-weighted "confuser" categories are exactly the categories behind the
C6 combination's clean false alerts on the spent check set. The published strongest-window result uses those weights, so it is
kept for comparison and flagged. The C7 candidate uses no category weights. Its classes cover only the five kinds of
sound the user named. Laughter and creaks were also C6 check failures, so the C6 check set can never confirm C7.

## Data
- The 1,075 eligible C6 development groups (148 cry, 927 non-cry), one clip each, with the same excerpts, `clean` and
  simulated `quiet` conditions, three windows (starts 0, 7680, 15360) and label-blind gain min(10^1.5, 0.98 / window peak).
  Each clip is rendered again. Its 72 features per window and its YAMNet cry scores must EQUAL the C6 cache, else STOP.
- Never read: C6 check scores (`check_*.jsonl`) or check audio, `test` split, final playlists, HW-07 outcomes, HW-09
  validation, the ambient holdout and `features_test.npz`. No board recording is used. The four planned non-cry
  snapshots at 40 cm are invalid (cry playback continued into the block; the transition time is unknown). They are
  counted neither as non-cries nor as extra cries.

## Candidate
L2 logistic regression per window, C = 0.1, class-balanced, clean and quiet pooled, target = clip label, inputs
standardised on the fitting groups. Ten inputs:
- C6's two: frozen-detector logit (clipped at 1e-6) and YAMNet "Baby cry, infant cry" logit (clipped at 1/512).
- Eight YAMNet class logits (clipped at 1/512): Crying, sobbing; Whimper; Speech; Laughter; Baby laughter; Cat; Meow;
  Creak. Only these classes and the cry class are saved. There is no veto and no sign constraint.
The alert rule is C6's: at least 2 of 3 windows reach the threshold.

## Splits (identical for every arm: Codex's `screen.py` folds)
fold = sha256("context-screen:" + group) % 5. For each outer fold k: fit on three folds, set the threshold on fold
(k+1) % 5, score fold k. Threshold = lowest one within floor(n × cap) false alerts in BOTH conditions on the threshold
fold (caps 1.5 % clean, 2.5 % quiet). Counts are pooled over the five scored folds.

**Frozen-detector input.** The real frozen model trained on these clips, so its scores are replaced by refits of its
recipe (as in C6) that see neither fold k nor the fold of the clip being scored. Every refit trains on three folds, and
one refit scores both the threshold fold and fold k. Fold k is never used for fitting or threshold setting. Known
approximations: refits see about 60 % of the data (C6: 80 %); refits that supply the combination's fitting inputs may
train on the threshold fold; augmented training clips may contain noise from a held-out ESC-50 training clip.

## Arms
| arm | definition | role |
|---|---|---|
| `candidate` | above | the only arm that can advance |
| `c6` | C6's two inputs and recipe (C = 1), 2-of-3, refitted on these splits | comparison |
| `strongest` | Codex `weighted_context` (YAMNet cry + 72 features, no frozen input) with highest window; must reproduce Codex's `best_only` counts and thresholds (within 1e-6), else STOP | comparison, check-informed weights |
| `strongest_unweighted` | the same with weight 1 | reference |
| `c6_strongest`, `candidate_strongest` | the same window scores with the highest-window rule | reference |

References show whether a change comes from the inputs or from the alert rule. They cannot advance.

## Screen (ALL four required, pooled counts)
Quiet cries ≥ 60 % (≥ 89/148); clean cries ≥ 85 % (≥ 126/148); clean false alerts ≤ 1.5 % (≤ 13/927); quiet false
alerts ≤ 2.5 % (≤ 23/927). Reported for every arm: counts, Wilson 95 % intervals and false-alert categories. Also
reported: paired quiet-cry differences of the candidate against `c6` and `strongest` (exact McNemar, descriptive), and
the candidate's standardised coefficients per fold. "Best result" = most quiet cries among arms within both caps
(ties: more clean cries, then fewer false alerts). It is descriptive and does not advance an arm.

## Independent check
Not available. Manifest and file-name inventory only (no audio opened): all 1,778 manifest groups are in train, val or
test. C6 used every eligible val group except the 20 HW-09 validation source groups, and test is reserved. Outside the
manifest there are 190 unused DonateACry app-install groups (375 files) in the uncurated uploads, with unverified labels.
There are NO unused non-cry source groups (all 26 local LibriSpeech speakers are in the manifest). False alerts
therefore cannot be checked independently, and no independent check will be run.

## Afterwards
- **Pass:** freeze with C6's selection procedure on all development groups, with no other change. The result stays
  "development screen passed, not independently confirmed". No board work.
- **Fail:** record the result and stop. Nothing is frozen.
In both cases: no retuning, second candidate, recording, playback, upload or Git action.
