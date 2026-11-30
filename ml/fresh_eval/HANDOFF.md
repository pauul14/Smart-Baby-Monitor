# Fresh evaluation runner: handoff (2026-11-30)

**The runner is ready and tested on synthetic fixtures only. Do not run the evaluation yet.** There is no eligible frozen
candidate, and the C6-cache check in "Before locking" has not been done. No fresh, reserved or hardware data was opened.

## Command to run later
Run everything in PowerShell from the project folder. Run this last command **once**, after `lock` and `check` succeed.
Replace `<LOCK_SHA256>` with the value `lock` printed:

```powershell
& .\.venv\Scripts\python.exe -B ml\fresh_eval\runner.py run --lock ml\reports\fresh_eval\evaluation.lock.json --lock-sha256 <LOCK_SHA256>
```

## Before locking
1. **Candidate:** one that passed all four development gates and was frozen. C7, C8 and the strongest-window reference
   all failed, so they are **not eligible**. The runner has no override. Measuring a failed reference would need your
   approval and a separately declared runner change, made before any fresh data is opened.
2. **Pipeline check:** on permitted development clips, confirm that the runner's features and YAMNet cry scores exactly
   match the C6 cache. `ml/c8/HANDOFF.md` requires this. It was not run because tonight was limited to synthetic
   fixtures, and **its script does not exist yet**. Do not use fresh clips for it. If it requires a code change, retest
   and update the fingerprint and candidate before locking.
3. **Manifests:** Codex finalises one cry and one non-cry manifest and records their SHA-256 values. Use those recorded
   values below. Do not recalculate them when locking, because that would hide later changes.
4. **LiteRT:** make a local backup of `%LOCALAPPDATA%\Temp\Bca182LiteRTBenchmark`. Windows cleanup could remove the
   original, and scoring must use the locked files at that path.

## Lock and check
Replace every `<...>` value. `lock` reads metadata only. `check` hashes and decodes the audio but does not load a model.

```powershell
$candidate = "ml\fresh_eval\candidate.json"; $candidateHash = "<CANDIDATE_SHA256_FROM_FREEZE>"
$cry = "<CRY_MANIFEST.csv>"; $cryHash = "<CRY_SHA256_FROM_CODEX>"; $cryRoot = "<CRY_AUDIO_FOLDER>"
$non = "<NONCRY_MANIFEST.csv>"; $nonHash = "<NONCRY_SHA256_FROM_CODEX>"; $nonRoot = "<NONCRY_AUDIO_FOLDER>"
& .\.venv\Scripts\python.exe -B ml\fresh_eval\runner.py lock --candidate $candidate --candidate-sha256 $candidateHash --cry-manifest $cry --cry-sha256 $cryHash --cry-root $cryRoot --noncry-manifest $non --noncry-sha256 $nonHash --noncry-root $nonRoot --out ml\reports\fresh_eval\evaluation.lock.json
& .\.venv\Scripts\python.exe -B ml\fresh_eval\runner.py check --lock ml\reports\fresh_eval\evaluation.lock.json --lock-sha256 <LOCK_SHA256>
```

Record `lock_sha256` outside the lock file. Continue only if `check` prints `"status": "ready"`. If a command is refused,
it prints the reason and any flags, then exits with code 2. Before scoring starts, fix the cause and make a new lock with
a new file name if any locked file changes. Use that name in `check` and `run`.

## Manifest format (UTF-8 CSV)
Each file needs these columns. Extra columns are allowed, except one named `role`:
`clip_id, group, infant_id, label, category, path, sha256, source, source_id, licence, label_evidence,
excerpt_label_verified, joined`

- **One row per source group.** Cry rows need a unique `infant_id`, and each infant may appear only once. For cries,
  `group` should identify the infant, not a recording session. `infant_id` may be blank for non-cries.
- **Label:** `label` is `cry` or `noncry`, matching its manifest. Set `excerpt_label_verified` to `yes` only after
  checking the label, without using model scores, against the exact excerpt: the loudest 2.1 s in the first 5 s
  (`c6.excerpt`).
- **Audio:** `path` is relative to the audio folder, and `sha256` is the file's lowercase hash. `joined` must be `no`.
  Do not join short cries. Audio must be at least 2.1 s long with a peak of at least 1e-4, both in the first 5 s.
- **Source:** `source_id` is the original item's ID. For Freesound, use `freesound` as `source` and the numeric ID, so
  the runner can compare it with ESC-50.

**Flags:** repeated groups, infants, clips, source items, files or decoded audio (within or across manifests); overlap
with project groups, clips or ESC-50 Freesound IDs; missing values; wrong labels; unverified excerpts; joined, missing,
changed, unreadable or ineligible files; paths outside the audio folder or in sealed folders; and previously evaluated
data. IDs are compared without regard to letter case or repeated spaces. **Any flag stops scoring; none are skipped.**

## Frozen candidate format
The runner supports a logistic model applied to the three C6 windows. The candidate JSON must have exactly these fields:

| Field | Value |
|---|---|
| `schema`, `kind` | `bca182-candidate-1`, `window_linear` |
| `name`, `frozen_utc` | model name; freeze time with a time zone, such as `2026-12-01T10:00:00+00:00` |
| `inputs` | ordered, with no repeats: `frozen_logit`, `bmfeat1` (72 values) or `yamnet_logit:<class name>` |
| `mean`, `scale`, `coef`, `intercept` | frozen weights, in `inputs` order |
| `rule`, `threshold` | `max` or `2of3`; one alert threshold for both clean and quiet audio |
| `preprocessing` | `version` and `sha256` from the command below |
| `protocol` | `file`, `sha256` (inside the project) |
| `development` | `results_file`, `results_sha256`, `arm` (inside the project). The runner reads that arm's counts and rechecks all four gates |

Any other model type needs a tested runner update before its candidate is frozen. Get the preprocessing values with
the command below. They are the top-level `version` and `sha256`, not the individual component hashes:

```powershell
& .\.venv\Scripts\python.exe -B ml\fresh_eval\runner.py fingerprint
```

Current preprocessing: `BCA182-PRE-1`, SHA-256
`67e31251d0669178c9ef38c7dc5f84d4f67602cb3c3a230ed02f2a4ebffe42f9`. It covers the settings, preprocessing code, deployed
model, YAMNet model and feature-extractor source. The lock also records the runner, gates, reference and candidate
thresholds, project group list, manifests, LiteRT files, extractor program and library versions. They are checked before
scoring and before results are written.

## Output
Results go to `ml/reports/fresh_eval/runs/<first 16 lock-hash characters>/results.json`. For both the candidate and the
deployed reference (2-of-3 at 0.94), they include:
- clean and quiet cry detections, non-cry false alerts and false-alert categories, counted **by source group**;
- Wilson 95 % intervals, gate results and whether each whole interval is within its limit;
- paired differences, plus scores and alerts for every group.

With Nc cry groups and Nn non-cry groups, the point gates are: at least ceil(0.85 × Nc) clean and ceil(0.60 × Nc)
quiet cries, and at most floor(0.015 × Nn) clean and floor(0.025 × Nn) quiet false alerts. Only the candidate's gates
decide the result. Passing does not prove the true rates or how the board will perform. The runner sets no minimum set
size; see `ml/c8/HANDOFF.md`.

## Single use and interruptions
- The data counts as used **just before the first evaluation clip is scored**, even if the run stops later. A synthetic
  self-test runs first, so its failure does not use up the data. Another lock cannot reuse a recorded group, infant,
  clip, source item or file, even if the other IDs are renamed. Only one run can be active at a time.
- If a run is interrupted, use the **same command and lock**. It checks everything again, keeps saved scores and scores
  only the remaining clips. If a locked file changed after scoring began, restore the exact original. A new lock would
  be refused.
- Keep everything in `ml/reports/fresh_eval/`. The record prevents accidental reuse, but not someone deliberately
  deleting it or editing the runner. Do not look at `scores.jsonl` before the run finishes or tune on these groups.

## Verified
- All 56 runner tests passed. They cover gate and Wilson calculations, source-group counts, refusals, flags, locked-file
  changes, reuse, interruptions and simultaneous runs. Most use preset scores.
- The real extractor, YAMNet and deployed model ran only on generated audio. On one synthetic clip, clean and quiet
  candidate and reference scores matched a separate calculation within 1e-9. The shared helper code was not tested
  independently. `check` and `run` also completed with generated files and a made-up candidate. A repeat `run` was
  refused.
- **Test issue found:** one-row and three-row calls to the deployed model differed by up to 6e-7 because of 32-bit
  rounding. The runner uses three-row calls for its shared windows, as C6 did. The first direct test used one-row calls
  and failed. The test was corrected; the runner and 1e-9 tolerance were unchanged.
- Across the ML, tool and backend suites, 302 tests passed (including these 56) and 2 were skipped. The baseline is
  FROZEN OK.
- No real evaluation lock, used-data record, score or result exists. Codex's fresh datasets, the reserved final split
  and the hardware captures were not opened. The RT-Spark and phone were not touched. There was no upload or Git action.

## Not checked by the runner
- It checks that label, licence and infant-ID fields are filled in, not that they are true.
- It compares project IDs, not project audio. It checks for exact repeats in the first 5 s of decoded audio, not
  near-duplicates or edited copies. YAMNet/AudioSet overlap must be checked during intake.
- Quiet audio is simulated. Continuous monitoring and the board are not tested.

Files: `ml/fresh_eval/runner.py` (SHA-256 starts `070b3b4cd1c15a05`) and `ml/tests/test_fresh_eval.py`. To repeat the
synthetic tests: `& .\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider ml\tests\test_fresh_eval.py`
