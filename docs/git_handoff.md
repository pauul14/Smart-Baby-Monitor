# Git handoff for Codex

Claude never stages, commits, tags, pushes or publishes. Codex performs Git
operations only after the user approves each handoff.

Identity for every commit (author and committer):
`pauul14 <148431467+pauul14@users.noreply.github.com>`.
No AI co-author trailers. No backdating. No visibility/collaborator changes.
Never commit: `CLAUDE.md`/`claude.md`, `secrets/`, `backend/config.local.toml`,
`include/bm_secrets.h`, `android/**/raw/bm_ca.pem`, databases, audio files,
`.ref/` (schematic, reference clones), the course PDF, `.pio/`, `.venv/`.
`.gitignore` already excludes these — verify with `git status --ignored` before
staging. No project licence has been chosen; do not add one.

Branch model (proposal; adjust if the user prefers): `main` holds reviewed
milestones; work happens on `dev` and milestone commits are merged to `main`;
the submission is tagged `v1.0-submission` on `main`.

---

## Handoff 1 — foundational snapshot + first milestone (ready 2026-11-18)

No local repository exists yet (`git init` not run). Remote: the user's GitHub
account `pauul14`; repository name chosen by the user (suggested
`BCA182-Project1-Smart-Baby-Monitor`, private until the user decides).

Two commits keep the history meaningful (stage by path):

**Commit 1 — foundation** (`.gitignore .vscode/ README.md ATTRIBUTION.md RESUME.md
platformio.ini boards/ include/ lib/ src/bsp/ src/common/ src/proof/ src/core/
backend/ tests/ tools/build/ tools/hw/ tools/provision.py tools/selftest_backend_tls.py
tools/run_offline_checks.py docs/ evidence/offline/backend_tls_selftest.json`):

```
Add project foundation: board proof, device logic core, backend

- PlatformIO stm32cube project for RT-Spark (custom board manifest, linker
  script, generated HAL config), FreeRTOS V10.3.1 vendored from STM32CubeF4 1.28.1
- Board-proof firmware: serial log, LED blink, three scheduled tasks with
  period/stack/heap reporting (hardware proof pending approval HW-01)
- Portable device logic with host unit tests (thresholds, cry confirmation,
  alarms, retention queue, motion, bounded JSON)
- FastAPI + SQLite backend with token auth, idempotent ingestion, debounced
  alerts, offline/stale detection, acknowledgements; loopback TLS self-test
- Requirements matrix, inventory/pins, architecture, RW007 protocol study,
  alert rules, hardware approval batches
```

**Commit 2 — firmware and ML milestone** (`src/drivers/ src/app/ src/audio/ src/net/
tools/host/ ml/ evidence/offline/offline_checks_*.json` and any remaining files):

```
Add main firmware, RW007 driver and first cry-detection pipeline

- Six FreeRTOS tasks (audio, sensor, monitor, ui, net, health) with queue,
  mutex and notification design; Lab 4 sensor/LCD/key drivers ported
- ES8388 + I2S3 full-duplex DMA capture (onboard mic path, unverified on HW)
- Streaming log-mel/pitch feature extractor shared by firmware and training,
  host parity tests against numpy
- Group-disjoint dataset splits (ESC-50, donateacry, Mini LibriSpeech),
  development MLP 72-8-1 exported to C (not frozen; validation results only)
- RW007 SPI-mode driver and Wi-Fi join diagnostic (no IP stack yet)
```

Pre-commit checks for Codex:
```powershell
git status --ignored --short | Select-String -Pattern "secrets|config.local|bm_secrets|\.pem|\.sqlite|CLAUDE|ml/data"   # only '!!' lines allowed
.venv\Scripts\python tools
.venv\Scripts\python tools\run_offline_checks.py     # ALL PASS expected
```
Dry-run file list (throw-away git-dir): 146 files incl. 34 FreeRTOS files; no
secret, audio, database, `.ref`, `.pio` or `.venv` path.

Later handoffs will be appended: hardware proof evidence (HW-01), sensors/audio
on hardware (HW-02), Wi-Fi bring-up (HW-03), networking, frozen model, Android app,
integration evidence, final report and the `v1.0-submission` tag.

## Handoff 2 — HW-01 evidence, preflight/guard, network stack, Android source (ready 2026-11-18)

If Handoff 1 has not been committed yet, commit it first, then this as separate commits:
1. `tools/hw/ tools/build/upload_guard.py tests/tools/ evidence/hardware/ evidence/offline/upload_guard_selftest/
   evidence/offline/flash_sector_map.json docs/hardware/` — "Record HW-01 board proof and add fail-closed preflight and upload guard"
   (HW-01 rev 3 evidence incl. the verbatim LED observation; rev 2 stop evidence).
2. `src/bsp/console.c src/app/task_ui.c tools/hw/check_main_log.py` — "Fix log truncation and add LED identification phase".
3. `lib/mbedtls/ lib/lwip/ src/net/ tests/host/tls_https_client.c tests/net/ docs/tls_selection.md platformio.ini
   ATTRIBUTION.md evidence/offline/tls_host_client.json` — "Add Mbed TLS 3.6.8 and lwIP 2.2.1 HTTPS transport".
4. `android/` — "Add Android app source (not yet built)".
5. remaining docs/evidence (`RESUME.md`, `docs/requirements_matrix.md`, `docs/ml.md`, `evidence/offline/offline_checks_*`).
Check before staging: `android/app/src/main/res/raw/bm_ca.pem`, `include/bm_secrets.h`, `secrets/`
must show as ignored; `src/net/bm_secrets_synthetic.h` is intentionally committed (dummy values).

## Handoff 3 — HW-02 evidence, integration code, runners, music provenance, report draft (2026-11-18)

Publication rules for this handoff (in addition to the general rules above):
- **Do not commit** `evidence/hardware/images/` (archived firmware ELF/BIN) or any
  `evidence/hardware/probe_*/flash_*.bin` (raw board dumps). Add to `.gitignore` before staging:
  `evidence/hardware/images/` and `evidence/hardware/**/flash_*.bin`.
- **Do not commit** `.tools/` (Android Studio/SDK), `ml/data/` (audio, features), `secrets/`,
  `include/bm_secrets.h`, `android/app/src/main/res/raw/bm_ca.pem`, `backend/data/`.
- `src/net/bm_secrets_synthetic.h` (dummy values) and `ml/manifest/extra_librosa_music.csv`
  (licence/attribution/hash rows, no audio) ARE committed.

Suggested commits:
1. `evidence/hardware/hw02_*/ evidence/hardware/probe_20261118T133210Z/ (without flash_*.bin)
   evidence/hardware/upload_20261118T133259Z.json docs/hardware/` — "Record HW-02 main-firmware session"
2. `tools/hw/ tests/tools/ tools/build/upload_guard.py` — "Add HW-03 preflight profile and session runners"
3. `tests/host/e2e_host_client.c tests/net/ evidence/offline/e2e_host_contract.json` — "Add host end-to-end contract test"
4. `ml/ (no data) platformio.ini` — "Add licensed music provenance, split override, playback manifests"
5. `docs/report/ RESUME.md docs/requirements_matrix.md` — "Draft report and demonstration script"

## Handoff 4 — runner hardening, resilience/mic/smoke runners, HW-03 rev 2, network setup (2026-11-18)
Commits (stage by path; secrets/tools/data rules above still apply):
1. `src/app/ ` — "Add periodic #ID identification, LED re-test keys and network state logging"
2. `tools/hw/ tests/tools/` — "Harden acoustic evaluation, add smoke, resilience and microphone runners"
   (note: `tools/hw/notification_trials.py` was deleted and replaced by `button_notification_smoke.py`;
   formal trials moved into `evaluate_acoustic.py`)
3. `docs/hardware/ docs/timing_and_clocks.md docs/requirements_matrix.md docs/report/` —
   "Revise HW-03, add network setup and firewall proposal, update evidence plan"
4. `android/` — "Move Android build to AGP 9.5.1 / Gradle 9.9.1 / SDK 36 (not yet built)"

## Handoff 5 — Android build, long serial capture, latency wording, firewall scope (2026-11-18)
Commits (stage by path; secrets/tools/data rules above still apply). Never stage `android/local.properties`,
`android/app/src/main/res/raw/` (generated CA), `android/.gradle/`, `android/app/build/` or `.tools/`.
1. `android/` (incl. `gradlew`, `gradlew.bat`, `gradle/wrapper/gradle-wrapper.jar`, `app/lint.xml`,
   `app/src/test/.../ParseTest.kt`) `.gitignore` — "Build Android app on SDK 36, add parser tests and lint config"
2. `evidence/offline/android/` — "Record Android build, unit-test and lint results"
3. `tools/hw/serial_capture.py tools/hw/evaluate_acoustic.py tests/tools/` — "End serial capture by stop file;
   report OS audio-output delay as unmeasured"
4. `docs/ RESUME.md` — "Narrow firewall proposal, update HW-03 capture and status"


## Handoff 6 — provisioned build preparation, image pin, phone install tool, HW-03 rev 3 (2026-11-18)
Never stage: `secrets/`, `include/bm_secrets.h`, `backend/config.local.toml`, `android/app/src/main/res/raw/`,
`evidence/hardware/images/` (the prepared image contains Wi-Fi credentials and the device token),
`.pio/`, `.tools/`, `android/app/build/`, `android/local.properties`.
1. `tools/build/upload_guard.py tools/build/prepare_image.py tests/tools/test_upload_guard.py tests/tools/test_prepare_image.py`
   — "Pin the reviewed image hash in the upload guard (G3)"
2. `tools/phone/ tests/tools/test_install_apk.py android/app/src/main/res/values/keep.xml` — "Add scoped APK install tool"
3. `tools/check_real_config_loopback.py evidence/offline/backend_real_config_loopback.json evidence/offline/android/
   evidence/hardware/prepared_HW-03.json` (hashes/map only) — "Record provisioned build checks"
4. `docs/hardware/ android/README.md RESUME.md docs/git_handoff.md` — "Add HW-03 revision 3 package"

## Handoff 7 — buzzer mute, frozen model, offline test, morning batch, docs (2026-11-19)
Never stage (in addition to Handoff 6): `ml/data/` (audio, caches incl. `cache_prev_*`), `evidence/hardware/images/`,
secrets. Commit `ml/models/model.json`, `ml/models/frozen.json`, `ml/models/prev_cry-46d8323100/` (small JSON/header
copies), reports and manifests.
1. `src/app/app.h src/app/task_ui.c src/app/task_monitor.c src/app/task_health.c platformio.ini tools/hw/session_common.py
   tests/tools/test_identity_buz.py` — "Add volatile buzzer mute for test images (logged, key toggle)"
2. `ml/models/ ml/reports/ ml/manifest/feature_stats.json ml/manifest/playback_test.csv src/audio/cry_model_data.h docs/ml.md`
   — "Retrain with licensed music, freeze cry-a021629081, record one offline test run"
3. `tools/hw/night_hw03.py tests/tools/test_night_hw03.py tools/hw/button_notification_smoke.py tools/hw/resilience_runner.py
   tools/build/upload_guard.py evidence/hardware/prepared_*.json` — "Add unattended runner; pin morning netmute image"
4. `evidence/hardware/buzzer_ack_* evidence/hardware/park_* evidence/phone/ evidence/offline/` — "Record console listens,
   park, phone installation and offline checks"
5. `docs/ README.md RESUME.md` — "Add diagrams, morning batch rev 4, report and status updates"
Author/committer: pauul14 <148431467+pauul14@users.noreply.github.com>; no AI co-author lines.

## Handoff 8 — phone→backend diagnosis, matching UI pass, re-pinned images (2026-11-19)
Never stage: `android/dist/` (APK copies), `evidence/hardware/images/`, secrets, build/cache dirs.
1. `android/app/src/main/res/ android/app/src/main/java/ android/README.md` — "Restyle the Android app (calm card UI, status chips)"
2. `src/app/task_ui.c tools/ui/lcd_preview.py evidence/offline/ui_preview/ docs/ui_design.md` — "Restyle the LCD to match the app; add host layout preview"
3. `evidence/hardware/prepared_*.json evidence/offline/ evidence/phone/ docs/hardware/hw03_morning_batch.md` —
   "Re-pin netmute/net images after the UI pass; record phone-to-backend diagnosis"
4. `docs/ README.md RESUME.md .gitignore` — "Update report, demo script, status and handoff"
Author/committer: pauul14 <148431467+pauul14@users.noreply.github.com>; no AI co-author lines.
