# C7 report — adding YAMNet class scores to C6 (2026-11-30)

**FAILED the development screen: 3 of 4 limits missed. Nothing was frozen, and no model is ready for the board.**
The best result within both false-alert limits was Codex's strongest-window rule: 84/148 quiet cries, 5 short of the
89 needed. No arm met all four limits.

## Results
There were 1,075 development source groups (148 cry, 927 non-cry), with one 2.1 s excerpt per group. Quiet audio is
simulated. Every arm used the same audio, label-blind gain and folds: fit on three, set the threshold on one, score the
fifth. Counts are pooled over the five scored folds.

| Arm | Clean cries /148 | Quiet cries /148 | Clean false alerts /927 | Quiet false alerts /927 | Limits missed |
|---|---|---|---|---|---|
| **Limit** | **at least 126** | **at least 89** | **at most 13** | **at most 23** | |
| **C7 candidate** (C6 + 8 classes, 2-of-3) | 142 | 83 (56.1 %) | 15 (1.6 %) | 27 (2.9 %) | 3 |
| C6 refitted on these folds, 2-of-3 | 145 | 62 (41.9 %) | 20 (2.2 %) | 11 (1.2 %) | 2 |
| Strongest window (Codex, check-informed weights) | 143 | 84 (56.8 %) | 9 (1.0 %) | 18 (1.9 %) | 1 |
| *Reference:* strongest window without those weights | 141 | 82 (55.4 %) | 8 (0.9 %) | 16 (1.7 %) | 1 |
| *Reference:* C6 inputs, strongest window | 142 | 68 (45.9 %) | 20 (2.2 %) | 4 (0.4 %) | 2 |
| *Reference:* C7 inputs, strongest window | 142 | 85 (57.4 %) | 19 (2.0 %) | 13 (1.4 %) | 2 |

Only the C7 candidate could advance. Its Wilson 95 % intervals were 48.0–63.8 % for quiet recall, 1.0–2.7 % for clean
false alerts and 2.0–4.2 % for quiet false alerts. Every arm's interval is in `c7_results.json`.

## What the comparison shows
- **Against C6:** on quiet cries, C7 found 22 that C6 missed and missed 1 that C6 found. Quiet false alerts rose from 11
  to 27, so this is not a gain at equal false alerts. The McNemar p-value in the results file does not adjust for that.
  Clean false alerts fell from 20 to 15, still above the limit.
- **Against the strongest window:** quiet cries were about even. Each found some the other missed (15 for C7, 16 for
  strongest window). C7 had more false alerts: 15 vs 9 clean and 27 vs 18 quiet.
- **Cat and speech false alerts increased:** from C6 to C7, cat rose from 3 to 6 clean and from 1 to 8 quiet. Quiet
  speech rose from 1 to 6.
- **Learned weights:** of the eight added classes, "Crying, sobbing" had the largest average weight (+1.11). Laughter
  (−0.67) and Creak (−0.25) were negative in every fold. Speech (+0.62) and Meow (+0.54) were positive in every fold.
  Cat averaged −0.10. Inputs overlap, so a weight does not show that a class caused the change.
- **Uneven folds:** the candidate's thresholds ranged from 0.56 to 0.94. One fold had 15 of its 27 quiet false alerts
  and another had 9 of its 15 clean ones. Each threshold fold has only 168–198 non-cry clips (2 clean false alerts
  allowed). This is consistent with unstable thresholds, but the cause was not tested.

## Limits
- **Strongest-window result:** Codex's triple-weighted categories match those behind C6's clean false alerts on the
  spent check set. Removing the weights gave 82 quiet cries. Codex also compared four alert rules on these development
  groups, so even the unweighted result may be optimistic. C7 used no category weights. The requested laughter and
  creak scores also cover C6 check failures, so that set cannot confirm C7.
- **Reused data:** C6, Codex's screens and C7 all used these groups. These are development results, not independent
  evidence.
- **Differences from C6's report:** C6's development result (69 quiet cries; 13 clean and 4 quiet false alerts) used
  different folds, refits on 80 % of the data, and thresholds chosen and scored on the same out-of-fold scores.
  This screen uses refits on about 60 % and separate threshold and scoring folds. C6 and C7 use refits because the real
  frozen detector trained on these clips. `PROTOCOL.md` lists the remaining refit approximations.
- **Scope:** these short excerpts do not measure continuous monitoring or the board. YAMNet runs only on the laptop.

## Independent check: not run
No suitable fresh set exists. All 1,778 manifest groups are assigned. C6 used every `val` group except the 20 HW-09
validation groups, and `test` is reserved. Outside the manifest there are 190 new DonateACry app-install groups (375
files), but their labels are unverified. There are **no** unused non-cry groups, so false alerts could not be checked.
The inventory used manifests and file names only. No audio was opened.

No board recording was used. All four planned non-cry snapshots from 40 cm are invalid: cry playback continued through
at least snapshot 9, and the transition time is unknown. They count neither as non-cries nor as extra cries.

## Ready for the next session
- **Ready:** reproducible code, tests, saved scores for the declared classes, per-clip alerts and the fresh-group
  inventory. A repeat scoring run needs Codex's local model folder and the LiteRT runtime in the Windows Temp folder,
  which cleanup could remove.
- **Not ready:** there is no passing model, frozen C7 model, independent check set or board package.
- **Recommended next step:** build a fresh check set before testing another model. Further tuning on these development
  groups would make their results less reliable.
  1. Get fresh non-cry source groups, including cats, speech, laughter and household sounds. This needs approval
     because it means downloading or recording audio. Even with **zero** false alerts, 253 clean clips are needed for
     the Wilson 95 % upper bound to be at or below 1.5 %. Any false alert means more clips are needed.
  2. Verify the new DonateACry labels by listening, without using model scores. `ffmpeg` was not found on PATH, so check
     for a way to decode the .3gp and .caf files first. A new app-install ID does not guarantee a different baby.
  3. Keep those groups out of tuning. Declare one candidate and its threshold before scoring them. Strongest window
     without category weights is the cleaner starting point, but it has not passed the screen.

## Integrity
- The protocol, code, tests and main inputs were hashed before any full scoring. A three-clip smoke test before that
  checked only output shapes and exact cache matches. No scores were shown.
- All 1,075 clips, in both conditions, exactly matched C6's cached features and cry scores. Codex's strongest-window
  counts were reproduced exactly, and its thresholds within 1e-6. The screen ran once, with no amendments or retuning.
- After the screen, the declared files and Codex's context-screen files were unchanged, and the baseline was FROZEN OK.
- C6 check scores and audio, final clips, hardware holdouts and board audio were not used for fitting, thresholds or
  scoring. Before declaring, C6's published check results and the corrected live alert counts in Codex's 40 cm note
  were seen. The protocol discloses both.
- There was no recording, playback, upload or Git action.

Files: `ml/c7/PROTOCOL.md`, `ml/c7/c7.py`, `ml/tests/test_c7.py`, `ml/reports/c7_protocol_declared.json`,
`ml/reports/c7_results.json`, `ml/reports/c7_screen.log`, `ml/reports/c7_score{0,1}.log` and `ml/data/c7/` (git-ignored).
