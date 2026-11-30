# C9 protocol: truncated pretrained YAMNet with a small cry head (DECLARED 2026-11-30, before any C9 feature or score)

Hashes: `ml/reports/c9_protocol_declared.json`. One candidate, one screen, offline. If it fails, stop: no retuning.

## Why this is different
- C4, C5 and the compact BMFEAT1 student were all trained **from scratch** on about 150 cry groups. C4/C5 found quiet
  cries but had too many false alerts on voiced sounds. The student (iter640, distilled two-hit) kept false alerts low
  but found only 63/148 quiet cries. Distillation can pass on YAMNet's *scores*, not its *features*.
- C6, C7, C8 and Codex's context screen used YAMNet only through its final **class scores** and need the whole
  4.1 MB model, which cannot fit on the board.
- C9 keeps the **first eight blocks of YAMNet as a fixed feature extractor** (`google.tflite` up to tensor 77). They were
  pretrained on AudioSet and are already int8. Only a logistic head is fitted to our data. No earlier round used
  YAMNet's internal features.
- The YouTube logs show the board scores one **non-overlapping 1.024 s** window at a time. The older screens used a
  480 ms hop, so they scored three windows per 2.1 s excerpt. The board gets two. C9 uses the board's cadence from the
  start.

Seen before declaring: the iter640 report and plan, `screen_device_student.py`, `alert_rule_diagnostic.json`, both
YouTube logs, the C4–C8 protocols and results, and the HW-10 R2 result and labels. `alert_rule_diagnostic.json` replays
the **spent C6 check set**. C9 does not use that set, or anything learned from it, for a setting. The YouTube and 40 cm
logs hold scores, not audio, so C9 cannot use them as input. The layer, time step and head were chosen for board fit,
before any C9 score. A smoke test on generated audio checked only that the layer could be read, timing, and equal
YAMNet outputs.

## Estimated board cost (arithmetic, not measured)
- Weights: 530,816 bytes of int8 convolution weights, about 29 KB of per-channel constants and 4.4 KB for the head.
  Added to the current image (about 172 KB), that is about 740 KB of 1,024 KB flash.
- Compute: about 33.5 million multiply-accumulates (MACs) per window. The budget is 172 million cycles per 1.024 s at
  168 MHz, shared with every other task, so it needs under about 5 cycles/MAC even before the other tasks and the
  log-mel front end. Running every 480 ms would allow only 2.4, so a 480 ms hop is ruled out.
- RAM: the largest layer needs about 147 KB for its input and output together, more than the board's 128 KB main RAM.
  The network must be computed row by row with small buffers. **Fit, timing and parity stay unproven unless C9 passes
  and they are measured.**

## Data
- **Development only:** the 1,075 C6 development groups (148 cry, 927 non-cry). The six HW-10 source groups were already
  excluded. Folds are unchanged: `sha256("context-screen:" + group) % 5`.
- **Scoring excerpts:** exactly C6's clip and 2.1 s excerpt per group, in `clean` and simulated `quiet`
  (−64…−59 dBFS over a −66…−61 dBFS floor), with the same seeds. The first window must reproduce the cached BMFEAT1
  vector and YAMNet cry score **exactly**, or the run stops.
- **Extra training excerpts** (training folds only, never scored): up to 4 clips per group in C6's hash order, skipping
  ineligible clips. Each clip gets four versions. Each one's loudest 2.1 s is shifted by up to ±0.4 s, kept inside the
  clip: `c0` as is; `c1` rendered at −50…−20 dBFS over a −66…−50 dBFS floor; `q0` and `q1` rendered in the quiet
  ranges. Seed: `sha256("c9:" + clip_id + ":" + version)`. Rendering is simulated, not board sound.
- **Board check (does not affect pass/fail):** the 12 HW-10 PCM R2 recordings at 30 cm: 4 quieter and 4 standard cries,
  2 non-cries and 2 room recordings. They come from 4 cry groups and 2 non-cry groups, none in development, so the
  8 cries are not independent. Their labels come from known playback. Band-energy matching confirmed all 8 cries. They
  are earlier development evidence, not a reserved holdout, and they are never used for fitting or thresholds.
- **Never read:** the `test` split and final clips, the C6 check audio and features, HW-07 outcomes, HW-09 validation
  captures, the reserved ambient holdout and Codex's fresh evaluation sets. BMFEAT1-only board captures cannot be used
  because YAMNet needs the audio.

## Features (one vector per two consecutive board windows)
Windows start at 0 and 16384. YAMNet uses the first 15600 samples of each; BMFEAT1 uses the firmware extractor unchanged.
Label-blind gain per window: `min(10^1.5, 0.98 / peak)`, for YAMNet only. Tensor 77 (6 × 4 × 512) is converted to its
real values. Candidate inputs (1,096):
- 512 channel means over all positions and both windows;
- 512 channel maxima over all positions and both windows;
- 72 BMFEAT1 values averaged over both windows.

## Candidate
L2 logistic regression on inputs standardised with the training rows (`lbfgs`, `max_iter` 5000, `tol` 1e-6).
- **Weights:** the two classes have equal total weight. Within a class, every group has equal weight. Within a group,
  clean-type rows (scoring clean, `c0`, `c1`) share half and quiet-type rows (scoring quiet, `q0`, `q1`) share half.
  Weights are scaled to mean 1.
- **C:** chosen from {0.0001, 0.0003, 0.001, 0.003, 0.01, 0.03} using the three training folds only (fit on two, score
  the third). It minimises class-balanced log loss on the scoring excerpts, with clean and quiet equally weighted. Ties
  go to the smaller C. The refit uses all three.
- **Rule:** one score for each pair of consecutive windows, and an alert when the score reaches the threshold. The board
  would update the score every 1.024 s from the last two windows. One threshold covers both conditions.

## Screen (runs once)
For each fold k: fit on three folds, set the threshold on fold (k + 1) % 5, score fold k. The threshold is the lowest
one within both false-alert caps on the threshold fold (the same calculation as `screen_device_student.py`). Alerts are
pooled over the five scored folds. The candidate **passes only if all four gates pass**:

| Clean cries | Quiet cries | Clean false alerts | Quiet false alerts |
|---|---|---|---|
| at least 126/148 | at least 89/148 | at most 13/927 | at most 23/927 |

Also reported, never used to choose or pass a model: Wilson 95 % intervals, false-alert categories, chosen C values, and
- **Ceiling:** the same head and procedure with the mean of the **full** YAMNet embedding (tensor 115, 1,024 values,
  both windows) plus the same 72 BMFEAT1 values. It cannot fit on the board. It shows how much is lost by cutting the
  network, although its inputs also differ.
- **Pooled-threshold diagnostic:** for each arm, one threshold set on all the pooled scores. It is optimistic because
  the same groups set the threshold and are scored. If quiet recall still falls short, thresholds are not the main problem.
- **Board check:** the five fold models score each HW-10 recording once, from its first two windows. A recording alerts
  if at least 3 of the 5 models reach their own threshold.

## Afterwards
- **Pass:** build a C version of the network and front end, then check exact layer parity, the streaming window cadence,
  measured flash and RAM, and estimated timing. Prepare it for review only. There would be no upload. Independent data
  would still be needed, because these groups have been reused many times.
- **Fail:** record the result, write the teammate handoff and stop. No other layer, head, rule or threshold is tried.

## Amendments
(none)
