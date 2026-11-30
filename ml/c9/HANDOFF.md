# C9 handoff (2026-11-30)

**Do not use C9 on the board. It met all four development targets, but then failed verification.** When every clip was
low-passed, clean false alerts rose from 4 to **402 of 927**. C9 relies on missing high frequencies, which mark most of our
cry recordings. **Fix the training and test data before trying another model.** No final model was exported.

## What was tried
C9 used the first eight int8 blocks of pretrained YAMNet, plus a logistic head. It used the board's non-overlapping
1.024 s windows (confirmed in `features.h` and both YouTube logs). Each score covered two consecutive windows and
included their BMFEAT1 features. Earlier models were trained from scratch or used YAMNet's final class scores, which
need the full 4.1 MB model. The rules were hashed before any C9 features or scores (`PROTOCOL.md`). The screen used 1,075
source groups: fit on three folds, set the threshold on one, score the fifth.

| Check | Clean cries /148 | Quiet cries /148 | Clean false alerts /927 | Quiet false alerts /927 | Result |
|---|---|---|---|---|---|
| **Target** | **at least 126** | **at least 89** | **at most 13** | **at most 23** | |
| Compact student (iter640, distilled two-hit) | 133 | 63 | 4 | 19 | failed |
| **C9 screen** | 140 | 108 (73.0 %) | 4 | 23 | met all four, no quiet false-alert margin |
| *Comparison:* full YAMNet features (cannot fit) | 142 | 101 | 2 | 16 | met all four, could not advance |
| V2: C version, same excerpts | 140 | 108 | 4 | **24** | **failed** by 1 |
| V3: up to 5 s at the board's timing, four starts | 139–144 | 112–118 | 4–7 | **28–30** | **failed** at all four |
| **V4: every clip low-passed at 3.6 kHz** | 146 | 114 | **402** | **60** | **shortcut confirmed** |

The full-YAMNet comparison uses the same data and head, so its result may rely on the same shortcut. V4 tested only C9.

## Why the development result is misleading
- **Bandwidth follows the label:** 135 of 148 cries come from 8 kHz DonateACry files, which have nothing above 4 kHz. All
  927 non-cries come from 16 or 44.1 kHz files.
- **V4 shows C9 relies on this:** the low-pass removed high frequencies from cries and non-cries. Clean false alerts
  included 19 rain, 14 sea waves and 9 wind clips. The low-pass was outside C9's clean training range, so 402 is not a
  real-world false-alert rate. It does show that missing high frequencies can make non-cries look like cries.
- **Cries from the same source as most non-cries did worse:** C9 found 8/13 clean and 6/13 quiet ESC-50 cries, versus
  132/135 and 102/135 from DonateACry. Thirteen is too few to measure the difference precisely.
- **Earlier results need checking:** C6–C8 and the compact student used these same development clips. They may share
  this shortcut, but **that was not tested**. The frozen model's training also used these sources and should be checked.

## Board fit
- **Network parity (V1) passed:** the C network matched LiteRT exactly on all 144 windows (20 generated, 24 board, 100
  development). A PC emulation of its DSP steps also matched. Nothing ran on a Cortex-M4. LiteRT rounds regular and
  depthwise convolutions differently, and the C code matches both.
- **End-to-end parity (V2) failed:** one quiet non-cry changed from −0.028 to +0.012 around its threshold. The largest
  score difference was 0.155. On generated audio, the C head matched Python, and an earlier compact log-mel format
  caused the differences. A finer format was used before V2, but the cause of this alert was not isolated.
- **Flash fits:** about 744 KB of 1,049 KB (decimal KB), including the `netmute` build. C9 adds 571,868 bytes.
- **RAM does not fit:** C9 needs at least 76,884 bytes, 640 more than the 76,244 free across both RAM areas. That does not
  include the audio frame buffer or a task stack. Moving constant tables to flash could recover a few KB.
- **Speed is an open problem:** C9 needs 33.5 million multiply-accumulates (MACs) per window. The compiled main loop
  suggests about 4 cycles per MAC, so roughly 1.1 s per window in total, over the 1.024 s limit. **This is an estimate,
  not a measurement.** It needs a faster loop and a board timing test.

## Board recordings (not part of pass/fail)
- **12 HW-10 recordings, 30 cm:** C9 alerted on 4/8 cries (2/4 quieter, 2/4 standard), 0/2 non-cries and 0/2 room
  recordings. An alert needed 3 of the 5 fold models. The C4 notes list 1/8 cries and 0/4 quieter for the frozen
  model's replay. This is a small check of four cry sources, each played at two levels, so it does not offset V4. The
  recordings were not used to fit C9 or set its thresholds, and **must not be used to tune the next model**.
- **YouTube and 40 cm logs:** C9 could not be replayed because they contain scores, not audio. The invalid 40 cm non-cry
  block was not used.

## Most promising next direction: match bandwidth, then retest
1. **Audit first, without training.** Declare the rules, then run the V4 comparison (normal vs low-passed) on the frozen
   model and YAMNet's cry score. Use development clips the model was not trained on, or out-of-fold refits for the frozen
   recipe. This shows which earlier results to trust.
2. **Use the same bandwidth for training, testing and the board.** The simplest option is one low-pass at about 3.6 kHz,
   applied to every clip and live microphone audio before feature extraction. It loses real high-frequency cry detail
   but removes most of this cue. Other source differences, such as codecs, microphones and background noise, may remain.
3. **Add variety to both classes:** cries recorded at 16 kHz or higher, and non-cries from 8 kHz phone-style recordings.
   Report recall for each cry source. **Codex's fresh set needs this check too:** compare original sample rates and
   measured bandwidth between cries and non-cries before locking its manifests. Resampling to a higher rate does not
   restore missing frequencies, and `ml/fresh_eval/runner.py` did not check bandwidth when it was built.
4. **Then declare one new candidate.** Pretrained early layers are still worth testing on matched data. Consider a smaller
   cut, such as six blocks: about 130,000 weights and 24 million MACs per window by arithmetic. Its accuracy is
   **untested**. Before screening, confirm RAM and timing. For fitting and thresholds, use the same log-mel storage and
   alert rule as the board, scoring every window pair. Also require a low-pass check and matching recall across cry sources.

These development groups have been reused many times. Even a corrected model would need independent evaluation.

## Rules followed and limits
- The screen, board check, V1 and the V2–V4 report each ran once. C9 was not retuned or exported. All 2,150 scoring
  excerpts matched C6's saved first-window features and YAMNet cry score exactly.
- `VERIFY.md` was written and hashed **after** the C9 results and sample rates were known. Its rules were set before
  V1–V5. The rounding and log-mel storage fixes used only generated audio, before those checks.
- **V5 deviation:** the first compile failed because PlatformIO's Arm compiler lacks two DSP functions. A separate shim
  (`port/arm_dsp_shim.h`, `size_check.py`) was used for the size check. The declared code did not change, and V1–V4 did
  not use the shim. The speed estimate was also made after the rules were declared.
- Quiet audio is simulated. These checks do not measure false alerts per hour or live board performance.
- The final clips, C6 check audio and features, HW-07 outcomes, HW-09 validation captures, reserved ambient holdout and
  Codex's fresh evaluation sets were not opened. Codex's `alert_rule_diagnostic.json`, read as requested, summarises
  the spent C6 check set. It did not set any C9 choice.
- Everything ran locally and offline. There was no playback, capture, upload, or hardware, Android, Git or GitHub action.

Files: `PROTOCOL.md`, `VERIFY.md`, `c9.py`, `verify.py`, `size_check.py` and `port/` (here), plus `ml/tests/test_c9.py`.
Results: `ml/reports/c9_{results,board_check,verify_v1,verify_results,verify_size}.json`. Hashes of the rules:
`ml/reports/c9_{protocol,verify}_declared.json`. Features and fold models: `ml/data/c9/` (local only).
