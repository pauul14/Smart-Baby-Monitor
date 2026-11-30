# Cry / non-cry pipeline (status 2026-11-19: FROZEN model cry-a021629081; offline test run once)

## Audio path (device)
- Source: ES8388 ADC, onboard electret M1 on **LINPUT1 → left I2S slot** (ADCCONTROL2 = 0x10), as the frozen
  feature contract states (`features.h`: "ES8388 ADC left channel"). Firmware before HW-04 read the right slot
  (headset input) by mistake (finding F4); fixed in the HW-04 image. M1 fitted (HW-03 photo); capture response
  verified in HW-05 (`audio_microphone_decision.md`); instructor acceptance pending. *(Corrected 2026-11-20; this
  line previously said RINPUT2 / right channel.)*
- 16 kHz, 16-bit PCM, I2S Philips, MCLK 4.096 MHz from PLLI2S (N 213, R 4 → 16 000.6 Hz).
- PGA +24 dB, ALC off, no extra noise suppression (the model sees the same
  front end it is evaluated on; level-independent features, see below).
- Buffering: circular DMA 2 × 256 stereo frames (2 KB, SRAM); 16 ms halves;
  the audio task copies the mic channel and runs the streaming extractor. No raw
  audio is stored or transmitted; each half is overwritten 16 ms later.

## Features (BMFEAT1, `src/audio/features.h`)
512-sample Hann frames, hop 256, own radix-2 FFT, 32 HTK-mel bands 125–7500 Hz,
log; normalised autocorrelation pitch (100–727 Hz). One 72-value vector per
1.024 s window: gain-normalised mean log-mel (32), log-mel std (32), level and
level std, fraction of high-pitch (250–727 Hz) and low-pitch voiced frames,
harmonicity, spectral flux, centroid, activity. The **same C file** is compiled
for the MCU and for the host training tools (SSE single precision, no FMA
contraction); tests compare it with an independent numpy implementation
(max |Δ log-mel| < 2e-3) and check pitch on synthetic tones.

## Model (FROZEN 2026-11-18 16:55 UTC, `ml/models/frozen.json`)
Selected on validation only from logistic regression (4 C values) and MLPs (8/16/32 hidden, 3 L2 values):
**MLP 72→32→1, ReLU, sigmoid**, id **`cry-a021629081`**, threshold **0.94** (max F1 on validation
device-like windows). Host build of `src/audio/cry_model.c` matches Python (`ml/tests/test_model_parity.py`).
Previous development model `cry-46d8323100` (MLP 72→8→1, thr 0.88) is preserved in
`ml/models/prev_cry-46d8323100/`.

Why it was retrained (development evidence only): the earlier model and feature cache predated the split
update that added 9 licensed music recordings (librosa sample set: 6 train, 1 validation, 2 test). Features
were rebuilt from the audio FILES (no speaker or microphone involved) and candidates re-selected on
validation. On the SAME new validation set: device-like F1 0.729 → 0.779 (precision 0.73 → 0.83), clean
F1 0.885 → 0.897, music validation windows flagged as cry 5/24 → 1/24.

Device decision rule (firmware, host-tested): window positive if p ≥ threshold;
**cry start = 2 of the last 3 windows positive**; end after 5 negative windows;
no new episode within 60 s of the previous start; invalid (lost-audio) windows
count as negative.

## Data (licences and provenance: `ml/manifest/sources.csv`, `archives.json`)

| source | licence | used as | clips | leakage group |
|---|---|---|---|---|
| ESC-50 (Piczak 2015), `crying_baby` | CC BY-NC 3.0 (ESC-10 subset CC BY) | cry | 40 | Freesound source clip (official folds) |
| ESC-50, 49 other classes | CC BY-NC 3.0 / CC BY | non-cry (household, animals, human non-speech, environment) | 1960 | source clip |
| donateacry-corpus (cleaned) | ODbL 1.0 / DbCL 1.0 | cry | 457 | app-install UUID (221 groups) |
| Mini LibriSpeech dev-clean-2 | CC BY 4.0 | non-cry speech (6 utterances/speaker) | 156 | speaker |
| synthetic room tone | generated | non-cry silence | 80/20/20 | per clip |
| librosa example recordings (`ml/manifest/extra_librosa_music.csv`) | CC BY 4.0 (4), CC BY-NC 4.0 (3), CC BY-NC-SA 4.0 (1), CC PDM 1.0 (1) — per row | non-cry music confusers | 9 (6 train, 1 val, 2 test; split pinned in `split_overrides.json`) | recording/artist |

Split (`ml/make_splits.py`, SHA-256 of `splits.json` in `splits_summary.json`):
group-disjoint; ESC-50 fold 5 = test, fold 4 = validation; other groups by
hash → ~70/15/15. Clips (excl. synthetic silence): train 323 cry / 1296 non-cry, validation 65 / 409,
test 109 / 420. Windows (`feature_stats.json`, rebuilt 2026-11-19): train 17 113 (5 523 cry),
validation 4 063 (515 cry), test 4 617 (891 cry). Overlapping windows never
cross splits because splitting happens at group level before windowing.
Training-only augmentation emulates speaker → electret → codec: band limits
150–450 Hz / 3.5–7.6 kHz, small-room reverb, −45…−12 dBFS level, noise floor,
background noise from training ESC-50 clips at 5–25 dB SNR.

## Validation results (window level, selected model)

| set | P | R | F1 | AP |
|---|---|---|---|---|
| validation, clean dataset audio | 0.87 | 0.93 | 0.90 | 0.93 |
| validation, device-like augmented | 0.83 | 0.73 | 0.78 | 0.82 |

Most frequent device-like false-positive categories (validation): car horn, cat (22 % of their windows),
laughing (16 %), hen, crow, siren.

## Independent OFFLINE test (run ONCE after the freeze, `ml/reports/test_report_offline.json`)
Held-out test split (group-disjoint; 109 cry / 440 non-cry clips, incl. 2 music recordings), dataset audio
through the digital path — **not on-device evidence**. Clip level uses the firmware's 2-of-3 rule.

| variant | level | P | R | F1 | FP clips |
|---|---|---|---|---|---|
| clean | window | 0.98 | 0.94 | 0.96 | — |
| clean | clip | 0.99 | 0.81 | 0.89 | 1/440 (crickets) |
| device-like | window | 0.94 | 0.71 | 0.81 | — |
| device-like | clip | 0.94 | 0.77 | 0.85 | 5/440 (cat 3, laughing 1, thunderstorm 1) |

Missed cries (21–25 of 109 clips) are the main weakness. These results were not used for any tuning;
any change to the pipeline now requires a new independent test set (`ml/reports/freeze_log.md`).

## Inference placement
Measured on hardware (network image, HW-06, 22 min, `evidence/hardware/hw06_20261119T1559Z/checks.json`): feature
extraction + inference 4,226 µs median / 4,231 µs max per 1.024 s window (≈ 0.4 % of the window), 1,287 windows at
1,024 ms, 0 audio overruns in 83,175 DMA halves. Detection latency (sound → cry event → phone) is part of E2 (pending).
On-device (from the linked ELF, `env:net`): frozen model arrays 10,048 B flash (W1 9,216 B, mean/scale 576 B, b1/w2 256 B; 2,369 weights + 144 standardisation constants, float32); static RAM for the
audio path ≈ 18.6 KB (extractor state 7.98 KB, Hann table 2 KB, mel weights
2.5 KB, FFT twiddles/autocorrelation ~2 KB, DMA RX 2 KB + TX zeros 2 KB) of 128 KB SRAM;
no audio leaves the device, cry alarms keep working during Wi-Fi loss.
DWT timing per window (`#WIN ... us=`) and audio overruns (`#HEALTH`) are
recorded in the hardware session; host timing is not a substitute.

## Music confusers: attempts so far
- Wikimedia Commons: API search works, but file downloads return HTTP 429 to a
  generic User-Agent; their policy expects contact details, which were not added
  without the user's consent.
- Internet Archive (CC BY/BY-SA/PD items): reachable but slow and poorly curated
  (an inappropriate title and spoken word appeared); downloads deleted.
- ccMixter: API works; file downloads require a Referer header (hotlink
  protection) — not circumvented.
- Internet Archive / Musopen (curated, official route): only 2 items carry an explicit
  licence (Public Domain Mark); both are offered only as a large ZIP/torrent, no single
  audio files - not fetched.
Music in TRAINING is desirable, not mandatory. The independent evaluation (E1) MUST include
music confusers: these can be licensed tracks the user selects from an official source
and plays during the on-device test (licence + URL recorded per track), never used for training.
Supported path for training data: the user places licensed files under `ml/data/raw/extra/` and
lists them in `ml/manifest/extra_music.csv` (columns as `sources.csv`, with
licence, attribution, url and one group per artist); `prepare_sources.py` refuses
rows without licence/attribution.

## Remaining (after the freeze)
1. On-device acoustic evaluation E1/E2 with the frozen image (`env:netmute`/`env:net`), playlist
   `ml/manifest/playback_test.csv` (24 cry, 15 speech, 15 household, 2 music + live silence episodes),
   runner `tools/hw/evaluate_acoustic.py` — attended, laptop speaker at a recorded volume.
2. Device-domain training capture is no longer used for training (the user chose to freeze from files on
   2026-11-19); device captures may only serve as evaluation.

## Overnight development 2026-11-20 — candidates C2/C3 (NOT exported) and the next step
**HW-07 is a USED evaluation** (its observations informed this work; never presented as untouched again).
**Diagnosis** (`ml/reports/diag_hw07.json`, no fitting): the frozen model on the original files (digital path) fires on
**24/24** HW-07 cry clips and 0/32 non-cry clips, but the board fired on 6/24 → not a model-capacity or confirmation-logic
problem but the acoustic path. Board cry windows had median level −12.5 nats vs −7.9 digital, ≈ 0.6 nats above the
room floor (≈ −13.1): laptop playback at 29.7 cm arrives ≈ 20 dB weaker, only a few dB above room noise. Pipeline
finding: `features.c` counts voiced (cry-pitch) frames only above an **absolute** −12 nats (≈ −48 dBFS) gate, which
faint cries fall under. Sample rate, framing, scaling, slot and C/Python feature parity were checked and are correct.
**Method** (`ml/c2/BENCHMARK.md`, declared before scoring; amendments 1–5 recorded with reasons, incl. one disclosed
post-hoc correction): playback-path SIMULATION (band-limit, EQ, reverb, active level −60…−15 dBFS, room noise
−62…−45 dBFS, environmental noise, 1–2 s lead-in); simulated cry levels match HW-07's measured levels (B2 median −12.61
vs −12.54); 5-fold group CV on the train split for selection; validation scored once.
**C2** = same features + simulation training: no CV point met the false-alarm caps. **C3** = C2 + extractor BMFEAT2
(voicing gate relative to a tracked noise floor; `src/cand_c3/features_c3.c`): met the caps in CV.
**Validation (scored once; pooled simulated playback B1–B3, 195 cry / 1,287 non-cry renditions):**
| | recall | precision | false-alarm rate | clean precision |
|---|---|---|---|---|
| baseline cry-a021629081 (2-of-3, 0.94) | 0.615 | 0.706 | 3.9 % | 0.882 |
| C3 P1 (3-of-5, 0.97) | 0.533 | 0.776 | 2.3 % | 0.923 |
| C3 P2 (2-of-4, 0.98) | 0.733 | 0.722 | 4.3 % | 0.871 |
Neither point passed the predeclared export rule (P1: recall below baseline; P2: false alarms above baseline), so **no
candidate was exported**; the engineering targets (recall ≥ 0.85, precision ≥ 0.90) were not reached. Validation
false-alarm rates were about twice the CV estimates. Main false-alarm sources: harmonic sounds (siren, cat, laughing,
church bells, hen, dog). These are SIMULATION results, not board measurements.
**Remaining cause and next step:** the simulated path is only an approximation of the real speaker/room/microphone
path at 30–40 cm. HW-08 (`docs/hardware/hw08_capture_session.md`) captures real board-domain BMFEAT2 windows of
train/val clips (never test) to train and select a C4 on real data; the fresh final evaluation is preregistered in
`docs/hardware/next_final_evaluation.md`. Experiments kept: `ml/data/c2`, `ml/data/c3` (git-ignored),
`ml/reports/c2_*`, `ml/reports/c3_*`.

## C3D — C3 trained with real board captures (2026-11-20; offline; NOT exported, NOT on the board)
Protocol declared before any fit (`ml/c2/BENCHMARK.md` "Candidate C3D"; hash and selection hash in
`ml/reports/c3d_protocol_declared.json`). Code `ml/c2/c3d.py`; reports `ml/reports/c3d_selection.json`,
`c3d_validation.json`, `c3d_posthoc_roomtone.json`; model `ml/c2/model_c3d.json` (`cry-c3d-c1c2138607`, BMFEAT2,
MLP 72-48-1). No firmware source was generated; nothing was uploaded.

**Data.** HW-08 board captures (onboard microphone M1, laptop speaker, 100 %, A4-measured 29.7 cm, one room, one
day): t30 = 100 train-split clips + 10 silences (755 kept windows after the alignment salvage), added to the C3
simulated training renditions with each device window repeated w times; v30f = Codex's reduced validation manifest
(15 cry, 6 speech from 3 speakers, 1 music, 8 household) + 10 silences, captured with timed playback.

**Selection (train split only, 5-fold group CV; device trials D30 = 40 cry / 70 non-cry).** Recall priority:
max D30 recall with D30 false alarms ≤ 2/70, simulated playback FA ≤ 2.5 %, clean FA ≤ 1.5 %.
| w (device weight) | best feasible point | D30 CV recall | D30 FA | sim playback recall / FA |
|---|---|---|---|---|
| 0 (sim only = C3 data) | 2-of-4 @ 0.98 | 0.375 | 1/70 | 0.695 / 2.4 % |
| 10 | none feasible | — | — | — |
| **40 (selected, point R)** | **3-of-5 @ 0.90** | **0.750** | 2/70 | 0.602 / 2.1 % |
The strict point S (0 device false alarms, 1.2 % / 0.8 % sim caps) does not exist: no threshold reached 0/70.
CV trade-off for w = 40 (best D30 recall per allowed D30 false alarms, sim caps NOT applied):
| D30 FA ≤ | rule | D30 recall | sim playback recall / FA | clean FA |
|---|---|---|---|---|
| 1/70 | 3-of-5 @ 0.99 | 0.550 | 0.462 / 0.9 % | 0.4 % |
| 2/70 | 3-of-5 @ 0.80 | 0.775 | 0.643 / 2.9 % | 1.4 % |
| 3/70 | 2-of-4 @ 0.90 | 0.825 | 0.774 / 4.5 % | 3.3 % |
| 6/70 | 3-of-5 @ 0.30 | 0.875 | 0.748 / 6.2 % | 3.0 % |

**Validation (scored once, point R).**
| | cry recall | false alarms | precision |
|---|---|---|---|
| v30f device, C3D R | **8/15 = 0.53** (95 % CI 0.30–0.75) | **1/25** (CI 0.7–19.5 %; 1 in 193 s non-cry audio ≈ 18.7/h) | 0.89 |
| sim validation, C3D R | 0.585 | 3.3 % | 0.726 (clean 0.908) |
| sim validation, frozen baseline (matched BMFEAT1 renditions) | 0.615 | 3.9 % | 0.706 (clean 0.882) |
On-device baseline reference (NOT matched; HW-07, USED, different clips, same room/distance/volume): 6/24 = 0.25 recall,
0/37 false alarms. No matched baseline exists on the device windows (BMFEAT2 vs BMFEAT1 differ in [66]/[67]).
Predeclared credibility test: PASSED on all three conditions ((a) recall lower bound 0.301 > 0.25 — a narrow margin;
(b) 1 ≤ 2 false alarms; (c) sim FA and clean precision not worse than the baseline). The sim-validation renditions were
used for the second time (C3 P1/P2 first).

**Post-hoc room-tone finding (after validation; changes nothing; `ml/reports/c3d_posthoc_roomtone.json`).** The one
false alarm was a **silence** trial. 5/10 v30f silences reached p ≥ 0.90 (9/53 room-tone windows), versus 0/10 t30
silences out-of-fold. The v30f room tone was only ≈ 0.28 nats louder (−13.99 vs −14.27 nats) with slightly higher
harmonicity. The model separates faint cries (≈ 0.6 nats above the floor at 29.7 cm) from room tone by very small
level/spectral differences learned from ONE room session, so it is **fragile to small room changes**; one alarm
episode in 54 s of continuous room tone is consistent with anything from ≈ 2 to ≈ 370 alarms per hour. The trial-level
false-alarm rate (1/25) therefore likely understates false alarms in continuous use.

**Interpretation and limits.** C3D trades a little simulated recall for more device recall (device CV 0.75 →
validation 0.53; sim 0.615 → 0.585 vs baseline). Device validation is small (15 cry / 25 non-cry trials; 3 speech
speakers; 1 music clip), shares room, speaker, distance, volume and day with its training capture (optimistic for
generalisation), covers one distance only (36.4 cm deferred), uses the onboard microphone (PROVISIONAL), and its cry
labels rest on timed playback; the t30 training labels rest on bounded playback starts. v30f is now a USED validation
set. **Recommendation:** despite the formal pass, do not take C3D to a hardware evaluation as is: the room-tone
fragility is a material false-alarm risk. A next candidate needs room-tone variety (silence captured at several times /
room conditions, train split) and a fresh protocol; the final test split and final playlist remain untouched.

## C3E — room-noise robustness with ambient negatives (2026-11-20; offline; NOT credible → not frozen, not exported)
Data: Codex's HW-08 ambient package (`$env:USERPROFILE\Documents\ChatGPT\JP\output\hw08_ambient_reuse`; nap
interval 08:00–10:04:30Z, before the unexplained restart; user confirmed no baby nearby and no cry playback). Every
window was re-derived **bit-exactly** from the session serial log (train 3,511 / development 1,461 / reserved 1,139;
contiguous time blocks with 10-min buffers). Label: ambient non-cry, not "silence". Disclosed: the board's running
model (baseline weights on BMFEAT2) logged 3 cry events in this interval (2 in train, 1 in development) — kept as
non-cry per the user's confirmation. **Reserved holdout: never opened** (no model scored it).

**Diagnosis first (`ml/diag/ambient_diag.py` → `ml/reports/ambient_diag.json`; ambient train/dev only).**
C3D on continuous ambient audio: **34 alarm episodes/h** on the train hour (10.5 % of windows ≥ 0.90; 15 of them in
the first 5-min block), 0 in the 25-min development block. Counterfactual feature-group replacement (by the t30 room-
tone median): level [64] 34→29, spectral shape [0–31] 34→**6**, harmonicity 34→18, band std 34→16 → **the level
(gain) is a minor factor; the earlier "≈0.28-nat louder room" explanation is not supported.** The model reacts to the
room tone's normal spectral drift. Refitting the C3D recipe: w=0 → 1/h, **w=10 → 116/h**, w=40 → 34/h (C3D reproduced
exactly) → the cause is the **device-window weighting**: the only device negatives were 601 windows (mostly loud
speech/music, 54 room-tone), while device cries sit ≈ 0.6 nats above room tone, so the model learned "quiet board-room
spectrum ⇒ cry", unstably (w=10 worse than w=40). Repetition (w) adds weight, not diversity.

**C3E protocol** (`ml/c2/BENCHMARK.md` "Candidate C3E", hash before any fit; `ml/c2/c3e.py`): 12 configs = device
weight {10, 40} × ambient-train repetition {0, 1, 4} × inputs {all72, no64 (level input removed)}; 5-fold CV with
ambient folds as contiguous ~12-min chunks; continuous false alarms = alarm episodes (rising edges of the k-of-n state)
per hour.
CV (out-of-fold): every config **without** ambient negatives gave **57–70 episodes/h** on held-out ambient chunks;
with them 0–6/h. Selected R2: device weight 40, ambient ×1, **no64**, 3-of-5 @ 0.90 — D30 CV recall **0.775**, D30 FA
1/70, **0 episodes in 60 min**, sim playback recall 0.584 / FA 2.1 %.

**Development validation (scored once, `ml/reports/c3e_devval.json`, model `cry-c3e-98a8e9bdb6`):**
| | C3E R2 | C3D |
|---|---|---|
| ambient development, 25 min continuous | **0 episodes** (95 % CI 0–8.9/h) | 0 episodes |
| v30f silences, max p | all ≤ 0.10 | 5/10 ≥ 0.90 |
| v30f non-cry trial false alarms (USED set) | **0/25** | 1/25 |
| v30f cry recall (USED set) | **6/15 = 0.40** (CI 0.20–0.64) | 8/15 = 0.53 |
| sim validation playback recall / FA (3rd use) | 0.600 / 2.6 % (baseline 0.615 / 3.9 %) | 0.585 / 3.3 % |
Credibility test: (a) ambient ≤ 1 episode PASS, (b) v30f recall ≥ 8/15 **FAIL**, (c) v30f FA PASS, (d) sim vs baseline
PASS → **NOT credible: not frozen, no candidate prepared, reserved holdout left unopened.**

**Remaining limitation (descriptive, post-hoc; nothing tuned on it).** The room-noise false-alarm problem is fixed in
every measurement available (CV, 25-min development stream, v30f silences). What is not established is **cry recall
at 29.7 cm on the board**: C3D and C3E disagree on 7/15 v30f cry trials (C3E +2, −4; exact McNemar p ≈ 0.69), so 6/15
vs 8/15 is not a meaningful difference — the 15-trial set cannot distinguish the two. Misses are mostly faint,
intermittent cries whose windows reach p ≈ 1.0 only once or twice (breathing pauses), so the 3-of-5 rule is not met.
Device CV recall (0.75–0.78) has twice overstated the v30f result (0.53, 0.40). A credible recall claim needs a larger,
independent cry set (more clips and speakers, the second distance), not more weighting of the same 40 t30 cry clips.
Status: v30f is now used twice; the ambient development block is USED; the reserved ambient holdout is unopened; the
test split and final playlist are untouched; no firmware change, upload or reset.

## C3F — declared before its data exist; HW-09 cry capture PREPARED (2026-11-20; nothing captured, trained or uploaded)
- C3E stays FAILED (not exported). Training-data-only analysis: the C3E recipe misses ESC-50 cries out of fold (2/6 vs
  Donate-a-cry 29/34); misses are not a level effect; looser rules cost 3–5 ambient alarms/h
  (`ml/reports/c3f_miss_analysis.json`). Out-of-fold recall still rises with the number of board cry groups
  (0.33 / 0.58 / 0.66 / 0.775 at 25–100 %; `ml/reports/c3f_learning_curve.json`).
- Protocol: `ml/c2/BENCHMARK.md` "Candidate C3F" (hash `ml/reports/c3f_protocol_declared.json`); code `ml/c2/c3f.py`.
  Fixed C3E configuration + 16 new train-partition board cries; rule chosen in CV under the same room-noise caps;
  model frozen before validation; validation once on 20 new val-partition cries + 4 silences + the reserved ambient
  holdout (first opening). Acceptance needs ≥ 13/20 (≥ 5/10 per distance), not below C3D/C3E on the same trials,
  ≤ 1 holdout episode, 0/4 silence alarms, and sim FA no worse than baseline.
- Capture package: `docs/hardware/hw09_cry_capture.md` (40 trials, ≈ 5.5 min playback, 29.7 + 36.4 cm, reuse of the
  installed netfeat_c3 image confirmed by a byte-for-byte read-only probe; no upload). Awaiting approval.
- 2026-11-21 (C3F amendment 1, before data): the room is not silent (chopping, chickens). The 4 no-playback trials
  are ambient non-cry with the operator's description; every trial gets an operator flag (n / a / o = clearly
  obscured) entered before any score exists. Flags are metadata only — nothing is dropped or replaced; recall by flag
  is reported descriptively.

## C3F result (2026-11-21; offline) — FAILED criterion (a) at the training stage; NOT frozen, NOT validated
- Data: sim train + t30 (HW-08) + HW-09 training blocks `h9t30` (nominal ~30 cm, edge-to-edge; clip 8 with the board
  beside the laptop) and `h9t36` (nominal ~35–36 cm, edge-to-edge) + ambient train. Speaker-to-microphone distances unknown
  (amendment 4). Fixed C3E configuration; 5-fold CV (`ml/reports/c3f_oof.log`, `c3f_selection.json`).
- Only ONE rule point met all caps: 3-of-5 @ 0.99 → CV cry recall **31/56 = 55.4 %** (95 % CI 42–68 %) < 0.70.
  By block: HW-08 t30 24/40 (60 %), h9t30 3/8, h9t36 4/8; Donate-a-cry 29/43, ESC-50 2/13. Non-cry: device 1/70
  (1.4 %, CI 0.3–7.7 %), ambient train 0 episodes in 60 min (CI 0–3.7/h), sim playback FA 36/4128 (0.87 %), clean 5/1376.
- Why (`ml/reports/c3f_cv_diag.json`, training data only): all 62 rule points with CV recall ≥ 0.70 break the
  ambient cap (≤ 2/h) AND the device non-cry cap (≤ 2/70). E.g. 3-of-5 @ 0.90: recall 40/56 (71 %) but 4 ambient
  episodes/h and 3/70 non-cry FA. Adding the new cries made the model fire more on room sound than C3E (0 → 4
  episodes/h at 0.90), so the cap forced 0.99, which costs recall.
- Consequence (per protocol): no freeze, no `model_c3f.json`, validation NOT run. The HW-09 validation blocks
  (20 cries + 4 ambient) remain **unscored** and the reserved ambient holdout remains **unopened** — both still
  available to a future, newly declared candidate. No on-board accuracy exists for any candidate.

## Finishing pass 2026-11-21: audit + C3G (one candidate; FAILED criterion (a); not frozen, not validated)
- Audit (`ml/reports/c3g_audit.json`, training data + code): (1) global positive oversampling made board-domain cry
  outweigh board non-cry ≈ 1.43 : 1 — the one concrete, correctable issue found; (2) host extractor resets per clip vs
  continuous on the board — only the noise-floor tracker carries state and it re-converges within the sim lead-in, so
  no material mismatch; (3) C3F's room-noise alarms (08:04–08:18Z) are ordinary room sound, not the disclosed board
  cry events; (4) ambient ×1 vs device ×40 weighting is uneven but ambient ×4 was already tried in C3E.
- C3G (declared before training, `ml/c2/BENCHMARK.md` "Candidate C3G"; `ml/c2/c3g.py`): C3F + per-domain class
  balance only. CV: **0 rule points within the caps** → criterion (a) FAIL; nothing frozen or validated. At 3-of-5:
  0.90 → 36/56 recall, 7 ambient episodes/h; 0.99 → 27/56, 5/h (C3F: 40/56, 4/h and 31/56, 0/h)
  (`ml/reports/c3g_cv_diag.json`). The hypothesis is not supported: rebalancing increased room-noise alarms.
- Status: every candidate C2–C3G is recorded with its outcome; none exported. HW-09 validation blocks and the
  reserved ambient holdout remain UNSCORED. No further training round was started.

## Training-label audit + C3H (2026-11-21; one candidate; FAILED criterion (a); not frozen, not validated)
- Trigger: Codex `training_label_audit.json` (11/77 HW-09 training positives "quiet" by source energy; suspected only).
- Re-audit (`ml/diag/label_audit_device.py` → `ml/reports/label_audit_device.json`; training data only, no model
  output): rule-level mismatch confirmed — HW-09 training cries were labelled by playback containment only, while t30
  and the simulation also drop windows > 3 nats below the clip maximum. Window-level, low level alone was not
  accepted as "no cry": a window counts as confirmed no-cry only if, under every admissible playback alignment, its
  source interval contains no voiced (harm > 0.6, > floor + 1 nat) or loud (> floor + 3 nats) frame. Result 3/231
  training positives (h9t36 2, t30 1; unvoiced sound ≤ floor + 2.9 nats, e.g. breathing/handling — a pause in
  phonation, not digital silence). Codex's 11: 2 confirmed, 5 mostly pause but with cry content, 4 cry (faint).
- C3H (declared and hashed before training: `ml/c2/BENCHMARK.md` "Candidate C3H", `ml/reports/c3h_protocol_declared.json`):
  C3F + those 3 windows excluded (`ml/reports/c3h_label_exclusions.json`); originals unmodified. CV: 3 rule points
  within the caps; best 3-of-5 @ 0.97 → recall **36/56 = 64 %** (Wilson 95 % CI 51–75 %; t30 27/40, h9t30 5/8,
  h9t36 4/8; Donate-a-cry 33/43, ESC-50 3/13), device non-cry 2/70 (at the cap), ambient 1 episode/60 min,
  sim playback FA 1.4 %, clean FA 0.5 % → criterion (a) (≥ 0.70) **FAIL**; freeze refused; nothing validated.
- Note: C3F's feasible point was 31/56 at 0.99. The 5-trial difference comes from changing 1.3 % of board positive
  rows plus retraining variation and a different rule threshold; it is not evidence of a label-driven gain.
- HW-09 validation blocks and the reserved ambient holdout remain UNSCORED. No capture, sweep or further round.

## Candidate C4 — short-time spectral patches (2026-11-27; FAILED selection; not frozen, not validated)
- Trigger: HW-10 PCM R2 (Codex, `bca182_pcm_snapshot_r2_20261126/RESULT.md`): the board's raw audio at ~30 cm keeps
  the band pattern of all four quieter cries, but the frozen detector alerted on 0/4 quiet and 1/4 standard cries
  (offline replay). Full-band the quiet cries sit at the room level (≈ −53.5 dBFS); in 250–4000 Hz they are ≈ 3–5 dB above it.
- Declared and hashed before any C4 feature, model or score (`ml/c4/PROTOCOL.md`, `ml/reports/c4_protocol_declared.json`):
  unchanged firmware frame front end (`feat_cli --frames`), stateless 1.024 s patches every 256 ms (per-band
  order-statistic floor subtraction, 64 ms pooling, harmonicity, spectral envelope, 2 level scalars = 562 inputs),
  MLP 562→32→1 (existing recipe), band-limited (250–4000 Hz) audibility labels, quiet condition BQ (−62…−56 dBFS
  over a −56…−52 dBFS floor) + quiet augmentation; train split minus the six snapshot source groups; same folds,
  rule grid and false-alarm caps (1.2 %/0.8 %, fallback 2.5 %/1.5 %) as C2/C3.
- Result (5-fold group CV, training data only): **no rule point within even the fallback caps** → C4 FAILS; freeze
  refused; the sim validation renditions and the 12 HW-10 snapshots were **not scored**. Lowest false-alarm rates on the
  grid: playback 10.7 %, clean 7.1 %, BQ 5.2 % (caps 2.5 % / 1.5 % / 2.5 %). At the strictest point (3-of-5 @ 0.99):
  playback recall 860/948 = 0.91 (B2 0.90, quiet BQ 184/316 = 0.58), but 441/4116 non-cry false alerts (10.7 %).
  Diagnosis (`ml/reports/c4_cv_diag.json`): patch AUC 0.92; 4–5 % of non-cry patches score ≥ 0.99, mostly harmonic
  sounds (speech, cat, siren, hen, sheep, bells). The level-normalised patches recover quiet cries in simulation
  but do not separate them from other voiced sounds with this model size and data.
- No hardware evaluation package was prepared (C4 did not clear). The frozen baseline (FROZEN OK), reserved final
  clips, HW-09 validation blocks and the reserved ambient holdout are untouched. Board OFF with PCM R2 image b69914bd.

## Candidate C5 — C4 + one-second context + fold-internal hard negatives (2026-11-27; FAILED selection; not frozen, not validated)
- Declared and hashed before any C5 feature/model/score (`ml/c5/PROTOCOL.md`, `ml/reports/c5_protocol_declared.json`):
  C4 patches and quiet-cry labels unchanged (cached patches reused; every re-rendered train/val rendition reproduced
  them exactly); + the 72 BMFEAT1 one-second statistics over the same 64 frames as model INPUTS (no gate by the old
  detector); + up to 15 000 hard negatives per fit, mined with inner half-split models inside that fit's own training
  groups only. Same caps as C4; selection key = quiet-cry (BQ) recall first.
- Mining targeted the intended sounds (fold 0 top: speech 2465, siren 1435, cat 986, hen 774, dog, frog, laughing,
  bells, cow, car horn, trumpet, sheep; `ml/reports/c5_mining.json`).
- Result (5-fold group CV, training data only): **no rule point within even the fallback caps** → C5 FAILS; freeze
  refused; sim validation and the 12 HW-10 snapshots **not scored**. False alerts fell versus C4 but stayed above the
  caps: lowest on the grid playback 4.5 % (C4 10.7 %), clean 3.9 % (C4 7.1 %); caps 2.5 % / 1.5 %. At 3-of-5 @ 0.99:
  quiet (BQ) cries 146/316 = 0.46 (C4 0.58), playback cries 817/948 = 0.86, playback non-cry false alerts 186/4116,
  clean 53/1372, quiet non-cry 25/1372, silence 0/320 (`ml/reports/c5_cv_diag.json`).
- No board comparison prepared. Frozen baseline, reserved final clips, HW-09 validation trials and the room-noise
  holdout untouched; board OFF (PCM R2 image b69914bd); no playback, upload or Git.

## C6 — frozen detector + Google YAMNet score combination (2026-11-29; laptop comparison; FAILED its check; stopped)
- Declared and hashed before any C6 clip was scored, apart from a declared 3-group output-shape smoke test
  (`ml/c6/PROTOCOL.md`, `ml/reports/c6_protocol_declared.json`). The harness first reproduced all 144 published
  benchmark scores exactly. Weights and thresholds were saved before the check (`ml/reports/c6_frozen.json`), and the
  check ran once (`ml/reports/c6_results.json`).
- Two benchmark problems were corrected. (1) All 128 earlier clips were in the frozen detector's training split, so
  C6 calibrated on out-of-fold refits of the frozen recipe (148 cry / 927 non-cry train groups) and checked the real
  frozen model on 20 cry / 296 non-cry `val` groups. The HW-09 source groups were excluded. (2) The benchmark's YAMNet
  gain depended on the clean/quiet label; C6 uses one label-blind rule.
- Method: per-window logistic regression on the two logits, same three windows, 2-of-3. Caps on 296 check clips:
  4 clean and 7 quiet false alerts.

| arm (check) | clean cries /20 | quiet cries /20 | clean false /296 | quiet false /296 |
|---|---|---|---|---|
| frozen as deployed (0.94) | 17 | 2 | 5 | 1 |
| frozen, shared windows (0.94) | 19 | 4 | 10 | 1 |
| frozen, shared windows, development threshold | 20 | 8 | 12 | 8 |
| YAMNet, development threshold | 17 | 9 | 5 | 2 |
| either model | 20 | 10 | 14 | 3 |
| **combination** | **20** | **12** | **10** | **2** |
| reference: benchmark YAMNet setting (label-dependent gain, 1/256) | 20 | 15 | 10 | 14 |

- Result: **S1 FAIL** (clean false alerts 10/296 = 3.4 %, cap 1.5 %; quiet 2/296 = 0.7 % is within its cap). S2 passed
  (10 quiet cries found only by the combination, 0 only by frozen; exact one-sided McNemar p = 0.001) and S4 passed.
  S3 passed only vacuously, because **no arm met the clean cap**, including the frozen detector (5/296 = 1.7 %).
  Wilson 95 % intervals: combination quiet recall 39–78 %, clean false alerts 1.8–6.1 %.
- Development had looked better (combination 69/148 quiet cries, 13/927 clean and 4/927 quiet false alerts; best
  single model within the caps 46/148). The clean false-alert rate did not carry over (1.4 % → 3.4 %).
- The quiet gain is promising but unconfirmed within the caps: 20 cries, one excerpt each, simulated quiet
  conditions. Some check cries had been used before (v30f, earlier simulated validation), and `val` chose the frozen
  model's architecture and threshold. These check groups are now spent for this idea. No retuning, distillation or
  RT-Spark fit test was done.

## C7 — C6 plus eight YAMNet class scores (2026-11-30; development screen only; FAILED; stopped)
- Declared and hashed before full scoring, after a disclosed three-clip smoke test (`ml/c7/PROTOCOL.md`). The added
  classes are Crying/sobbing, Whimper, Speech, Laughter, Baby laughter, Cat, Meow and Creak. The model is L2 logistic
  regression (C = 0.1) with 2-of-3, no veto and no category weights. It uses Codex's separate fit, threshold and scoring
  folds on the 1,075 C6 development groups.
- Screen limits: at least 126/148 clean and 89/148 quiet cries; at most 13/927 clean and 23/927 quiet false alerts.

| arm | clean cries /148 | quiet cries /148 | clean false /927 | quiet false /927 |
|---|---|---|---|---|
| **C7 candidate** | 142 | 83 | 15 | 27 |
| C6, same folds | 145 | 62 | 20 | 11 |
| Codex strongest window (check-informed weights) | 143 | 84 | 9 | 18 |
| reference: strongest window without those weights | 141 | 82 | 8 | 16 |

- C7 missed the quiet-recall limit and both false-alert limits. It found more quiet cries than C6, but with more quiet
  false alerts (cat 1 → 8, speech 1 → 6), so this is not a gain at equal false alerts. Strongest window was best within
  both false-alert limits, but 5 quiet cries short. No arm passed, and nothing was frozen.
- Codex's weighted categories match those behind C6's clean false alerts on the spent check set, so that arm is flagged.
- No independent check was run because there are no unused non-cry groups. No board recording was used. The four planned
  non-cry snapshots at 40 cm are invalid. Full report and next steps: `ml/c7/REPORT.md`.

## C8 — clip-level scorer against the strongest-window reference (2026-11-30; development only; SKIPPED)
- Declared and hashed before its only run (`ml/c8/PROTOCOL.md`). It used cached C6/C7 development inputs, C7's folds and
  label-blind gain. The 14 inputs are the strongest-window score, two neighbour-support scores, eight acoustic
  measurements and three differences from neighbours. C7's reference alerts and thresholds were reproduced.

| arm | clean cries /148 | quiet cries /148 | clean false /927 | quiet false /927 |
|---|---|---|---|---|
| gate | ≥ 126 | ≥ 89 | ≤ 13 | ≤ 23 |
| unweighted strongest window (reference) | 141 | 82 | 8 | 16 |
| **C8 clip scorer** | 141 | 80 | 5 | 20 |

- C8 did not find more quiet cries than the reference (gained 7, lost 9), so it was skipped. Both arms missed only the
  quiet-recall gate. Nothing was frozen. All of these groups have been used repeatedly, so the results are provisional.
- No model should run on Codex's fresh set yet. The intake steps, held evaluation plan, cry-label status, and source
  licence and overlap checks are in `ml/c8/HANDOFF.md`.

## Fresh evaluation runner (2026-11-30; synthetic tests only; not run on evaluation data)
- `ml/fresh_eval/runner.py` requires a frozen candidate that passed all four development gates, its threshold, versioned
  preprocessing (`BCA182-PRE-1`), and hashes for both manifests. Any duplicate, overlap or file mismatch stops scoring.
- It reports clean and quiet cry detections, false alerts, Wilson intervals and gates by source group, for the candidate
  and the deployed reference. Each set is scored once; an interrupted run can resume with the same lock.
- 56 synthetic tests pass. It is not ready to score: there is no eligible candidate, and the C6-cache check is still
  to do. See `ml/fresh_eval/HANDOFF.md`.

## C9: first eight YAMNet blocks with a small head (2026-11-30) — FAILED VERIFICATION, not for board use
- C9 used the first eight int8 YAMNet blocks (to tensor 77), BMFEAT1 and a logistic head. Each score covered two
  consecutive 1.024 s board windows. The declared screen used the 1,075 development groups and their existing folds.
- Screen: 140/148 clean and 108/148 quiet cries; 4/927 clean and 23/927 quiet false alerts. It met all four targets,
  with no margin on quiet false alerts (limit 23).
- **Low-pass check (3.6 kHz on every clip): 402/927 clean and 60/927 quiet false alerts, so the declared shortcut rule was
  met.** 135/148 cries come from 8 kHz files, but all non-cries come from 16 or 44.1 kHz files. Other models using these
  sources may be affected; this was not tested.
- The C network matched LiteRT exactly on 144/144 windows, but the full C version changed one alert (24 quiet false
  alerts). At the board's timing, quiet false alerts were 28–30 at all four start positions.
- Flash fits (about 744 KB of 1,049 KB). RAM is short by at least 640 bytes. Estimated time per window is about 1.1 s,
  not measured. A small check of 12 board recordings found 4/8 cries and 0/4 control alerts; it did not affect the result.
- No final model was exported, and C9 was not retuned. Full results and next steps: `ml/c9/HANDOFF.md`.
