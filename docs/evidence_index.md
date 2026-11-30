# Evidence index (status 2026-11-20)

Every claim in the report points to one of these. "USED" = an evaluation whose observations have since informed
development; it is never presented as an untouched test again. Paths are relative to the repository root.

## Hardware sessions (`evidence/hardware/`)
| session | image | what it established | key files |
|---|---|---|---|
| HW-01 `proof_20261118T1228Z` | proof | board identity, upload, 3 tasks, 500 ms ± 1 µs | `result.json`, serial log |
| HW-02 `hw02_20261118T1333Z` | main (offline) | 17/17 runtime checks, 13 min, 0 audio overruns | `hw02_check.json`, `serial.log` |
| HW-03 `hw03_20261119T0805Z` | netmute 7542b19e | app live values; controlled T/RH, proximity, tilt; buzzer; restart; findings F1–F6; button→phone 4.2 s (erratum) | `SESSION.md`, `FINDING_F*.md`, `smoke_20261119T0805Zg/` |
| HW-04 `hw04_20261119T1335Z` | netmute 63b2be03 (uploaded) | integrated fix image; mic E FAIL (M3 criterion) | `SESSION.md`, `mic_20261119T1335Zm/` |
| HW-05 `hw05_20261119T1426Z` | 63b2be03 | mic retest (S3 distance unverified); dark LCD; F3, F1 verified; power-cut stop | `SESSION.md`, `GATE_REPORT.md`, `resilience_backend_20261119T1426Zb/` |
| HW-06 `hw06_20261119T1559Z` | 63b2be03 | F6 Wi-Fi rejoin verified; G not evaluable; O1 upload gap | `SESSION.md`, `FINDING_O1_*.md`, `resilience_wifi_20261119T1559Zw/` |
| HW-07 `hw07_20261119T1713Z` | 63b2be03 | light change PASS; **PROVISIONAL** onboard-mic cry evaluation 6/24 cry, 0/37 FP (**USED** — informed C2/C3 development); stale/offline server timeline; F5 not evaluable | `SESSION.md`, `eval_20261119T1713Ze/`, `light_20261119T1713Zl/` |
| HW-08 `hw08_20261120T0708Z` | netfeat_c3 c0518509 (uploaded; capture image, not a product image) | **F5 PASS** (trace); BMFEAT2 feature capture at 29.7 cm: t30 train 110 trials, v30f reduced validation 40 trials (no evaluation claim); 36.4 cm deferred; deviations: speaker left unmuted after F, unplanned restart (cause unknown, §5 stop) | `SESSION.md`, `markers.jsonl`, `../capture_20261120T0708Zv30f/`, `ml/reports/capture_alignment_20261120T0708Zt30.json` |
| HW-09 `hw09_20261121T0356Z` | netfeat_c3 c0518509 (reused, NO upload; probe byte-for-byte PASS) | 40/40 trials: 16 train + 20 val new cry clips at 29.7/36.4 cm, 4 ambient non-cry; deviations: per-clip flags misread, board moved during t30 clip 8, unreported IMU move before v36, boot banner not captured | `SESSION.md`, `markers.jsonl`, `../capture_20261121T0356Zh9*/` |

## Offline evidence (`evidence/offline/`, `ml/reports/`)
| item | file |
|---|---|
| latest full offline check | `evidence/offline/offline_checks_*` (newest stamp) |
| baseline model freeze + offline test (run once; test split since "examined") | `ml/models/frozen.json`, `ml/reports/test_report_offline.json` |
| HW-07 diagnosis (device vs digital path; no fitting) | `ml/reports/diag_hw07.json`, `ml/diag/diag_hw07.py` |
| candidate benchmark declaration + amendments | `ml/c2/BENCHMARK.md` |
| candidate selection (cross-validation, train split) | `ml/reports/c2_selection.json`, `ml/reports/c3_selection.json` |
| candidate validation comparison (scored once) | `ml/reports/c*_validation.json` |
| G3 timing derivation | `evidence/offline/g3_timing/` |
| M3 offline validation | `evidence/offline/m3_validation_20261119.md` |

## Not yet in evidence (pending)
Phone screen recording of the stale/offline state (HW-07 T3, on the user's phone); demo video; instructor's decision
on the onboard microphone; a hardware (board-decision) evaluation of any candidate; C3F, C3G, C3H, C4 and C5 failed their CV criterion (not validated; HW-09 validation blocks and the reserved ambient holdout still unused); demo video; restore of the HW-04 product-test image before filming (approval).
