# Freeze log

| UTC | event |
|---|---|
| 2026-11-18 16:55:27 | `ml/freeze.py`: model cry-a021629081 (MLP 72→32→1, thr 0.94) frozen; file hashes in `ml/models/frozen.json`. User decision 2026-11-19: freeze tonight from file-based training (no device-domain training data). |
| 2026-11-18 ~16:56 | `ml/evaluate_test.py` run ONCE → `ml/reports/test_report_offline.json`, log `ml/reports/test_run_20261119.log`. |
| 2026-11-18 ~16:58 | `ml/make_playback_manifest.py --split test` → `ml/manifest/playback_test.csv` (E1 playlist; created only after the freeze). |

Rule: no test result is used for tuning. If the pipeline must change, record it here and collect a NEW
independent test set before reporting new test results.
