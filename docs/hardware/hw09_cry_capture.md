# HW-09 — cry-focused board-domain capture for candidate C3F (40 trials, NO upload)

**Status: PREPARED, NOT APPROVED, NOT EXECUTED.** Board OFF (SW1). It still holds the HW-08 capture image
`netfeat_c3` (ELF c0518509…, BIN 250d29d5…); nothing has been uploaded since. This session **collects data; it
evaluates nothing on the board**. Candidate C3F is declared before this data exists (`ml/c2/BENCHMARK.md`
"Candidate C3F", hash in `ml/reports/c3f_protocol_declared.json`).

## 1. Why (offline analysis, training data only)
- C3E (failed, recorded; not exported) removed room-noise alarms but its cry recall on v30f was 6/15. 15 trials could
  not separate C3D and C3E, and device cross-validation overstated recall twice (0.75→0.53, 0.78→0.40).
- Out of fold on t30 (`ml/reports/c3f_miss_analysis.json`): the C3E recipe catches 29/34 Donate-a-cry cries but only
  **2/6 ESC-50 cries**. Misses are not explained by level (recall by level third 0.71 / 0.92 / 0.69). 5 of 9 missed
  trials have at least one window ≥ 0.9 but not 3 in 5. Looser rules raise t30 recall to 0.80–0.88 but cost
  **3–5 ambient alarms/h**, so a rule change alone gives up the room-noise protection.
- Learning curve (`ml/reports/c3f_learning_curve.json`; same recipe, keeping 25/50/75/100 % of the t30 cry groups in
  each CV training fold, 2 seeds): out-of-fold recall at 3-of-5 @ 0.90 = 0.33 / 0.58 / 0.66 / 0.775, still rising with
  ambient episodes 0–4 per 60 min. More board-domain cry groups should help; how much cannot be predicted (fewer
  groups also meant less cry weight, and these are same-session numbers).
- So: more **different** cry sources/babies on the board path (not repeats), the second distance, and a fresh,
  larger cry validation set than v30f's 15.

## 2. Image — reuse, no upload
| check | how | when |
|---|---|---|
| installed image = HW-08 `netfeat_c3` | `probe_readonly.py --expect netfeat-hw08`: read-only OpenOCD `init` + memory reads + `dump_image` (no reset, no halt, no flash command); dump of 0x08000000 + 173,160 B must equal the archived BIN byte for byte (sha256 250d29d5…); sector-6 header sample erased | step B |
| running identity | periodic `#ID`: `build=Nov 20 2026 02:48:09`, `dump=1`, `buz=muted`, `model=cry-a021629081`; `#FEATCFG,extractor=BMFEAT2` | B and every capture block (`--expect-build`) |
| last known state | HW-08 log to 11:10Z: same build/dump/muted after the 10:05Z unplanned restart (cause UNKNOWN); BMFEAT2 lines throughout; no upload since (markers, upload log) | offline, done |
A probe PASS authorises **no** upload: no upload batch accepts the `netfeat-hw08` profile (test
`test_netfeat_hw08_profile_reads_and_dumps_only_and_authorises_no_upload`) and HW-09 is not an upload batch.
Note: this image runs the baseline weights on BMFEAT2 features; its live detections are not evaluated (the phone
stays off).

## 3. Trials (cap 40 TOTAL, incl. the no-playback trials) — `ml/reports/hw09_capture_plan.json`
| block | role | partition | distance | cries | ambient non-cry (no playback) | audio | est. playback |
|---|---|---|---|---|---|---|---|
| `h9t30` | C3F training | train | 29.7 cm (A4 long edge, type `30 cm`) | 8 (4 ESC-50 + 4 Donate-a-cry) | 0 | 47.9 s | 63 s |
| `h9v30` | C3F validation | val | 29.7 cm | 10 (Donate-a-cry) | 2 × 6 s | 69.3 s | 101 s |
| `h9t36` | C3F training | train | 36.4 cm (A4 diagonal, type `36 cm`) | 8 (3 ESC-50 + 5 Donate-a-cry) | 0 | 49.6 s | 65 s |
| `h9v36` | C3F validation | val | 36.4 cm | 10 (Donate-a-cry) | 2 × 6 s | 69.5 s | 101 s |
| **total** | | | | **36** | **4** | 236 s | **≈ 5.5 min** |
- 36 previously uncaptured cry groups (one clip each), never in t30, v30f, the test split or a final playlist.
  Train-partition groups are used only for training and val-partition groups only for validation.
  Training: all 7 free ESC-50 groups (weakest source), 1 per non-hungry Donate-a-cry category (belly pain, burping,
  discomfort, tired), then hungry groups by hash. Validation: 20 of the 25 free val groups by hash (all "hungry";
  **no unused val ESC-50 group exists**).
- No non-cry clips. Non-cry/room evidence reuses the existing data: t30 non-cry (60 clips + 10 silences, training CV),
  ambient train 60 min (training), ambient development 25 min (2nd use), the **reserved ambient holdout 19 min
  (unopened; first opening only after C3F is frozen)**, plus the 4 new ambient non-cry trials (labelled
  `ambient_room`, not "silence"; your description of what was audible is stored with each).
- Estimate basis: actual clip durations + 1.92 s per clip (measured on both HW-08 captures: settle 1.2 s + load
  and checks) + 6 s per ambient trial. Not included: your condition answer after each of the 40 trials (~5–10 s each, ≈ 4–6 min)
  and any waiting for a chopping burst to pass. Speaker unmuted ≈ 15–20 min in total.

## 4. Room conditions (chopping, chickens) — what changes
Your room cannot be silent and that is accepted: nothing here requires silence, and nothing promises accuracy.
- **Chopping does not have to finish before HW-09 starts.** Recommendation (not a requirement): if the chopping is in
  the same room or right beside the board, ask for a pause during each ~2-minute playback block if that is easy. Why:
  the cries reach the board only modestly above the room sound (t30 cry windows: median ≈ 1.3 nats above room tone),
  and sharp board impacts at close range can be as loud as the playback, masking whole windows. That would weaken
  training labels and make validation harder. Chickens outside: just proceed and flag them when audible.
- **Pacing without skipping:** the next clip starts only after you answer the condition prompt for the previous one.
  If a loud chopping burst is under way, you may wait (up to ~30 s) before answering. Never skip, repeat or replace a
  clip; the session stays at exactly the 40 planned trials.
- **Flagging (before any model score exists):** right after each clip you answer, in your terminal:
  `n` nothing notable beyond the usual room sound · `a` a non-playback sound was audible (chopping, chickens, …) but
  you could still clearly hear the cry · `o` **clearly obscured**: a non-playback sound was about as loud as or louder
  than the playback for roughly half of the clip or more, so you could not follow the cry. `a`/`o` need a short note
  (what, how loud/long). After each no-playback trial you describe what was audible (required text). Before each block
  you describe the room. No model score is shown during capture (the tool prints only window counts, the phone stays
  off, and C3F is not trained until afterwards), so flags cannot be influenced by scores.
- **Flags are metadata only** (C3F amendment 1, declared before the data exist): flagged clips are never dropped,
  relabelled, reweighted or replaced; they stay in training and in the 20-trial validation exactly as planned, and the
  acceptance rule is unchanged. Recall by flag (n/a/o) is reported next to the result, descriptively. Technical
  rejections by the tool (no window, invalid audio, overrun) are recorded with their reason and are not replaced.
- **The 4 no-playback trials are "ambient non-cry"**, with your description stored per trial. An alarm on one of them
  counts against C3F (acceptance (d): 0/4), even if chopping was audible — that is the room the monitor would face.
- **Announcement:** before each of the four blocks I will write `PLAYBACK ABOUT TO BEGIN — block …, N clips, ≈ s`
  here, and the tool itself shows `PLAYBACK ABOUT TO BEGIN …` and waits for your Enter. Nothing plays before that.

## 5. Sequence (power ON once, OFF once) — total ≈ 35–40 min
| # | step | evidence | time |
|---|---|---|---|
| A | USB-DBG in, SW1 OFF check, laptop on mains + home Wi-Fi (192.168.0.104), speaker **muted**, phone monitoring **OFF** → SW1 ON | marker | 2 min |
| B | serial capture + backend; `freeze.py --verify` = FROZEN OK; probe `--expect netfeat-hw08` PASS; `#ID`/`#FEATCFG` identity; record `boot_id` | probe, serial | 6 min |
| C | place laptop at **29.7 cm** (A4 long edge), measure; volume 100 %; unmute | setup.json | 2 min |
| D1 | room description → PLAYBACK ANNOUNCEMENT → capture `h9t30` (8 clips, flag after each) | `capture_<S>h9t30/` | 3 min |
| D2 | room description → PLAYBACK ANNOUNCEMENT → capture `h9v30` (10 clips + 2 ambient trials, flag/describe after each) | `capture_<S>h9v30/` | 4 min |
| E | **mute**; move to **36.4 cm** (A4 diagonal), re-measure; check `boot_id` unchanged; unmute | marker | 3 min |
| F1 | room description → PLAYBACK ANNOUNCEMENT → capture `h9t36` (8 clips, flag after each) | `capture_<S>h9t36/` | 3 min |
| F2 | room description → PLAYBACK ANNOUNCEMENT → capture `h9v36` (10 clips + 2 ambient trials, flag/describe after each) | `capture_<S>h9v36/` | 4 min |
| K | **mute**; SW1 OFF; stop capture/backend; `check_main_log.py`; one `boot_id` throughout | checks | 5 min |
Each capture block repeats the device/volume/distance prompts; anything vague ("about", "~", "idk") stops before
playback. The serial log between blocks is **not** used as data (it would be extra no-playback trials).

## 6. Stop conditions (no retry, no upload, no reset, no halt)
Probe not PASS (image differs → stop; restoring any image needs its own approval) · identity mismatch (build, dump=1,
buz=muted, model, BMFEAT2) · any new `#BOOT`, `boot_id` change or `#FATAL` (HW-08 had an unexplained restart) ·
`#BUZ … muted=0` · laptop IP ≠ 192.168.0.104 · setup rejected or changed mid-run (tool stops; captured clips kept) ·
heat/smell · you say stop (e.g. if the noise makes the block pointless). A stopped block is recorded as stopped; it is not repeated in this session. (If a validation block stops, C3F has
fewer than 20 validation cries and is NOT EVALUABLE under its protocol; that is reported, not patched.)

## 7. Commands (`<S>` = session stamp)
```powershell
$py = ".\.venv\Scripts\python.exe"; $d = "evidence\hardware\hw09_<S>"; $log = "$d\serial.log"
& $py tools\hw\serial_capture.py --auto --seconds 5400 --stop-file $d\STOP_CAPTURE --out $log
& $py backend\run_server.py --config backend\config.local.toml
& $py ml\freeze.py --verify; & $py tools\hw\probe_readonly.py --expect netfeat-hw08
# YOUR terminal (one block at a time, on my cue):
$py = ".\.venv\Scripts\python.exe"; $log = "evidence\hardware\hw09_<S>\serial.log"
$b = @("--expect-build", "Nov 20 2026 02:48:09", "--feature-version", "BMFEAT2", "--expect-volume", "100", "--log", $log)
& $py tools\hw\capture_training.py --session <S>h9t30 --manifest ml/manifest/playback_hw09_t30.csv --expect-distance-cm 30 --noplay-trials 0 --noplay-category ambient --flag-conditions @b
& $py tools\hw\capture_training.py --session <S>h9v30 --manifest ml/manifest/playback_hw09_v30.csv --splits val --expect-distance-cm 30 --noplay-trials 2 --noplay-category ambient --flag-conditions @b
& $py tools\hw\capture_training.py --session <S>h9t36 --manifest ml/manifest/playback_hw09_t36.csv --expect-distance-cm 36 --noplay-trials 0 --noplay-category ambient --flag-conditions @b
& $py tools\hw\capture_training.py --session <S>h9v36 --manifest ml/manifest/playback_hw09_v36.csv --splits val --expect-distance-cm 36 --noplay-trials 2 --noplay-category ambient --flag-conditions @b
```
Manifest hashes: `ml/reports/hw09_capture_plan.json`.

## 8. What it can and cannot establish
Can: board-domain BMFEAT2 windows for 16 new training cries and 20 new validation cries at two measured distances,
for C3F (trained/selected on training data only, frozen, then validated once). Cannot: any on-board detection
accuracy, notification timing, external-microphone compliance, other rooms/days, or non-cry false-alarm rates for
household sounds beyond the existing data. The room noise (chopping, chickens) is recorded, not controlled; flags
are your judgement at the time, not a measurement. The validation cries are all Donate-a-cry "hungry", the easiest source
out of fold, so their recall will likely overstate recall on other cry sources.

## 9. Approval text
> I approve HW-09 (`docs/hardware/hw09_cry_capture.md`) exactly as documented: NO upload; power the board ON once
> (SW1) and OFF once; read-only probe `--expect netfeat-hw08` (no reset/halt/flash command) and console identity of the
> installed `netfeat_c3` image (build Nov 20 2026 02:48:09, dump=1, buzzer muted); then 40 trials in total —
> 36 cry clips (16 train-partition, 20 val-partition, from `ml/manifest/playback_hw09_{t30,v30,t36,v36}.csv`) and
> 4 six-second no-playback ambient non-cry trials — at 29.7 cm (A4 long edge) and 36.4 cm (A4 diagonal), laptop speakers "Speakers (Realtek(R)
> Audio)" at 100 %, unmuted only during capture, phone monitoring OFF; the room
> is not silent (chopping, chickens): I flag every trial (n / a / o, ambient description) right after it as in §4,
> flagged trials are kept and never replaced, and playback starts only after the announcement; then shutdown K. No evaluation claims from this
> session. Stop on any §6 condition. No retry, upload, reset, halt, codec experiment or extra trial.
