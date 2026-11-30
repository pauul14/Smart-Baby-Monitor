# Next final on-device evaluation — preregistered instructions (2026-11-20)

For the first candidate that passes its predeclared validation rule (none yet: C2/C3 failed, `ml/c2/BENCHMARK.md`).
Written BEFORE any such candidate exists; nothing here may be changed after its results are seen. All results stay
**PROVISIONAL** (onboard microphone M1) until the instructor accepts the substitution.

## Playlists (preregistered; independent of any candidate)
- Primary: `ml/manifest/playback_final_next.csv` — **36 cry** (28 donateacry + 8 ESC-50, 23 groups) and **30 household**
  clips from test-split groups **never played on hardware and never used in development** (they were scored once by
  the baseline's offline digital test, aggregate only); plus **15 speech + 2 music REUSED from HW-07** (flag
  `reuse=HW-07`; no fresh speech/music groups exist), reported separately; plus 5 live silences = 88 trials.
- Bounded second distance: `ml/manifest/playback_final_next_d2.csv` — the first 20 cry + 10 household of the primary
  list (paired with the primary run; NOT an independent test).
- Builder: `ml/c2/make_final_playlist.py` (deterministic, seed 182).

## Fixed setup
Laptop speakers "Speakers (Realtek(R) Audio)", **100 %**, Windows readout + typed confirmation; distances measured
with an A4 sheet: primary **29.7 cm** (long edge, `--expect-distance-cm 30`), second **36.4 cm** (diagonal,
`--expect-distance-cm 36`), typed with unit + `measured`; phone monitoring ON; buzzer muted; nobody speaks.

## Runs
```powershell
$env:CAND = "<cand>"    # the freeze script reads the candidate id from CAND
# primary (full: E1 minimums and >= 10 cry trials for E2 are checked by the tool)
.\.venv\Scripts\python.exe tools\hw\evaluate_acoustic.py --session <S>e30 --log <log> --manifest ml/manifest/playback_final_next.csv `
    --frozen ml/c2/frozen_<cand>.json --freeze-script ml/c2/freeze_c2.py --expect-volume 100 --expect-distance-cm 30 --expect-build "<build>"
# bounded second distance (paired subset; reported as a robustness check, not E1/E2)
.\.venv\Scripts\python.exe tools\hw\evaluate_acoustic.py --session <S>e36 --log <log> --manifest ml/manifest/playback_final_next_d2.csv `
    --bounded-check --frozen ml/c2/frozen_<cand>.json --freeze-script ml/c2/freeze_c2.py --expect-volume 100 --expect-distance-cm 36 --expect-build "<build>"
```
Counts, the 65 s cooldown after a device cry start and the 60 s receipt wait are unchanged. ≈ 45–55 min primary,
≈ 20–25 min second distance.

## Reporting (separately, never merged)
1. Classification: confusion matrix, recall, precision, false alarms per non-cry family; fresh vs reused non-cry.
2. Notification delivery: delivered / alert-without-receipt / no backend alert, for detected cries only. HW-07's six
   deliveries do not count toward the ≥ 10 E2 trials of this run.
3. Timing: playback → phone and device cry event → phone; capture → notification is NOT measured (OS audio-output
   delay unknown).
4. Second distance: paired change vs the primary run for the same clips; not independent evidence.
No threshold, rule or weight may be changed between or after the runs.
