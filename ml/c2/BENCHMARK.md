# Candidate C2 — benchmark and selection rules (DECLARED BEFORE ANY CANDIDATE COMPARISON)

Declared: 2026-11-19 ~18:10 UTC (2026-11-20 local), before training or scoring any new candidate. Changes after this
point are listed in the "Amendments" section with a reason; none may use validation or test outcomes.

## Data use
- **Training + selection:** `train` split only (`ml/manifest/splits.json`, group-separated). Selection uses 5-fold
  **group** cross-validation inside the train split (fold = stable hash of the group id).
- **Comparison (reported once per candidate set):** the `validation` split rendered under the benchmark conditions
  below. Baseline and candidate are scored on identical renditions.
- **Not used for development:** the `test` split. HW-07 trials are a USED evaluation; their *measured levels* (not
  their outcomes) informed the simulated level/noise ranges below (diagnosis `ml/reports/diag_hw07.json`).

## Playback-path simulation (simulation, not measured board acoustics)
Source clip → speaker band-limit (2nd-order band-pass, low edge 150–500 Hz, high edge 3.5–7.5 kHz) → optional
peaking EQ ±6 dB at 0.8–4 kHz → optional small-room reverb (RT60 0.15–0.6 s) → scaled to an **active level** (RMS of
frames within 20 dB of the loudest frame) → plus room noise (brown/pink/white mix; optionally an ESC-50 environmental
clip of the SAME split) at a noise floor level → 1–2 s noise-only lead-in (random sub-window offset) and 2 s tail, as
the board's streaming windows see a trial. All levels in dBFS of the 16-bit classifier input.
Device reference (measured, HW-05/06/07): room floor in_ac 70–86 → ≈ −53 to −51.6 dBFS; HW-07 cry windows median
≈ 0.6 nats above the floor.

## Benchmark conditions (validation renditions; fixed seeds; one rendition per clip per condition)
| id | active level dBFS | noise floor dBFS | extra |
|---|---|---|---|
| B0 clean | file as is | none | no lead-in (digital path) |
| B1 playback-moderate | −45 … −35 | −56 … −50 | band-limit, reverb p=0.6 |
| B2 playback-hard | −55 … −45 | −56 … −50 | band-limit, reverb p=0.6 |
| B3 playback-noisy | −40 … −30 | environmental clip at SNR 0 … 10 dB (+ floor −60 … −54) | band-limit, reverb p=0.6 |
Clips: validation 65 cry, 409 non-cry + 20 synthetic room-tone silence per condition.

## Decision = the complete streaming rule
All windows of the rendition (incl. lead-in/tail) → probabilities → k-of-n confirmation at threshold t → the clip is
positive if the rule fires anywhere (same as the firmware's `bm_cry_update` start condition).
Metrics per condition and pooled over **B1+B2+B3 (primary)**: clip recall (cry), clip precision, false-alarm rate per
non-cry clip, false alarms per hour of non-cry audio; window AP for information only.

## Engineering targets (not guarantees, not course requirements)
Primary pooled B1–B3: recall ≥ 0.85 and precision ≥ 0.90. B0 clean must not regress below the baseline's clean
precision by more than 0.02.

## Candidate set (bounded) and selection
- Features unchanged (BMFEAT1, firmware extractor); architecture MLP 72→h→1 with h ∈ {32, 48}, alpha ∈ {1e-3, 1e-2}
  (4 models); training data = train-split clean + playback-simulated renditions (cry 6, non-cry 2, silence 2 per clip);
  cry windows labelled from the clean cry component (≥ clip max − 3 nats and window SNR ≥ −3 dB, else excluded).
- Rule grid: t ∈ {0.30, 0.35, …, 0.95}, (k, n) ∈ {(2,3), (2,4), (3,5), (1,1)}.
- **Selection on cross-validated out-of-fold train-split renditions only:** maximise pooled playback recall subject to
  non-cry false-alarm rate ≤ 2.0 % pooled playback and ≤ 1.0 % clean; tie → smaller h, then stricter rule.
- The selected candidate is retrained on the full train split with the same settings, then scored ONCE with the
  baseline on the validation benchmark. If it does not improve primary pooled recall without breaking the precision
  target, it is reported as not credible and not exported.
- Budget: ≤ 64 hidden units (flash ≤ 20 KB for weights), same per-window compute class as the baseline.

## Amendments
1. 2026-11-19 ~18:20 UTC, before any feature set was built or any model scored: windows of a cry rendition whose cry
   component is ≥ 40 dB below the clip's loudest window (pure lead-in/tail padding) are labelled **non-cry (0)**
   instead of excluded — the board sees such windows before and after every cry. Reason: smoke test of the labeller
   on one training clip; no metric involved.
2. 2026-11-19 ~18:40 UTC, before any candidate was trained or scored: the CV false-alarm caps are tightened from
   2.0 % / 1.0 % to **1.2 % pooled playback / 0.8 % clean**. Reason (arithmetic): at the validation prevalence
   (65 cry : 449 non-cry per condition) a 2 % false-alarm rate gives precision ≈ 0.87 at recall 0.85, so it could not
   deliver the declared 0.90 precision target; 1.2 % gives ≈ 0.91. Disclosure: just before this amendment the frozen
   BASELINE was scored on the validation renditions as a simulation sanity check (B0 recall 0.92 / precision 0.88;
   B1 0.86 / 0.69; B2 0.46 / 0.77; B3 0.52 / 0.68; pooled B1–B3 0.62 / 0.71); no candidate result existed.
3. 2026-11-19 ~18:35 UTC (local 02:35), after the C2 cross-validation (train split only; validation untouched) found
   **no configuration meeting the caps** (best playback recall at ≤ 1.2 % FA ≈ 0.45–0.50; recall by condition at
   2-of-3/0.95: B0 0.94, B1 0.87, B2 0.59, B3 0.62). Diagnosis of the pipeline found an **absolute voicing gate**:
   `features.c` counts a frame as voiced only if its log-energy > −12 nats (≈ −48 dBFS); HW-07 cry frames at 30 cm
   are ≈ −50 dBFS, so the two cry-pitch features [66]/[67] shrink or vanish (simulated B2: mean 0.22 vs 0.56 clean).
   **Candidate C3 = C2 training/augmentation + one feature fix (BMFEAT2):** the gate becomes relative to a per-stream
   noise-floor tracker (floor falls immediately to a lower frame energy, rises 0.004 nats/frame ≈ 1.1 dB/s; voiced if
   harmonicity > 0.6 and log-energy > floor + 1.0 nat and > −23 nats). Constants fixed a priori, not fitted. Same
   benchmark, folds, model grid and selection rule; C3 rule grid extended to t ∈ {…, 0.97, 0.98, 0.99}.
   **Predeclared fallback** (applies to C2 and C3 alike, decided before any C3 result): if no point meets the caps,
   choose the point with maximum CV playback recall subject to playback FA ≤ 2.5 % and clean FA ≤ 1.5 % (i.e. not
   worse than the baseline's own validation false-alarm rates of 3.9 % / 1.9 %), and report it as **not meeting the
   engineering targets**. The validation comparison then decides whether it is a credible improvement.
4. 2026-11-19 ~18:45 UTC, before any C3 feature or result existed: **choice between C2 and C3** is made on the
   cross-validated (train-split) pooled playback recall at each candidate's selected (or fallback) operating point;
   ties → C2 (no feature change). Validation is then scored once for the chosen candidate and the baseline and only
   confirms or rejects the improvement (rule in train_c2.py); it does not choose between candidates.
   Recorded C2 result at this point: no point met the caps; fallback = h48, 3-of-5, t 0.85, CV playback recall 0.622,
   FA 2.4 %, clean recall 0.923, FA 1.1 %.
5. 2026-11-19 ~18:58 UTC — **post-hoc correction, disclosed** (after the CV of C2 and C3 on the train split; before
   ANY candidate was scored on validation). Amendment 4 compared each candidate at its own point, i.e. at different
   false-alarm budgets (C3 met the 1.2 %/0.8 % caps, C2 only the 2.5 %/1.5 % fallback), which would favour the
   candidate that failed the stricter caps. Decision: **C3** — the only candidate meeting the primary CV rule, and
   equal or better at matched budgets (CV playback recall C3 vs C2: 0.545 vs 0.502 at 1.2/0.8 %; 0.634 vs 0.639 at
   1.8/1.2 %; 0.695 vs 0.648 at 2.5/1.5 %; C2 numbers use the extended threshold grid).
   One final C3 model (h48, alpha 0.01) with **two predeclared operating points**, each scored once on validation:
   P1 = 3-of-5 at t 0.97 (primary rule); P2 = 2-of-4 at t 0.98 (fallback caps).
   Export rule: P1 if it passes the train_c2.py improvement test (pooled playback recall > baseline, pooled precision
   ≥ 0.90, clean precision ≥ baseline − 0.02); otherwise P2 if pooled playback recall > baseline AND pooled
   false-alarm rate ≤ baseline's AND clean precision ≥ baseline − 0.02 (more cries caught at no more false alarms;
   the 0.90 precision target then reported as NOT met); otherwise nothing is exported.

## Candidate C3D — device-augmented C3 (DECLARED 2026-11-20 ~13:00 UTC, before any C3D model was trained or scored)
Context: C3 (BMFEAT2) validation failed both export points (`ml/reports/c3_validation.json`). HW-08 then captured
BMFEAT2 windows on the board (onboard microphone M1, laptop speaker, 100 %, A4-measured 29.7 cm, one room):
t30 = 100 train-split clips + 10 silences (`ml/data/device/20261120T0708Zt30/features_aligned.npz`, post-hoc alignment
salvage, keep mask), v30f = Codex's reduced validation manifest, 30 val-split clips + 10 silences (timed playback,
containment labels). The C3D protocol below is fixed before any C3D fit, prediction or score.

- **Features / model:** BMFEAT2 unchanged; MLP 72→48→1, alpha 0.01 (C3's configuration; not re-searched).
- **Training data:** C3 train renditions (`ml/data/c3/train.npz`, labels ≥ 0) + t30 device windows with `keep`
  (cry: contained and ≥ clip max − 3 nats; non-cry: all), each device window replicated **w** times,
  **w ∈ {0, 10, 40}** (≈ 0 %, 8 %, 25 % of the training mass). Same fit as `select_c2.fit` (seed 182).
- **CV (train split only):** 5-fold group CV with `build.fold_of(group)`. Out-of-fold predictions for the sim benchmark
  renditions B0–B3 and for every window of every held-out t30 trial (including edge windows excluded from training —
  the streaming rule sees them on the board). Trial = one clip's window sequence; positive if the k-of-n rule fires
  anywhere in it. t30 condition **D30**: 40 cry, 70 non-cry trials (incl. 10 silences; 615 s non-cry audio).
- **Rule grid:** (k,n) ∈ {(3,5),(2,3),(2,4),(1,1)}, t ∈ {0.30,0.35,…,0.95,0.97,0.98,0.99}.
- **Operating point R (recall priority, recommended):** maximise D30 CV recall subject to D30 false alarms ≤ 2/70
  trials, pooled sim playback (B1–B3) FA ≤ 2.5 %, clean (B0) FA ≤ 1.5 %; ties → higher pooled sim playback recall →
  smaller w → stricter rule → higher threshold. **w is chosen by point R.**
- **Operating point S (strict, documented trade-off):** the same model (same w), same objective, subject to D30 false
  alarms = 0/70, sim playback FA ≤ 1.2 %, clean FA ≤ 0.8 %.
- The full CV recall/false-alarm curve of the chosen w is reported. If no R point is feasible, C3D is reported as not
  credible and nothing is validated.
- **Final model:** retrained once on the full train data (sim + all kept t30 windows, weight w), then scored **once** on
  (1) **v30f device validation** (15 cry, 25 non-cry trials incl. 10 silences; 193 s non-cry audio) at R and S:
  recall, false-alarm rate per trial, precision, Wilson 95 % intervals, false alarms per hour of non-cry audio;
  (2) the sim validation benchmark (`ml/data/c3/val.npz`, B0–B3) with the frozen baseline on matched BMFEAT1 renditions
  — disclosed as the **second use** of these renditions (C3 P1/P2 were scored there).
- **No matched device baseline exists:** device windows were extracted with BMFEAT2; BMFEAT1 differs in [66]/[67]
  (voiced fractions), which cannot be reconstructed from window summaries. The only on-device baseline reference is
  HW-07 (USED evaluation, different clips, same room/distance/volume): cry recall 6/24 = 0.25, false alarms 0/37 —
  quoted as a non-matched reference, never fitted to.
- **Credibility test for point R (decides only whether C3D merits a preregistered hardware evaluation; no performance
  claim):** (a) v30f cry recall Wilson 95 % lower bound > 0.25; (b) v30f non-cry false alarms ≤ 2/25 trials;
  (c) sim validation pooled playback FA ≤ the baseline's in the same run and B0 precision ≥ baseline − 0.02.
- **Outputs:** `ml/reports/c3d_selection.json`, `ml/reports/c3d_validation.json`, `ml/c2/model_c3d.json`. No firmware
  source or header is generated (firmware change needs approval). Test split, final playlist and HW-07 outcomes unused.
- **Known limits (declared now):** v30f shares room, speaker, distance, volume and day with t30 (optimistic for
  generalisation); 15 cry / 25 non-cry trials give wide intervals (one false alarm ≈ 4 % of trials ≈ 19 per hour of
  non-cry audio); t30 cry labels rest on bounded playback starts; one distance only (36.4 cm deferred).

## Candidate C3E — C3D + continuous ambient negatives (DECLARED 2026-11-20, before any C3E model was trained or scored)
Context: C3D (above; results and USED status unchanged) false-alarmed on room tone. Ambient package (Codex,
`$env:USERPROFILE\Documents\ChatGPT\JP\output\hw08_ambient_reuse`, provenance_and_split.json; every window
re-derived bit-exactly from the HW-08 serial log 08:00–10:04:30Z; user confirmed no baby nearby and no cry playback):
train 3,511 windows (60 min, 12 time blocks), development validation 1,461 (25 min, 5 blocks), reserved holdout 1,139
(19 min, 4 blocks; NOT opened until C3E and its rule are frozen). Label: ambient non-cry (not "silence"). The board's
running model (baseline weights on BMFEAT2) logged 3 cry events in this interval (08:35:44Z, 08:50:48Z in train;
09:29:01Z in development) — kept as non-cry per the user's confirmation, disclosed.
Diagnosis before this declaration (`ml/reports/ambient_diag.json`; ambient train/dev only): C3D gives 34 alarm
episodes/h on ambient train, 0 on dev; replacing the level feature [64] barely changes it (34→29), replacing the
spectral shape [0–31] removes most (→6); refitting the C3D recipe gives 1/h (w=0), 116/h (w=10), 34/h (w=40) on
ambient train → the device-window **weighting** (few device room-tone negatives, quiet device cries) is the main cause;
gain/level is a minor contributor.

- **Model:** BMFEAT2, MLP 72→48→1, alpha 0.01, `select_c2.fit` (seed 182; positives oversampled to class balance).
- **Grid (12 configs):** device t30 weight w_dev ∈ {10, 40} × ambient-train replication a ∈ {0, 1, 4} (×1 ≈ 5 % and
  ×4 ≈ 17 % of the negatives; replication is weighting, not new diversity) × input set F ∈ {all72, no64} (no64 = [64]
  replaced by a constant, i.e. a gain-insensitive level input; exportable as a zero weight column).
  a = 0 configs reproduce the C3D recipe (controls).
- **CV:** 5 folds. Sim + t30 by `build.fold_of(group)` as for C3D; ambient train by contiguous time: fold =
  block_index·5 // 12 (contiguous ~12-min chunks; adjacent-chunk correlation acknowledged). Out-of-fold predictions
  for sim B0–B3, all t30 trial windows, all ambient-train windows.
- **Continuous-noise false alarms:** alarm episodes = rising edges of the k-of-n rule state over the time-ordered
  windows of each contiguous ambient block (block boundaries break the stream), per hour of ambient audio.
- **Rule grid:** as C3D. **Point R2 (recall priority):** maximise D30 CV recall subject to ambient-train OOF
  ≤ 2 episodes/h, D30 FA ≤ 2/70, sim playback FA ≤ 2.5 %, clean FA ≤ 1.5 %; ties → fewer ambient episodes → higher
  sim playback recall → smaller a → smaller w_dev → all72 before no64 → stricter rule → higher threshold.
  Trade-off reported for the chosen config: best D30 recall at ambient OOF ≤ {0, 1, 2, 4, 8}/h.
- **Final fit** on all train data (sim + t30 kept × w_dev + ambient train × a). **Development validation, once:**
  ambient development (25 min) episodes/h with Poisson 95 % CI; v30f (USED, second use; comparative only) cry recall
  and trial FA vs C3D's 8/15 and 1/25; sim validation (third use) vs the frozen baseline; ambient-train in-sample
  rate for information.
- **Credibility (all required) before a candidate is prepared:** (a) ambient development ≤ 1 episode in 25 min;
  (b) v30f cry recall ≥ 8/15 and D30 CV recall ≥ 0.70; (c) v30f non-cry trial FA ≤ 2/25; (d) sim validation pooled
  playback FA ≤ baseline's and B0 precision ≥ baseline − 0.02.
- **Only if credible:** freeze C3E (model hash + rule) in `ml/reports/c3e_frozen.json`, then score the reserved
  ambient holdout ONCE: episodes/h with Poisson 95 % CI; predeclared holdout criterion ≤ 1 episode in 19.4 min.
- **Outputs:** `ml/reports/c3e_selection.json`, `c3e_devval.json`, (`c3e_frozen.json`, `c3e_holdout.json`),
  `ml/c2/model_c3e.json`. No firmware source/header, upload or reset. Test split and final playlist untouched.
- **Limits (declared):** one room, one night, one distance, onboard microphone; ambient windows are not independent
  rooms/days; cry recall evidence is device CV (train split) + a USED validation set — a fresh independent cry
  evaluation remains necessary.

## Candidate C3F — C3E configuration + HW-09 board-domain cries (DECLARED 2026-11-20 ~15:22 UTC, before the HW-09 capture exists)
Context: C3E is recorded as FAILED (credibility (b): v30f recall 6/15) and is not exported; its reserved ambient holdout
was never opened. C3D's results and USED status are unchanged. v30f is SPENT and is not used by C3F at all.
Pre-capture analysis (training data only; selects nothing):
- `ml/reports/c3f_miss_analysis.json` (C3E recipe, out of fold on t30): 31/40 cries caught; Donate-a-cry 29/34,
  **ESC-50 2/6**; recall by level third 0.71 / 0.92 / 0.69 (misses are not a level effect); 5/9 missed trials have a
  window ≥ 0.9 but not 3 in 5. Looser rules: t30 recall 0.80–0.88 but 3–5 ambient-train episodes/h (vs 0).
- `ml/reports/c3f_learning_curve.json` (same recipe, keeping 25/50/75/100 % of the t30 cry groups per CV training fold,
  2 hash seeds): out-of-fold t30 cry recall at 3-of-5 @ 0.90 = 0.33 / 0.58 / 0.66 / 0.775 (mean of seeds) — still rising, no plateau; ambient-train episodes stay 0–4 per 60 min. Caveat: fewer groups also means less total cry weight, and these are same-session, in-domain numbers (CV overstated validation recall twice).
Conclusion used for the plan: add *different* board-domain cries (new babies/sources incl. all free ESC-50 groups; the
second distance), not repeats; keep the room-noise protection fixed rather than loosening the rule.

- **Data (training):** sim train; t30 (aligned; 40 cry / 60 non-cry / 10 silences; 29.7 cm); HW-09 `h9t30` + `h9t36`
  (16 train-partition cries, 8 per distance; live containment labels, keep = y ≥ 0); ambient train (60 min).
  Capture plan `ml/c2/c3f_plan.py` → `ml/reports/hw09_capture_plan.json`, manifests `ml/manifest/playback_hw09_*.csv`.
  If a training block is incomplete, C3F trains on the accepted clips (no other change).
- **Model / configuration — fixed, no configuration search:** BMFEAT2, MLP 72→48→1, alpha 0.01, `select_c2.fit`
  (seed 182; positives oversampled to class balance); device windows ×40, ambient train ×1, input [64] replaced by a
  constant (no64). Repetition is weighting, not diversity; the 16 new cries add an estimated ~80 contained cry windows to the 154 kept t30 cry windows (≈ +50 %).
- **CV:** 5 folds; sim by its fold; device trials (t30 + HW-09 train) by `fold_of(group)`; ambient train by contiguous
  ~12-min chunks (block·5 // 12). Out-of-fold predictions for sim B0–B3, all device training trials, all ambient train.
- **Rule point R3 (recall priority):** grid as C3E; maximise pooled device CV cry recall (56 trials) subject to
  ambient-train OOF ≤ 2 episodes/h, device non-cry FA ≤ 2/70, sim playback FA ≤ 2.5 %, clean FA ≤ 1.5 %; ties → fewer
  ambient episodes → higher sim playback recall → stricter rule → higher threshold. Per-session and per-source CV
  breakdowns are descriptive only.
- **Freeze before any validation:** final fit on all training data; parity (exported vs sklearn) < 1e-4 on training
  inputs; model hash + rule + acceptance written to `ml/reports/c3f_frozen.json`.
- **Validation, scored ONCE after the freeze:** HW-09 `h9v30` + `h9v36` (20 val-partition cries, first use) and their
  4 silences; reserved ambient holdout (19.4 min, FIRST opening); ambient development (25 min, 2nd use); sim validation
  (repeated use) vs the frozen baseline. Paired comparators: the fixed C3D and C3E models with their recorded rules
  (3-of-5 @ 0.90) on the same 20 cries — comparative only; their records do not change.
- **Acceptance (all required):** (a) CV recall at R3 ≥ 0.70; (b) validation cry recall ≥ 13/20 and ≥ 5/10 at each
  distance (exactly 20 validation cries required; otherwise C3F is NOT EVALUABLE under this protocol — no amendment
  after the data exist); (c) C3F hits ≥ C3D's and ≥ C3E's on the same 20 trials; (d) reserved holdout ≤ 1 episode in
  19.4 min, ambient development ≤ 1 episode in 25 min, 0/4 validation silences fire; (e) sim validation pooled
  playback FA ≤ baseline's and B0 precision ≥ baseline − 0.02; (f) parity < 1e-4.
  13/20 is a step above C3D's 8/15 (0.53); its Wilson 95 % lower bound is 0.43, so a pass is a screen for a later
  hardware evaluation, **not** a demonstration of the 0.85 engineering target.
- **Outcome handling:** pass → C3F "credible for a hardware-evaluation proposal" (export/firmware header and a
  separate approval package; no upload without approval). Any fail → C3F recorded as FAILED; the HW-09 validation
  set becomes USED; no re-selection, re-weighting or rule change against it.
- **Code:** `ml/c2/c3f.py` (oof → select → freeze → validate; each output refuses to be overwritten), tests
  `ml/tests/test_c3f_helpers.py` (synthetic). Not read: test split, final playlist, HW-07 outcomes, v30f.
- **Limits (declared):** 20 validation cries (wide CI); all validation cries are Donate-a-cry "hungry" (no free val
  ESC-50 group) — the easiest source out of fold, so validation recall likely overstates recall on other sources;
  one room, one laptop speaker, onboard microphone (PROVISIONAL; not the external-microphone requirement); no new
  household non-cry clips (non-cry FA rests on t30 CV, ambient and sim); one session/day; playback ≠ a real infant.

### C3F amendment 1 (2026-11-21 ~03:46 UTC, before any HW-09 data exist; no model trained or scored)
Reason: the user's room cannot be silent (chopping nearby, chickens outside; no alternative room).
- The 4 no-playback validation trials are **ambient non-cry** (`ambient_room`), not "silence"; the operator's
  description of what was audible is stored per trial, and a room description per block. Acceptance (d) reads
  "0/4 ambient non-cry trials fire" (otherwise unchanged).
- **Operator flags**, entered right after each trial and before any model score exists (`capture_training.py
  --flag-conditions`): n = nothing notable; a = non-playback sound audible but the cry still clearly heard;
  o = clearly obscured (a non-playback sound about as loud as or louder than the playback for roughly half the clip or
  more). a/o need a note.
- **Flags are metadata only:** no trial is dropped, relabelled, reweighted, repeated or replaced; CV, freeze and
  acceptance use every trial exactly as declared above. Recall by flag (CV and validation) is reported descriptively
  next to the result. If ≥ 5 of the 20 validation cries are flagged "o", the report must state that the outcome
  reflects those conditions — the decision itself does not change.
- Pacing: the operator may wait (≈ ≤ 30 s) before answering a flag prompt, which delays the next clip, while a
  chopping burst is under way. Trial count stays 40; technical rejections are recorded and not replaced.

### C3F amendment 2 (2026-11-21 ~04:10 UTC, during HW-09 after training block h9t30 only; before any validation data, any C3F model or any score)
- At the operator's request the remaining blocks use ONE end-of-block question (`--flag-mode end`): clip numbers that
  were clearly obscured (or none) + what was audible (also describes the 2 ambient trials). Unflagged clips are
  recorded as `not_reported_obscured` (no n/a distinction). Flags remain metadata only; nothing else changes.
- h9t30 deviations: the 8 per-clip flags were misread (answers describe the playback, not room sounds) and the board
  was moved to "right beside the laptop" at some point during the block (clips unknown). All 8 h9t30 clips stay in
  training as recorded with distance UNCERTAIN; the per-session CV breakdown reports h9t30 separately. Validation
  blocks are unaffected.

### C3F amendment 3 (2026-11-21 ~04:11 UTC, during HW-09 before any validation data, C3F model or score)
At the operator's request the obscured-clip question is removed for the remaining blocks (`--flag-mode room`): cry
clips are recorded `not_flagged`; one end-of-block description of what was audible is kept (it also describes the
ambient trials). Training, freeze and acceptance are unchanged; the by-flag breakdown is unavailable for these blocks,
and the report must say so (the room had audible chickens and, at times, chopping).

### C3F amendment 4 (2026-11-21 ~04:41 UTC, after HW-09, BEFORE any C3F training/selection/scoring) — setup correction, documentation only
- Corrected HW-09 geometry (operator reconstruction photos): distances were set from the **laptop chassis edge to the
  board's nearest edge** — ≈ 30 cm (A4 long edge) for `h9t30`/`h9v30` and an **estimated 35–36 cm** (A4 long edge plus
  a gap; not the A4 diagonal) for `h9t36`/`h9v36`. The speaker (under the chassis) to microphone (M1) distances are
  **unknown** and somewhat longer. Block names keep their nominal labels ("30", "36") and are reported as **nominal
  ~30 cm** and **nominal ~35–36 cm**; no result may be stated as verified at exactly 29.7 or 36.4 cm.
- Retained without change: every captured trial (40/40) and every recorded deviation (h9t30 misread flags, board
  moved during h9t30 clip 8, IMU event before h9v36 with the operator stating no move, prompts reduced per amendments
  2–3, boot banner not captured). Method, selection rule and acceptance criteria are unchanged.

## Candidate C3G — C3F with per-domain class balance (DECLARED 2026-11-21 ~05:38 UTC, before any C3G model was trained or scored)
C3F stays FAILED (criterion (a)). Audit `ml/reports/c3g_audit.json` (training data + code only): the global positive
oversampling in `select_c2.fit` inflates the ×40 board cry windows so that, inside the board domain, cry outweighs
non-cry ≈ 1.43 : 1 — a plausible cause of the room-noise alarms that forced C3F to threshold 0.99. Host/board feature
state was checked and found consistent enough (per-clip reset vs continuous; floor re-converges in the sim lead-in).
- **Single change:** class balance per domain — in the simulation rows and in the board rows (device ×40 + ambient ×1)
  positives are oversampled separately up to that domain's negatives (seed 182). Code `ml/c2/c3g.py` (generated from
  `c3f.py`; only `rows_dom`/`fit_db` differ), test `test_c3g_per_domain_balance_only_changes_oversampling`.
- **Unchanged from C3F:** data (sim train, t30, h9t30, h9t36, ambient train), fixed configuration (w 40, ambient ×1,
  no64, MLP 72→48→1, alpha 0.01), 5-fold CV, rule grid, caps (ambient ≤ 2/h, device non-cry ≤ 2/70, sim playback FA
  ≤ 2.5 %, clean ≤ 1.5 %), selection key, freeze before validation, acceptance (a)–(f) with the same thresholds,
  C3D/C3E paired comparators. Distances are nominal edge-to-edge (~30 / ~35–36 cm; amendment 4).
- **Validation (only if (a) passes and the freeze succeeds), ONCE:** HW-09 `h9v30` + `h9v36` (never scored) and their
  4 ambient trials; reserved ambient holdout (first opening); ambient development (2nd use); sim validation.
- **One candidate only;** no further rounds in this pass. If C3G fails, it is recorded as failed like C3F.

## Candidate C3H — C3F with 3 source-confirmed no-cry board windows excluded (DECLARED 2026-11-21 ~07:52 UTC, before any C3H model was trained or scored)
C3F and C3G stay FAILED (criterion (a)). Trigger: Codex `training_label_audit.json` (HW-09 training clips; 11/77
positives "quiet" by source energy, explicitly *suspected*, not confirmed). Re-audit `ml/diag/label_audit_device.py`
→ `ml/reports/label_audit_device.json`, TRAINING data only (h9t30, h9t36, t30 kept positives; no model output used):
- **Rule-level finding (confirmed):** h9 training cries use live containment only (keep = y ≥ 0, declared in C3F);
  t30 and the simulation additionally exclude windows > 3 nats below the clip maximum. Low level alone is **not**
  used to remove a label here (faint crying stays positive).
- **Window-level test (classes fixed before results):** a window is *confirmed no-cry* only if the source-audio
  interval it can cover under **every** admissible alignment (h9: L ∈ [0, max(0.15, slack + 0.25)] s, eps ∈ [0, 0.08];
  t30: capture_alignment start bound) contains **no** cry-content frame (voiced harm > 0.6 and > floor + 1 nat, or
  > floor + 3 nats). Result: 3/231 positives (h9t36 2/38, h9t30 0/39, t30 1/154); 45 "mostly pause" and 29 faint
  windows contain cry content and are kept. Of Codex's 11: 2 confirmed, 5 mostly pause, 4 cry.
- **Single change:** those 3 windows get keep = False (excluded, like the simulation's −1 pause label; not made
  negative). Fixed list `ml/reports/c3h_label_exclusions.json`; code `ml/c2/c3h.py` (generated from `c3f.py`; only
  `train_device`/`apply_exclusions` differ); test `test_c3h_exclusions_only_unkeep_declared_positive_windows`.
  Original `features.npz` / `features_aligned.npz` are not modified.
- **Unchanged from C3F:** all other data, global class balance (C3G's per-domain balance is NOT carried over),
  fixed configuration (w 40, ambient ×1, no64, MLP 72→48→1, alpha 0.01), 5-fold group CV, rule grid, caps (ambient
  ≤ 2/h, device non-cry ≤ 2/70, sim playback FA ≤ 2.5 %, clean ≤ 1.5 %), selection key, freeze before validation,
  acceptance (a)–(f) with the same thresholds, C3D/C3E paired comparators.
- **Validation (only if (a) passes and the freeze succeeds), ONCE:** HW-09 `h9v30` + `h9v36` (never scored) and
  their 4 ambient trials; reserved ambient holdout (first opening); ambient development (2nd use); sim validation.
- **Expectation stated before training:** the change touches 3 × 40 = 120 of ≈ 9.2 k board positive rows (≈ 1.3 %);
  a material recall change is NOT expected. One candidate only; no capture, no sweep, no further round.
