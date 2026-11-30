# RESUME — BCA182 Project 1 Smart Baby Monitor

## LATEST: C9 (first 8 YAMNet blocks + small head) FAILED VERIFICATION (2026-11-30) — DO NOT USE; nothing exported or uploaded; no Git
- The development screen met all four targets (140 clean and 108 quiet cries of 148; 4 clean and 23 quiet false alerts
  of 927). **That result is misleading:** with every clip low-passed at 3.6 kHz, false alerts rose to 402 clean and 60 quiet.
- Cause: bandwidth follows the label. 135/148 cries come from 8 kHz files; all 927 non-cries come from 16/44.1 kHz files.
  Earlier models may share this shortcut (not tested).
- Also failed: C version, quiet false alerts 24 (limit 23); board timing, 28–30. RAM is over by at least 640 bytes.
  Speed is an estimated ~1.1 s per 1.024 s window, not measured. Board recordings: 4/8 cries, 0/4 controls.
- Next: audit the frozen model and YAMNet for the bandwidth shortcut, then match bandwidth across classes and on the
  board before any new model. Check bandwidth in Codex's fresh set before locking it. Read `ml/c9/HANDOFF.md`.

## LATEST: FRESH EVALUATION RUNNER READY (2026-11-30) — synthetic tests only; DO NOT RUN YET; no Git
- `ml/fresh_eval/runner.py` (fingerprint, lock, check, run): 56 synthetic tests pass. No fresh data was opened, and no
  real lock, used-data record or score exists. Commands and formats are in `ml/fresh_eval/HANDOFF.md`.
- Still needed: an eligible frozen candidate (none now; C7, C8 and the strongest-window reference are refused), the
  C6-cache check on development clips (script not written), and Codex's final manifests and hashes.

## LATEST: C8 (clip-level scorer, development only) DID NOT BEAT THE REFERENCE, SKIPPED (2026-11-30) — nothing frozen; no Git
- C8 vs unweighted strongest window: quiet cries 80 vs 82 (gate ≥89); clean cries 141 vs 141; clean false alerts
  5 vs 8; quiet false alerts 20 vs 16. Both meet every gate except quiet recall. Results are provisional.
- Fresh non-cry set: do the metadata and label intake, hash the manifest, then HOLD. Do not run any model on it yet.
- Cries: the 190 queue labels are blank, and its IDs are app installs, not infants. Best match: EnesBabyCries1A, but no
  dataset licence was found. Backup: CryCeleb (short clips, gated access). Read `ml/c8/HANDOFF.md`.

## LATEST: C7 (C6 + 8 YAMNet class scores, laptop only) FAILED ITS DEVELOPMENT SCREEN (2026-11-30) — nothing frozen or uploaded; no Git
- C7: clean/quiet cries 142/148, 83/148; clean/quiet false alerts 15/927, 27/927 (limits: ≥126, ≥89, ≤13, ≤23).
  Best within the false-alert limits: Codex strongest window (143, 84; 9, 18), 5 quiet cries short. Its category
  weights match the C6 check failures; without them: 141, 82; 8, 16. No arm passed.
- No independent check: there are no unused non-cry source groups. The four planned non-cry snapshots at 40 cm are invalid.
- Next: get approval for fresh non-cry audio and verify new cry labels before testing another model. Read `ml/c7/REPORT.md`.

## LATEST: C6 (frozen + YAMNet, laptop only) FAILED ITS CHECK (2026-11-29) — nothing uploaded; no Git
- Check on val groups: quiet cries 12/20 vs frozen 2/20 (p = 0.001), but clean false alerts 10/296 vs 4 allowed.
  No arm met the clean cap. No retuning, distillation or board-fit work; these check groups are spent for this idea.
  Details: last section of `docs/ml.md`, `ml/c6/PROTOCOL.md`, `ml/reports/c6_results.json`.

## LATEST: C5 FAILED (2026-11-27) — board OFF (PCM R2 image b69914bd); nothing uploaded; no Git
- C5 (C4 + one-second context + fold-internal hard negatives, `ml/c5/PROTOCOL.md`): no CV point within the fallback
  caps (lowest FA 4.5 % playback / 3.9 % clean vs caps 2.5 / 1.5) → failed; not frozen; sim val + 12 snapshots NOT
  scored; no board package. Details `docs/ml.md`, `ml/reports/c5_cv_diag.json`.

## LATEST: C4 FAILED (2026-11-27) — board OFF (PCM R2 image b69914bd installed); nothing uploaded; no Git
- C4 (short-time spectral patches, `ml/c4/PROTOCOL.md`, declared + hashed before features/models): no CV point within
  even the fallback false-alarm caps (lowest 10.7 % playback / 7.1 % clean) → failed; not frozen; sim val and the 12
  HW-10 snapshots NOT scored. No hardware package prepared. Details `docs/ml.md`, `ml/reports/c4_cv_diag.json`.

## LATEST: LABEL AUDIT + C3H DONE (2026-11-21 ~08:10 UTC) — board OFF; nothing uploaded; no Git
- Codex's suspected label issue (11/77 quiet HW-09 positives) re-audited on training data only
  (`ml/reports/label_audit_device.json`): 3/231 board training positives confirmed no-cry; the rest contain cry content.
- C3H = C3F minus those 3 windows (declared + hashed before training): CV 36/56 = 64 % under the caps → FAILED (a);
  not frozen, not validated. HW-09 validation + reserved ambient holdout still UNSCORED. No further round.

## LATEST: FINISHING PASS DONE (2026-11-21 ~13:50 local / 05:50 UTC) — board OFF; nothing uploaded; no Git
- Audit + one candidate C3G (per-domain class balance): FAILED criterion (a) (0 feasible CV points; more room-noise
  alarms). C3F stays FAILED. HW-09 validation + reserved ambient holdout still UNSCORED. No further training.
- Docs reconciled to HW-09 / C3D–C3G: report (§5 installed image, §6 F5 scope, §7, §9 + remaining table), requirements
  matrix, README, demo script (needs approved restore of the HW-04 image before filming).
- Open (user): student fields; instructor mic decision; demo video (+ restore-upload approval); HW-07 phone recording.
  Open (Codex): Acknowledge-all APK install; Git/tag.

## LATEST: C3F FAILED criterion (a) in CV (2026-11-21 ~12:55 local / 04:55 UTC) — NOT frozen, NOT validated; board OFF
- Only caps-feasible point 3-of-5 @ 0.99: CV recall 31/56 (55 %) < 0.70. Every point with recall ≥ 0.70 exceeds the
  ambient and non-cry caps (`ml/reports/c3f_cv_diag.json`). `docs/ml.md` "C3F result".
- HW-09 validation blocks UNSCORED; reserved ambient holdout UNOPENED (both still fresh). Amendment 4 documents the
  corrected edge-to-edge geometry (nominal ~30 / ~35–36 cm; speaker-mic distance unknown).
- Codex APK not installed by Claude (left to Codex).

## LATEST: HW-09 EXECUTED (2026-11-21 03:56–04:30Z) — board OFF (SW1), NO upload
- `evidence/hardware/hw09_20261121T0356Z/SESSION.md`: 40/40 trials (h9t30, h9v30, h9t36, h9v36), probe PASS (installed
  netfeat_c3 reused), one boot_id, buzzer muted. Deviations: t30 flags misread; board moved during t30 clip 8; IMU move
  04:22:22Z before v36 (unreported → F2 distance unconfirmed, asked); boot banner not captured. Amendments 2–3 declared.
- Next (offline, not started): C3F `ml/c2/c3f.py oof → select → freeze → validate` per BENCHMARK "Candidate C3F".
- Codex APK `android/dist/ack_all_54ce34b1.apk` NOT installed (separate approval).

## LATEST: C3F DECLARED + HW-09 PREPARED (2026-11-20 ~23:30 local / 15:30 UTC) — board OFF, NOT approved, nothing uploaded
- Offline (training data only): `ml/reports/c3f_miss_analysis.json`, `c3f_learning_curve.json`. C3E stays FAILED.
- Protocol `ml/c2/BENCHMARK.md` "Candidate C3F" declared before any HW-09 data (hash `ml/reports/c3f_protocol_declared.json`);
  pipeline `ml/c2/c3f.py` (oof → select → freeze → validate once); tests `ml/tests/test_c3f_helpers.py`.
- Package `docs/hardware/hw09_cry_capture.md`: 40 trials (16 train + 20 val new cry groups, 4 silences), 29.7 + 36.4 cm,
  ≈ 5.5 min playback, ≈ 30 min session, NO upload (installed netfeat_c3 image verified by new probe profile
  `--expect netfeat-hw08`). Approval text §9. Reserved ambient holdout still unopened.
- 2026-11-21 update (user: room not silent — chopping nearby, chickens outside): no-playback trials = AMBIENT NON-CRY with
  per-trial descriptions; per-trial operator flags n/a/o (`capture_training.py --flag-conditions --noplay-category ambient
  --noplay-trials N`), metadata only, never discard/replace; C3F amendment 1 declared before data; playback announced per block.

## LATEST: C3E (ambient negatives) DONE OFFLINE (2026-11-20 ~22:00 local / 14:00 UTC) — board OFF, nothing uploaded
- Codex ambient package verified bit-exact vs the HW-08 serial log. Diagnosis (`ml/reports/ambient_diag.json`): C3D's
  room-noise false alarms (34 episodes/h on ambient train) come from the device-window WEIGHTING, not gain/level.
- C3E (`docs/ml.md` last section; `ml/c2/c3e.py`): ambient negatives remove the room-noise alarms (CV 0/h; 25-min dev
  0 episodes; v30f 0/25 FA) but v30f cry recall 6/15 < C3D 8/15 → predeclared credibility FAILED → not frozen; the
  reserved ambient holdout is UNOPENED. 15 cry trials cannot separate C3D vs C3E (McNemar p ≈ 0.69).
- Remaining limitation: on-board cry recall at 29.7 cm is unestablished; needs a larger independent cry set.

## LATEST: HW-08 CLOSED + C3D OFFLINE (2026-11-20 ~21:15 local / 13:15 UTC) — board OFF (SW1), USB connected
- HW-08 `evidence/hardware/hw08_20261120T0708Z/SESSION.md`: board now holds the **netfeat_c3 capture image**
  (c0518509, not a product image). F5 PASS (trace). t30 train capture 110 trials; reduced F v30f 40/40 at 29.7 cm;
  36.4 cm DEFERRED. Deviations: speaker left unmuted ≈3 h after F (no playback); unplanned board restart 10:05Z,
  cause UNKNOWN (§5 stop; only K followed). K PASS.
- C3D (`docs/ml.md` last section): device-augmented C3, w=40, 3-of-5 @ 0.90. v30f (scored once): recall 8/15
  (CI 0.30–0.75), FA 1/25; predeclared credibility test passed narrowly. Post-hoc: room-tone fragility (5/10 val
  silences p ≥ 0.9) → NOT recommended for hardware as is; NOT exported; no firmware source written. v30f is now USED.
- Next options: more room-tone/train captures (new approval), fresh protocol for a C3E; or report C3D as a documented
  negative/partial result. Final test split + final playlist untouched. Baseline FROZEN OK.

## LATEST: OVERNIGHT CRY-DETECTION WORK DONE (2026-11-20 ~03:05 local / 19:05 UTC) — board OFF, waiting for the user
- Diagnosis (`ml/reports/diag_hw07.json`): frozen model fires on 24/24 HW-07 cry clips in the digital path vs 6/24 on
  the board → acoustic path (cry ≈ 20 dB weaker at 29.7 cm, ≈ 0.6 nats above room noise) + absolute voicing gate
  (−12 nats) in `features.c`. Pipeline (rate, framing, scaling, slot, parity, 2-of-3 rule) checked correct.
- Candidates (`ml/c2/BENCHMARK.md`, amendments 1–5): C2 (simulation training) no CV point met caps; C3 (+ relative
  voicing gate, BMFEAT2) met caps in CV; validation scored once: baseline R 0.615 / P 0.706 / FA 3.9 %; C3 P1 R 0.533 /
  FA 2.3 %; C3 P2 R 0.733 / FA 4.3 % → **predeclared export rule failed; NO candidate exported**; targets not reached.
- Prepared instead: HW-08 board-domain CAPTURE package (`docs/hardware/hw08_capture_session.md`; image `netfeat_c3`
  ELF c0518509…, BIN 250d29d5…, sectors 0–5, pin `prepared_HW-08.json`; guard batch HW-08) incl. F5 G rev 3 trace
  check (`stuck_alert_check.py --trace`). Preregistered fresh final-evaluation playlists + instructions
  (`docs/hardware/next_final_evaluation.md`). Tools: capture_training setup checks (+ `--splits val`, `--train`
  refused), evaluate_acoustic `--frozen/--freeze-script/--bounded-check` + reuse reporting.
- Firmware sources changed only behind macros used by `netfeat_c3` (task_monitor `#ALM` trace + rule override,
  task_health `#FEATCFG`/`#CRYCFG`); baseline frozen files byte-identical (FROZEN OK). PlatformIO cleaned `.pio/build`
  after the `platformio.ini` change: the baseline image is preserved in `evidence/hardware/images/` (63b2be03,
  hash-verified); copy it back into `.pio/build/netmute` only if a baseline re-upload is ever approved.
- Offline ALL PASS `evidence/offline/offline_checks_20261119T184951Z_overnight.json`.
- MORNING: (1) decide on HW-08 (approval text §7); (2) copy the HW-07 stale/offline screen recording into
  `evidence/hardware/hw07_20261119T1713Z/` (optional); (3) instructor microphone decision; (4) student fields, demo
  video, Git/tag (Codex).

## (earlier) HW-07 EXECUTED (2026-11-20 ~01:50 local / 17:50 UTC)
- `evidence/hardware/hw07_20261119T1713Z/SESSION.md`. F7 backend fix done first (offline ALL PASS).
- T1 F5 NOT EVALUABLE (rh 88 %, 3rd time). T2 light PASS. T4 PROVISIONAL onboard-mic cry evaluation 61/61:
  TP 6 FN 18 FP 0 TN 37 (recall 0.25, precision 1.00); 6/6 delivered; event → phone 2.6–5.5 s; capture → notification
  not measured. T3: server stale +20 s, offline alert +31.2 s; phone screen recording held by the user (not in
  evidence yet). E7 UNAVAILABLE. Step A deviation: SW1 switched on before the OFF check.
- Open: F5 (needs RH < 85 % at power-on); instructor microphone decision; copy the T3 recording into the evidence
  folder (optional); demo video; student fields; Git/tag (Codex).

## (earlier) HW-07 PREPARED, NOT APPROVED (2026-11-20 ~01:05 local / 17:05 UTC)
- One no-upload session: `docs/hardware/hw07_evidence_session.md` (T1 F5 → T2 light → T4 PROVISIONAL onboard-mic cry
  evaluation, 61 trials → T3 stale/offline screen recording during SW1 OFF). Setup: Speakers (Realtek(R) Audio),
  100 %, 40 cm measured with ruler/tape (or 30 cm with an A4 sheet). Approval text §9 has two blanks (distance method,
  reference instrument). Board OFF until approved.
- Tools for it (offline-tested): `evaluate_acoustic.py` S1–S4 setup checks + PROVISIONAL label + per-clip recheck;
  `stuck_alert_check.py` uptime settle + NOT EVALUABLE on interfering alarms; new `light_check.py`.
- Fault state: offline contract test only (`backend/tests/test_api.py`); finding F7 (firmware never fills `faults`;
  app "Audio fault" tile unreachable) — decision pending, not in HW-07. Offline ALL PASS
  `offline_checks_20261119T170157Z_hw07.json`.

## CURRENT STATUS (authoritative, 2026-11-20 ~00:50 local / 16:50 UTC) — entries below are dated history
- **Board OFF** (user instruction: keep it OFF). Flash = HW-04 image `env:netmute` ELF 63b2be03 (dark LCD + F1–F6 fixes).
- Verified on hardware: F1 (HW-05 F), F3 (HW-05 D), F6 (HW-06 H), F4 microphone response (HW-05 R, distance
  unverified), dark LCD panel photo (HW-05 D), F2 naming. HW-03 sensors/buzzer/app/restart results stand.
- **PENDING:** F5 hardware check (humidity ≥ 85 % blocked it twice); formal on-device cry evaluation E1/E2
  (**blocked by the instructor's microphone decision**); light-change test; stale/fault indication record; E7
  reference comparison; demo video; student fields; Git/tag (Codex). Instructions: `docs/hardware/remaining_tests.md`.
- O1 (232 s upload gap after HW-06 H): analysed offline — `evidence/hardware/hw06_20261119T1559Z/FINDING_O1_…md`;
  cause unconfirmed (leading hypothesis: laptop neighbour entry for the board's new address .100 misdirected,
  corrected by the board's ARP refresh at ~270 s); **no firmware change recommended** unless confirmed (then: DHCP
  address-conflict detection). Confirmation needs only the router client list (T5).
- Reconciled 2026-11-20: `docs/report/project_report.md`, `docs/requirements_matrix.md`, `README.md`,
  `docs/audio_microphone_decision.md` (M1 wiring corrected to LINPUT1/left), `docs/ml.md` (left slot; measured
  timing), `docs/report/demo_video_script.md`; HW-03 smoke timing erratum (press → phone 4.2 s, not "~1 s").
- Dark LCD user requirement (2026-11-19): DONE — implemented in 63b2be03, photographed in HW-05.

**UPDATE 2026-11-20 ~00:35 local (16:35 UTC) — HW-06 EXECUTED; K done; waiting for the user.**
- Results `evidence/hardware/hw06_20261119T1559Z/SESSION.md`. No upload; board OFF; flash = HW-04 image 63b2be03.
- B PASS. G NOT EVALUABLE (rh_high 87 % at power-on; F5 still unverified). H PASS R1–R7: rejoin 116.3 s after the
  router returned (F6 shown on hardware). O1: after H, uploads failed 232 s with the link still "UP" (TCP connect
  −3003), self-recovered, no data lost — offline investigation candidate.
- Remaining hardware: G only (needs room humidity < 85 % at power-on). Cry evaluation pending (instructor decision).

**UPDATE 2026-11-20 ~00:00 local (16:00 UTC) — HW-06 revision 2: G timing rule separated; WAITING FOR APPROVAL.** *(executed, see above)*
- G3 split: F5 on the device clock (G3a held [t2, t2+10 s) alert; G3b first snapshot >= t2+10.25 s normal; G4 hold
  15 s), observation G3c <= A_OBS 24.88 s (T_A 10 + L_MON 0.25 + W_MAX 9.565 + D_MAX 4.515 + S 0.55; data
  `evidence/offline/g3_timing/`). Original 15 s comparison reported separately, not in PASS (a correct device misses it
  at 8.1 % of report phases). Firmware unchanged. Offline ALL PASS `offline_checks_20261119T155805Z_hw06r2.json`.

**UPDATE 2026-11-19 ~23:35 local (15:35 UTC) — HW-06 (G + H, NO upload) PREPARED; WAITING FOR THE USER (eating).**
- Package `docs/hardware/hw06_g_h_retest.md`: A → B (probe netmute-hw04, identity; boot-only lines declared
  unavailable) → G (`tools/hw/stuck_alert_check.py`, NOT EVALUABLE unless NORMAL for 30 s) → H (wifi, user terminal) → K.
- mic_response S3 gap fixed (uncertain distance ends S3; `measured` confirmation). Offline ALL PASS
  (`offline_checks_20261119T153225Z_hw06.json`). Power and home Wi-Fi restored; laptop 192.168.0.104.

**UPDATE 2026-11-19 ~23:15 local (15:15 UTC) — HW-05 EXECUTED, ended by a mains power outage; K done; PAUSED by the user.**
- Results: `evidence/hardware/hw05_20261119T1426Z/SESSION.md`. No upload; board OFF; flash = HW-04 image 63b2be03.
- R: 15/15 MR2 checks, but S3 distance UNVERIFIED (unknown, ~40 cm est.) → not a clean pass of the original protocol.
  Mic response: tone +26.7 dB, claps up to +17.9 dB, left slot only, no capture errors. Cry detection NOT verified.
- B deviation (approved): boot-only #AUDIO unavailable. D PASS (dark palette photo, F3 keys). F PASS R1–R6 (F1).
  G DEFERRED (rh_high active; F5 unverified). H NOT RUN (power outage, laptop on hotspot 172.20.10.3; F6 unverified).
- Next (needs approval): one short G+H session when humidity < 82 % and mains/router are stable (plan in SESSION.md).
  Offline: fix mic_response S3 so an earlier "not measured" answer cannot be overridden by a later bare value.
- User is on mobile data; waiting for the user. Nothing running.

**UPDATE 2026-11-19 ~22:15 local (14:15 UTC) — HW-05 (NO-UPLOAD microphone retest) PREPARED; WAITING FOR APPROVAL.** *(executed, see above)*
- Package `docs/hardware/hw05_mic_retest.md`: A power-on → B preflight (read-only probe `netmute-hw04`, identity
  build 19:52:46) → R mic retest (criteria MR2) → GATE (report, wait) → on PASS + "continue": D, G, F, H → K.
  No rebuild/upload/reset/halt/codec experiment; N and cry evaluation excluded; buzzer muted.
- Offline M3 validation with the unchanged extractor (`tests/host/test_m3_feature_level.c`,
  `evidence/offline/m3_validation_20261119.md`): sustained ×2 → +1.39 nats; single clap at +22.6 dB → +0.30 nats.
  MR2: M3r = ≥ 2 clap windows with in_ac ≥ 2× quiet; old M3 kept as diagnostic D1; new M11 pairing; S1–S4 setup.
  HW-04 FAIL preserved (MR1 reproduces it; test).
- Setup: Windows readout `Speakers (Realtek(R) Audio)`; 50 % = −10.51 dB → predicted tone ×1.96 at 0.9 FS (likely
  FAIL); recommended 100 %, 40 cm, tone 0.9 FS (predicted ×5.7). User chooses in the approval text.
- Offline: `evidence/offline/offline_checks_20261119T141216Z_hw05.json` ALL PASS; FROZEN OK; ELF still 63b2be03.
- Laptop volume currently 100 %, muted (restored after the −10.51 dB readout).

**UPDATE 2026-11-19 ~21:50 local (13:50 UTC) — HW-04 rev 2 EXECUTED (session 20261119T1335Z): E FAIL (M3 only); K done.**
- Results: `evidence/hardware/hw04_20261119T1335Z/SESSION.md`; mic data `evidence/hardware/mic_20261119T1335Zm/`.
- A, B, C PASS: ONE upload (Verified OK, 2 inherent resets); the board now holds netmute **63b2be03** (HW-04 image);
  identity OK, buz=muted, codec/I2S OK, no #FATAL, one #BOOT, no muted=0.
- E: M1, M2, M4–M10 PASS; **M3 FAIL** (clap `#WIN level` +0.23 nats < 1.38). Left slot responds (in_ac quiet 76.5,
  tone 162.9 = +6.6 dB, claps max 1026 = +22.6 dB); right slot flat 2.5. Likely M3 criterion design: level = mean of
  64 per-frame log energies (features.c:239/203), brief claps barely move it. Recorded as FAIL, criterion NOT changed.
- Deviation: tone at **100 %** volume (approved 50 %); distance not entered at the prompt.
- Deferred (need a NEW approval; no upload needed, the HW-04 image is on the board): D (dark LCD photo, F3 keys),
  G (F5), F (F1), H (F6). N and I were excluded. Cry detection NOT verified.
- End state: SW1 OFF, laptop speaker muted, phone monitoring OFF, backend + capture stopped, no tools running.
- NEXT: user decides (a) how to handle M3, e.g. a re-run of E with a corrected, pre-declared criterion
  (needs approval; no upload); (b) approval for D, G, F, H; (c) instructor microphone decision. Do nothing on the
  board until then.

**UPDATE 2026-11-19 ~20:00 local (12:00 UTC) — HW-04 rev 2 (MICROPHONE FIRST) PREPARED; WAITING FOR THE USER.** *(superseded by the entry above)*
Nothing uploaded; board disconnected (user gaming). The board still holds HW-03 netmute 7542b19e.
- Package `docs/hardware/hw04_correction_batch.md` rev 2; pin `evidence/hardware/prepared_HW-04.json`:
  netmute ELF **63b2be0321d4d026c7eeae88dc91efac89602a2acf94d31f73e0d5469f72909c**, BIN 9af524a4… (172,460 B,
  0x08000000–0x0802A1AB, sectors 0–5). Rev-1 image 372b4e47… superseded (never uploaded; local copy kept).
  Do NOT rebuild netmute (hash changes -> guard G3 refuses).
- Mic fix rev 2: model input = LEFT slot only, unchanged copy (frozen contract features.h "ES8388 ADC left channel");
  `#AUDLVL` in_/l_/r_ stats (DC, AC RMS, min, max, clip); `mic_response.py` M1–M10. Earlier L+R sum withdrawn.
- Offline: `evidence/offline/offline_checks_20261119T115314Z.json` ALL PASS; FROZEN OK.
- NEXT (exact, only after the user returns and approves §6 with volume/distance/unit and N in/out):
  1. YOU: USB-DBG cable in, SW1 OFF -> ON once; laptop speaker muted; laptop on mains; phone monitoring OFF.
  2. AUTO (B): new session folder `evidence/hardware/hw04_<S>/`; `ml/freeze.py --verify`; ELF hash = pin; one ST-LINK;
     laptop IP 192.168.0.104; start backend; `probe_readonly.py --expect netmute-hw03`; start serial capture
     (`--auto --seconds 10800 --stop-file`).
  3. AUTO (C): ONE upload `BM_APPROVED_BATCH=HW-04 pio run -e netmute -t nobuild -t upload --disable-auto-clean`;
     identity (#ID model/thr/buz=muted/net=1, #AUDIO codec_cfg=1 i2s=1, #AUDLVL present); wait for one #HEALTH.
  4. E: room quiet; YOU unmute the laptop speaker at the approved setting; `mic_response.py --session <S>m`;
     YOU mute again. GATE: report M1–M10 measurements and WAIT. FAIL -> shutdown K only. PASS -> D, G, F, (N), H
     only after the user says "continue". Then K. Cry detection is NOT verified by E.
- Open: approval; speaker volume + distance WITH unit; step N in/out; instructor decision on the onboard mic (gates
  the acoustic evaluation E1/E2, not in HW-04); HW-03 step F distance unit (unknown); student fields (pending);
  demo video; report results sections (pending hardware evidence).

**UPDATE 2026-11-19 ~19:05 local (11:05 UTC) — HW-03 rev 4 EXECUTED (session 20261119T0805Z).**
- Results: `evidence/hardware/hw03_20261119T0805Z/SESSION.md` + `docs/hardware/hw03_morning_batch.md` §7. ONE upload
  (netmute 7542b19e, Verified OK); 2 user power cycles; buzzer unmuted only in E. PASS A B C E G J K; D partial (F1);
  F incomplete (F4, BT speaker deviation directed by the user); H incomplete (F6, §3 stop); I DEFERRED (needs F4 fix + new approval).
- Findings to fix in ONE next image (needs new approval): F1 event lost on near-full upload confirm (`task_net.c`), F2 PF11 LED
  is yellow (naming), F3 double key registrations (debounce), F4 mic input flat (ES8388 input routing/bias/PGA), F5 test
  alarm latches ALERT (`task_monitor.c` counter), F6 no Wi-Fi rejoin after link loss (cold join works) + dark LCD palette.
- Host fix: backend `timeout_keep_alive=30`. Tool gap: `serial_capture.py` has no reconnect and opens --out with "w"
  (never reuse a log path after a power cycle).
- End state: board OFF (flash = netmute 7542b19e), BT speaker disconnected, backend stopped, capture stopped, no tools
  running. Phone monitoring was ON for G/H; user asked to switch it OFF at K (see SESSION.md for confirmation).

**UPDATE 2026-11-19 ~15:55 local (07:55 UTC) — Session 10d–g: header, modes, dock, back arrows, history reset DONE. HW-03 NOT started.**
- Installed APK: **63022c786b3cba00683051d30a22340365764c8751d9fcbbcdc7fdb6b72d2ba6** (data kept). Tests 27/27, lint 0.
- Changes (all user requests): baby logo replaces the "Baby Monitor" text; alerts bell with real count badge in the header
  (Alerts row removed; About stays in the footer + Settings); sun/moon light/dark toggle (remembered, dark default;
  light palette contrast-checked, non-white background); Home cards "breathe" in their state colour (waiting = blue;
  faster for possible crying; static when Android animations are off; verified by a pixel change on the phone);
  icon-only floating capsule dock that hides on scroll-down and reappears on any scroll-up (shown at top/short pages,
  hidden with the keyboard); back arrows on History/Settings; History "Reset" = phone-only (server records kept as
  evidence) with confirmation and "Show all" undo.
- Device checks: dock gestures (`evidence/phone/ui_apk_2e0fdc7f/`), Reset flow + final real-backend check
  (`ui_apk_63022c78/`: /status, /events, /readings, /settings all 200 from 192.168.0.103), dark/light + all states
  (`ui_apk_349765c7/`). Device test caught and fixed: Reset stayed disabled after loading.
- Phone currently in LIGHT mode (left as found). Monitoring OFF. RT-Spark OFF. Backend running. FROZEN OK.
- Open: server-side history wipe NOT implemented (would delete evidence) — only on explicit request.

**UPDATE 2026-11-19 ~14:55 local (06:55 UTC) — Session 10c: quiet overview + detail pages DONE. HW-03 NOT started.**
- Installed APK: **5af1034304e3f0383a4996c7f52c545bb24fda6ade0989f88ae2fdc7b133c168** (data kept, no prompt). Tests 26/26,
  lint 0. Home = connection line → Connection page; Sound card → Sound page; Room card → Room page; Alerts row (real
  count, "—"/Unknown when the server is down) → Alerts page with Acknowledge; "Background monitoring: On/Off".
  Six-tile grid and diagnostic chips moved off Home. Design: `docs/ui_design.md`; build: `BUILD_SUMMARY.md` (10c).
- Device evidence `evidence/phone/ui_apk_5af10343/` (+ overview.png; real vs SYNTHETIC in its README). Back from every
  detail page (button and Android Back) → Home: 4/4 real + 10/10 synthetic-state checks; History search and Settings
  draft kept across tabs (then undone, nothing saved); 1.3× text: monitoring switch reachable. Final real backend:
  12× /status + 1× /settings from 192.168.0.103, all 200. Monitoring OFF; no app crash since this build.
- Power cuts interrupted two runs. In one, realme's system UI (status bar / launcher) took focus mid-run; the helper
  refused all input while our app was not in front; the missing synthetic shots were re-taken on the same build.
- Not done on the phone: notification look (monitoring stays OFF); the phone's own Font size setting (realme blocks
  it over USB; checked with the debug-only app hook). LCD unchanged (still light palette; open decision).

**UPDATE 2026-11-19 ~13:40 local (05:40 UTC) — Session 10b: charcoal/mint Android polish DONE. HW-03 NOT started.**
- Installed APK: **31e2a0a7968f530e46f5187b466f0965cd5652f91a75601bbe1a0b971455d76a** (data/settings kept, no prompt).
  Tests 19/19, lint 0. Design + tokens: `docs/ui_design.md`; build log: `evidence/offline/android/BUILD_SUMMARY.md`.
- Real-phone screenshots (Dashboard, History, Settings, About, save loading/success/failure, keyboard, drafts,
  1.3× text): `evidence/phone/ui_apk_31e2a0a7/` + `overview.png`; `real_*` vs `SYNTHETIC_*` explained in its README.
  Final APK → real backend: /status, /settings, /events, /readings all 200 from 192.168.0.103, 0 non-200.
- Not verified on the device: notification look (monitoring stays OFF); the phone's own Font size setting (realme
  refuses it over USB — checked via a debug-only app font-scale hook instead, phone setting never changed).
- Incident: during one run the screenshot helper's scroll command (no foreground check then) sent swipes to the
  realme home screen and opened its search page; nothing typed or captured. Scroll is now guarded like tap/shot.
- LCD unchanged (still light palette) → open decision: dark LCD = rebuild + new pin + new approval.
- platformio.ini: Codex's netfeatcheck repair preserved (not edited). FROZEN OK. RT-Spark OFF. Backend running.

**UPDATE 2026-11-19 ~12:30 local (04:30 UTC) — Session 10: Android redesign DONE (user rejected the 4ddec2fe restyle).**
- Installed APK on the phone: **d1b1b5af015e6d8564dba29906f8e8ec44c13099ab6d25be6967dc4689405479** (Apple Health/Home-
  style dashboard; data/settings kept; no on-phone prompt). Tests 17/17, lint 0. `docs/ui_design.md`.
- Real-phone screenshots of every changed screen: `evidence/phone/ui_apk_d1b1b5af/` (`real_*` = real backend;
  `SYNTHETIC_*` = fixture server, layout only — see its README). Final APK → real backend: /status, /events,
  /readings, /settings all 200 from 192.168.0.103 (`evidence/phone/app_backend_20261119T042551Z/`).
- RT-Spark LCD checked against the same direction: **no firmware change**; HW-03 pin stays netmute ELF 7542b19e….
  FROZEN OK. Backend running (PID 4964) for the batch; monitoring OFF; RT-Spark OFF; HW-03 NOT started.
- Next: user approval of HW-03 rev 4 (§6 of `docs/hardware/hw03_morning_batch.md`) with volume % and distance cm.

**UPDATE 2026-11-19 ~11:37 local (03:37 UTC) — Session 10, user present. Phone + backend: DONE.**
- Restyled APK **4ddec2fe…** IS installed: the 2026-11-18 17:27 UTC update that adb reported as failed had completed
  (on-phone `base.apk` SHA-256 = pinned hash; lastUpdateTime 01:27 local). No reinstall; app data/settings kept.
- Backend started 03:36 UTC (PID 18568 = firewall-rule program, 0.0.0.0:8443 TLS) and **left running** for the batch.
- App (monitoring OFF) → **13× `GET /api/v1/status` 200 from 192.168.0.103**, 0 non-200; the same endpoint gives 401
  without/with a wrong token (laptop check, TLS verified with the project CA). Screen: "Server OK - no monitor yet".
- Evidence: `evidence/phone/app_backend_20261119T033612Z/` (summary.json, backend logs, UI text dump).
- Morning checklist steps 2–3 below are DONE; next = your HW-03 rev 4 approval (step 1) and board steps (step 4).
  RT-Spark still OFF.

**STATUS 2026-11-19 ~02:20 local (18:20 UTC) — end of Session 9 (overnight, offline). User asleep.**
Project NOT complete: on-device evidence (E1/E2, notifications, Wi-Fi recovery, sensor/LED/buzzer observations)
is still pending the attended morning batch.

### Actual state
| item | state | evidence |
|---|---|---|
| RT-Spark | OFF/unplugged per user (no ST-LINK enumerated 17:20 UTC). Flash = HW-02 image. Last action: park (reset halt) 16:51 UTC | `evidence/hardware/park_20261118T165102Z/` |
| phone | RMX1911 / Android 10: APK **d6879ba7…** installed + launched (monitoring OFF). Restyled APK **4ddec2fe…** NOT installed (update failed while locked; phone then left USB) | `evidence/phone/` |
| backend | started 17:20 UTC for diagnosis; **stopped at session end** (step B of the morning batch starts it) | `evidence/offline/phone_backend_20261118T1720Z/` |
| firewall | Option A rule verified (Public, Wi-Fi, 192.168.0.104, from 192.168.0.0/24, TCP 8443, PlatformIO python.exe) | — |
| model | FROZEN cry-a021629081 (thr 0.94); `ml/freeze.py --verify` = FROZEN OK after the UI pass; offline test run once (not rerun) | `ml/models/frozen.json`, `ml/reports/` |
| firmware pins | **netmute ELF 7542b19e…** (BIN bc54c3e6…, 171,100 B, 0x08000000–0x08029C5B, sectors 0–5) = HW-03 pin; product **net ELF 4ff5baa4…**. Superseded (fallback): netmute 02993bfd…, net 6ca89f02… | `evidence/hardware/prepared_*.json`, `images/` (ignored) |
| APK | **4ddec2fe…** 8,518,488 B, CA embedded, tests 7/7, lint clean; copy `android/dist/app-debug_4ddec2fe000a.apk` | `evidence/offline/android/BUILD_SUMMARY.md` |
| offline suite | ALL PASS (18 checks, 11 firmware builds, 0 project warnings) after the UI pass | `evidence/offline/offline_checks_latest.json` |

### Audit of all stacked requests (latest decisions applied)
| request | status | evidence / cause |
|---|---|---|
| Phone timeout (192.168.0.103 → .104:8443) diagnosed | **DONE** — cause: no backend process was listening; IP, Option A rule, firewall profiles (defaults, Windows Defender only) all fine | netstat/PowerShell output in this session; `phone_backend_*` |
| Phone reaches backend | **DONE (network path)**: phone TCP → backend PID ESTABLISHED; **BLOCKED (app request)**: phone asleep/locked | `laptop_netstat_during_probe.txt`, `phone_tcp_probe.txt` |
| Android UI pass (dashboard, history, settings, acks, states, notifications; token masked; monitoring OFF) | **DONE** (build, tests, lint) | `docs/ui_design.md`, build8_ui.log |
| Install restyled APK + check real screens | **BLOCKED** — realme on-phone install confirmation while locked; phone disconnected; no emulator image (would need a new SDK approval) | `evidence/phone/install_20261118T172708Z.json` |
| LCD UI pass (240×240, cards, key hints first, mute/fault/stale/test cues kept) | **DONE** (code + builds + host preview, fit check incl. worst cases) | `evidence/offline/ui_preview/` (PREVIEW, not device) |
| LCD on real panel | **DEFERRED** (no upload tonight; morning step E photo) | — |
| Frozen pipeline untouched / no test rerun | **DONE** (FROZEN OK; only task_ui.c, Android res/UI code changed) | — |
| Re-pin hashes, sector maps, keep fallback, update morning batch | **DONE** | `prepared_HW-03.json`, `..._fallback_netmute_02993bfd.json`, `hw03_morning_batch.md` |
| Buzzer muted except announced tests | **DONE** in image (boots muted; L+DN toggle; logged); announced test only in morning step E | `src/app/task_ui.c` |
| Silence the board last night | **DONE** (park at user request) | `park_20261118T165102Z/` |
| Install approved APK (first) | **DONE** (d6879ba7…) | `install_20261118T164426Z.json` |
| Retrain only if justified; validation, export, parity, network builds; freeze; one offline test | **DONE** | `docs/ml.md`, `freeze_log.md` |
| Training capture / acoustic tests / mic capture | **DEFERRED** (speaker muted; freeze chose files; capture now evaluation-only) | — |
| Muted/suspect captures excluded | **DONE (none occurred)** — no playback or microphone capture happened | — |
| Overnight unattended hardware batch (upload, Wi-Fi bring-up, soak) | **NOT RUN** — never approved; board OFF per user; merged into the attended morning batch | `tools/hw/night_hw03.py` kept |
| Speaker distance/volume answers | **BLOCKED** — not given yet; blanks in the morning approval text | — |
| Docs: report, README, ML, diagrams, demo script, Codex handoff | **DONE** (Handoffs 7–8); placeholders only for genuinely missing items | `docs/` |
| Student fields; instructor mic acceptance | **BLOCKED** (user / instructor) | — |
| On-device E1/E2, ≥10 notification trials, Wi-Fi/backend recovery, sensors, LED identity, restart | **DEFERRED** to morning batch steps D–J | `hw03_morning_batch.md` |
| No spending; no Git; no firewall/network change; no board write | **DONE** (complied) | — |

### ONE morning checklist (in order)
1. Decide/answer: approve HW-03 rev 4 (`docs/hardware/hw03_morning_batch.md` §6) with speaker **volume %** and
   **distance cm**; instructor decision on the onboard microphone (if known); student name/date/section.
2. Phone: unlock, connect USB, keep the screen on → Claude runs
   `.\.venv\Scripts\python.exe tools\phone\install_apk.py --expect-sha256 4ddec2fe000231b95679a7a984b1d7ba19940d2409b8212a91140c7e157f7d3d`
   (accept realme's "Install via USB" prompt if shown; app data/settings are kept).
3. Claude starts the backend: `.\.venv\Scripts\python.exe backend\run_server.py --config backend\config.local.toml`
   → you open the app → Settings shows thresholds = real app → backend request (backend access log from 192.168.0.103).
4. Board: plug in, OFF→ON (press DOWN if the humidity beep starts) → batch steps B–K (one upload of netmute 7542b19e…).
5. After the session: switch the board OFF, mute laptop audio, phone monitoring OFF; Codex Handoffs 1–8 when you approve Git.

**Session 8 summary (superseded where different):**


Board (exact): **PARKED** — 16:51 UTC one OpenOCD `reset halt` on the user's direct request ("can u mute the rt
spark its alerting"); "halted due to debug-request"; 0 console lines in the next 30 s
(`evidence/hardware/park_20261118T165102Z/`). Flash unchanged (= HW-02 image). Still USB-powered; the RW007 module
may still be powered; buzzer silence not acoustically verified. Before the park: HW-02 image beeped for the
humidity alarm (87.8 % > 85 %); two read-only console listens recorded no DOWN press.
Phone: APK d6879ba7… **installed + launched** on RMX1911 / Android 10 (`evidence/phone/install_20261118T164426Z.json`);
backend contact not tested; monitoring OFF. Laptop speaker muted by the user; no playback/capture happened.
Firewall: Option A rule (created by the user) verified read-only.

Done tonight (offline, no further hardware):
- Buzzer mute for test images (`BM_BUZZER_MUTE_DEFAULT`: boots muted, LEFT+DOWN toggles, `#BUZ`/`#BUZMUTE`, `buz=` in #ID).
- ML: model predated the music split update → features rebuilt from FILES, retrained, selected on validation:
  **cry-a021629081 (MLP 72→32→1, thr 0.94) FROZEN 16:55 UTC**; offline test run ONCE: clip F1 0.89 clean /
  0.85 device-like (`ml/reports/test_report_offline.json`, `ml/reports/freeze_log.md`). Old model preserved.
- E1 playlist `ml/manifest/playback_test.csv` (24 cry, 15 speech, 15 household, 2 music).
- Morning image **`env:netmute` pinned: ELF 02993bfd…, sectors 0–5** (`evidence/hardware/prepared_HW-03.json`);
  product `env:net` ELF 6ca89f02… recorded (`prepared_PRODUCT-net.json`).
- Offline suite ALL PASS (18 checks, 11 firmware builds) — `evidence/offline/offline_checks_latest.json`; tool tests 68.
- Docs: `docs/hardware/hw03_morning_batch.md` (rev 4, the ONE morning approval batch), `docs/diagrams.md`,
  report/ML/README/demo script/requirements matrix, Git Handoff 7.

### Morning — exact next steps
1. YOU: review and, if wanted, approve `docs/hardware/hw03_morning_batch.md` §6 (fill in speaker volume % and distance cm).
2. YOU: switch the board OFF then ON (it restarts the HW-02 image; press DOWN if the humidity beep starts).
3. Claude: steps B–K of the batch (one upload of the pinned netmute image; attended observations, announced
   buzzer test, mic response, notification smoke, Wi-Fi resilience, on-device E1/E2, restart test).
4. Still open: instructor decision on the onboard microphone; student fields (name, date, section) for report/README/video.

**Earlier state (2026-11-19, after midnight).** User is asleep. **HW-03 is NOT approved.**
No board operation, Wi-Fi interruption, firewall/profile change or Git operation has been done.
Phone: last check `adb devices` → **no device attached** → APK NOT installed, nothing launched
(the install was allowed only if the phone was already authorised with no further phone input).

### Exact next steps (in order)
1. **User:** Realme 5 → Settings → About phone → Version → tap Build number ×7 → Additional Settings →
   Developer options → USB debugging ON → data cable (File transfer mode) → unlock → "Allow USB debugging?"
   → Allow. Tell Claude.
2. **Claude (authorised, this APK only; stop if any phone prompt appears):**
   `.\.venv\Scripts\python.exe tools\phone\install_apk.py --expect-sha256 d6879ba721ef4802810991838ddaa2a0ef4d2973619adbca7bcdfc4df64c48a9`
   → evidence/phone/install_<UTC>.json; report launch only (backend contact is NOT expected yet).
   If `adb devices` shows "unauthorized" or nothing: stop and ask (cable/mode/driver; a USB driver
   install needs separate approval).
3. **User:** choose firewall option A (recommended) or B in `docs/hardware/hw03_package.md` §2 and run
   it in an Administrator PowerShell; Claude then verifies read-only.
4. **User:** review and, if wanted, approve HW-03 rev 3 (`docs/hardware/hw03_package.md` §9).
   Before executing: re-check laptop IP = 192.168.0.104 and that the netfeat ELF still equals the
   pinned 31e7f3a5… (`evidence/hardware/prepared_HW-03.json`); otherwise re-prepare and re-review.
5. Still open: board OFF/unplugged confirmation; instructor decision on the onboard microphone;
   student fields for the report.

Session 7 (2026-11-18, offline). User ran provisioning (server IP 192.168.0.104).
Session 7 did:
- Verified provisioning (CA/server cert/key/SAN; same CA in app resource and firmware header).
- **Provisioned APK** SHA-256 d6879ba7… (CA embedded, v2 debug signature, tests 7/7, lint clean);
  `res/values/keep.xml` keeps R.raw.bm_ca.
- `tools/phone/install_apk.py` (installs ONLY this package; the user authorised install/update once the
  phone is connected with USB debugging). No phone connected yet → not installed.
- **netfeat image prepared and pinned**: ELF 31e7f3a5…, BIN 7dfe8908… (163,524 B), 0x08000000–0x08027EC3,
  sectors 0–5 (`tools/build/prepare_image.py`, `evidence/hardware/prepared_HW-03.json`); upload guard
  gate **G3** refuses any other ELF for HW-03.
- Real backend config checked on loopback (`tools/check_real_config_loopback.py`).
- **HW-03 rev 3 package**: `docs/hardware/hw03_package.md` (firewall options A Public-scoped rule
  [recommended] / B Private profile [+44 Private-only Windows rules apply]; YOU vs AUTO steps).
- Tool tests 60 pass.
Session 6 did:
- **Android SDK** (user-approved, free): licences accepted; installed exactly platform-tools 37.0.1,
  platforms;android-36, build-tools;36.1.0. **APK built**; JVM tests 7/7 pass; lint 0 errors / 0 warnings
  (3 informational hints). androidx.core pinned to 1.18.0 (1.19.x needs compileSdk 37 — not approved).
  Gradle wrapper generated. Evidence: `evidence/offline/android/BUILD_SUMMARY.md`.
- **Test phone recorded**: Realme 5, Android 10 (API 29), Snapdragon 665, 3 GB RAM; USB debugging
  availability still to be confirmed by the user (`android/README.md`).
- **HW-03 serial capture**: one capture for the whole 75–95 min session — `serial_capture.py --seconds
  14400 --stop-file ...\STOP_CAPTURE` (ceiling 4 h, ended by the stop file; footer records the reason).
- **Latency**: the unsupported "< 0.3 s audio-output" bound is removed everywhere; OS audio-output delay
  is UNMEASURED. Playback-to-notification and alert-capture-to-notification are reported separately.
- **Firewall proposal narrowed** (prepared only, NOT applied): Wi-Fi interface, 192.168.0.104,
  remote 192.168.0.0/24, TCP 8443, Private profile, PlatformIO python.exe; Radmin VPN excluded
  (`docs/hardware/network_setup.md`).
- Tool tests 54 pass (adds `tests/tools/test_serial_capture.py`).
The "Historical log" at the end is superseded; where it differs, this top section wins.
Root: `$env:USERPROFILE\Documents\PlatformIO\Projects\BCA182-Project1-Smart-Baby-Monitor`
(no AGENTS.md). Not yet a git repository — Codex handles Git (`docs/git_handoff.md`).

## Board
- Installed: **HW-02 main firmware** (`env:main`, ELF 04251d5d…, sectors 0–3, Verified OK
  2026-11-18 13:32:59 UTC). Sectors 4–5: last samples erased. Exact image archived (local only):
  `evidence/hardware/images/main_20261118T133259Z_04251d5d96dd.bin`.
- Power: after HW-02 the user was told to switch OFF and unplug — **confirm with the user**.
- **No hardware operation is approved.** Next prepared batch: **HW-03 rev 3** (`docs/hardware/hw03_package.md`).

## Hardware evidence so far
| batch | result | evidence |
|---|---|---|
| HW-01 rev 2 | stopped at preflight (tool error, target untouched) | `evidence/hardware/probe_20261118T121957Z/` |
| HW-01 rev 3 | upload verified; 3 tasks, 500 ms ± 1 µs, lateness 0 µs; heap_min not logged; **LED observation "yellow blinking, blue PWR steady, red steady" ≠ expected** (open) | `probe_20261118T122804Z/`, `proof_20261118T1228Z/` |
| HW-02 | upload verified; automated checks 17/17 PASS (audio 0 overruns / 49,225 halves, 4.1 ms per window, heap_min 31,112 B, lowest stack HWM audio 86 words, sensor lateness ≤ 3.2 ms); **operator steps not performed** (LED identity, buzzer/ack, pages, controlled sensor changes, M1 check UNCONFIRMED) | `hw02_20261118T1333Z/` |

## Offline status
`evidence/offline/offline_checks_latest.json`: host C core tests; backend pytest; tool tests; network
host tests (TLS 5 cases + end-to-end contract — HOST evidence); ML tests; cppcheck; firmware builds
proof/main/featdump/wifidiag/guardtest/net/netcheck/netfeat/netfeatcheck; loopback TLS self-test.
Android (separate, `evidence/offline/android/`): provisioned APK
`android/app/build/outputs/apk/debug/app-debug.apk` (SHA-256 d6879ba7…, minSdk 26, targetSdk 36, debug
v2 signature, project CA embedded). Not installed or run on any phone yet.

## Open blockers (user / instructor)
1. Enable USB debugging on the Realme 5, connect, Allow this laptop → Claude runs
   `tools/phone/install_apk.py --expect-sha256 d6879ba7…` (already authorised; this APK only).
2. (done 2026-11-18) provisioning.
3. Firewall: choose option A or B in `docs/hardware/hw03_package.md` §2 and run it as Administrator.
4. Approve HW-03 rev 3 (`docs/hardware/hw03_package.md` §9).
5. Instructor acceptance of the onboard microphone (external-mic rule) — unresolved.
6. LED identity, buzzer/ack, controlled sensor changes, M1 fitting — observe in HW-03.
7. Student fields for the report; confirm the board is currently OFF/unplugged.

## Exact commands
```powershell
cd "$env:USERPROFILE\Documents\PlatformIO\Projects\BCA182-Project1-Smart-Baby-Monitor"
.venv\Scripts\python tools\run_offline_checks.py            # all offline checks (not Android)
$pio = "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe"; & $pio run -e main    # or netfeat, ...
# Android build + tests + lint (about 3 min):
$env:JAVA_HOME = "$PWD\.tools\android-studio\jbr"; $env:GRADLE_USER_HOME = "$PWD\.tools\gradle-home"
android\gradlew.bat -p android --no-daemon assembleDebug testDebugUnitTest lintDebug
# Install on the phone (after USB debugging is enabled and the phone authorises this laptop):
.tools\sdk\platform-tools\adb.exe devices
.tools\sdk\platform-tools\adb.exe install -r android\app\build\outputs\apk\debug\app-debug.apk
# ML offline: ml\prepare_sources.py -> ml\make_splits.py -> ml\build_features.py -> ml\train.py (docs/ml.md)
# HW-03 runners (only after approval): tools\hw\probe_readonly.py --expect main-hw02,
#   tools\hw\serial_capture.py --auto --seconds 14400 --stop-file <dir>\STOP_CAPTURE --out <dir>\serial.log,
#   tools\hw\capture_training.py, tools\hw\button_notification_smoke.py; E1 later: tools\hw\evaluate_acoustic.py
```

## Next responsible agent
Claude: rebuild the APK after provisioning; HW-03 once approved; retrain + freeze after device capture;
E1 on the frozen image. Codex: Git handoffs after the user approves Git operations.

---
## Historical log (superseded details)
- Session 1: project foundation; HW-01 prepared; development model `cry-46d8323100`; backend + core tests.
- Session 2: Codex preflight corrections (fail-closed probe, upload guard); HW-01 rev 2 stopped (hla_swd).
- Session 3: HW-01 rev 3 executed; logger 200 → 384 B; Mbed TLS 3.6.8 + lwIP 2.2.1 selected and
  vendored; host TLS tests; Android source; HW-02 prepared.
- Session 4: HW-02 executed; vendor-layout sensor locations; host end-to-end contract; librosa licensed
  music (9 recordings, 7 groups; split override pins 2 test + 1 val groups); playback manifests;
  capture/E1/E2 runners; HW-03 prepared; report and demo-script drafts; Android tools downloaded.
- Session 5: `#ID`/`#NETSTAT`/`#NET`, LED re-test, hardened E1/E2 runner, notification smoke,
  resilience runner, mic_response, HW-03 rev 2, network_setup.md; SDK licence paused by the user.
