# C9 verification (DECLARED 2026-11-30, after the C9 screen and board check, before any check below)

Hashes: `ml/reports/c9_verify_declared.json`. `PROTOCOL.md`, `c9.py` and the screen stay unchanged. **Nothing here may
change the model, C, a threshold, a layer or a rule.** Each check runs once, with the fold models saved by the screen
(`ml/data/c9/fold_models.json`). A group is always scored by the fold model that used it for neither fitting nor its
threshold.

## Already seen when this was written
- The C9 screen passed its four gates: 140/148 clean and 108/148 quiet cries; 4/927 clean and 23/927 quiet false
  alerts (quiet limit 23, so no margin).
- Board check: 4/8 cries (2/4 quieter, 2/4 standard) and 0/4 controls.
- Results by source: DonateACry cries 132/135 clean and 102/135 quiet; ESC-50 cries 8/13 clean and 6/13 quiet.
- **Sample rates (file headers only):** 135 of 148 scored cries come from 8 kHz files. All 927 non-cries come from 16 or
  44.1 kHz files. An 8 kHz file has nothing above 4 kHz, so bandwidth could be a label shortcut. Choosing V4 depended
  on this information.

## Checks
The C code in `ml/c9/port/` is for review only. No PlatformIO build or firmware file uses it.

- **V1, network parity:** int8 log-mel in, tensor 77 out. The C result must equal LiteRT **exactly**, value for value, on
  20 generated windows, the 24 HW-10 windows, and both windows of the clean and quiet scoring excerpts of the first 25
  development groups (sorted): 144 windows. The version using the Cortex-M4 DSP instruction pattern (emulated on the
  PC) must also match exactly on all 144. This checks the arithmetic, not a real Cortex-M4.
- **V2, end-to-end parity:** all 2,150 scoring excerpts go from int16 audio through the C front end, network and float32
  head. Report log-mel differences, the largest and 99th-percentile score difference, and every changed alert. **Pass:**
  all four gates still pass with the C alerts.
- **V3, firmware cadence:** replay each group's scored clip (up to its first 5 s) as a stream, with non-overlapping 16384-sample
  windows and an alert if **any** consecutive pair reaches the threshold. Streams start at sample 0, 4096, 8192 or 12288,
  because the board's window timing is arbitrary. `clean` uses the clip as is. `quiet` applies `sim.render` to the whole
  clip, with the usual ranges and seed. If a clip is too short for one pair at a start, it counts as no alert and is
  reported. **Pass:** all four gates hold at **each** of the four starts. This still cannot measure false alerts per
  hour.
- **V4, bandwidth shortcut:** repeat the scoring excerpts after low-passing **every** clip, cry and non-cry, at 3.6 kHz
  (10th-order Butterworth, zero phase) before the `quiet` rendering. `clean` gets only the low-pass. This removes most
  of the bandwidth cue. **The shortcut counts as confirmed** if clean false alerts exceed 13 or quiet false alerts exceed 23.
  In that case the candidate is **not ready for the board**, whatever V1–V3 show. A pass would not rule out other
  source differences, such as codecs, microphones or background sound.
- **V5, size:** compile the C code for Cortex-M4F and report flash and static RAM. Compare them with the space left by
  the newest local build that includes networking (`netmute`). The candidate's head weights are the same size whatever
  their values. **Timing cannot be measured without the board.** Report the MAC count and a rough range only.

## Review package
- If V1–V4 **all** pass: prepare a final head using the steps in section 4 of `ml/c8/HANDOFF.md`. Choose C by five-fold
  out-of-fold loss on all 1,075 groups, set one threshold with `cut_for` on those out-of-fold scores, refit on all
  groups, and save the hashes. Label it **for review, not approved**. `ml/fresh_eval/runner.py` would also need a
  tested update.
- If **any** of V1–V4 fail: export no final head. Record the failure and write the teammate handoff. Do not retrain C9
  or try a fix in this attempt.

## Amendments
(none)
