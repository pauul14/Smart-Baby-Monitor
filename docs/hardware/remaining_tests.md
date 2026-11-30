# Remaining tests — instructions (status 2026-11-20)

**HW-07 EXECUTED 2026-11-19 (`evidence/hardware/hw07_20261119T1713Z/SESSION.md`): T2 PASS, T4 PROVISIONAL done, T3 done (recording on the phone), E7 UNAVAILABLE; T1 (F5) NOT EVALUABLE again (humidity 88 %). Package: `docs/hardware/hw07_evidence_session.md`** (T1 → T2 → T4 provisional → T3;
E7 if an instrument is available; T5 deferred). The blocks below remain the detailed reference.

Everything here runs on the image already on the board (`env:netmute`, ELF `63b2be03…`, HW-04) — **no upload**.
Every board session still needs its own written approval (approval text at the end of each block). Use the same
session pattern as HW-06: power ON once → read-only probe `netmute-hw04` + `#ID` (build `Nov 19 2026 19:52:46`) →
tests → shutdown (SW1 OFF once). Boot-only lines are not captured (the ST-LINK port appears after power-on).
Never test on an infant. The buzzer stays muted unless an announced buzzer test is approved.

| # | test | requirement | blocked by | board time |
|---|---|---|---|---|
| T1 | F5 stuck test alarm (step G) | R11, finding F5 | room humidity ≥ 85 % at power-on | ≈ 15 min |
| T2 | light change with controlled steps | R8, E3 | a lit room | ≈ 10 min (can share T1's session) |
| T3 | stale indication on the phone + restart view | R32, E6 | nothing | ≈ 5 min (inside any session's shutdown) |
| T4 | on-device acoustic evaluation E1 + crying-to-notification E2 | E1, E2, R13, R15, R16, R30 | **instructor's microphone decision**, then approval | ≈ 70–80 min |
| T5 | O1 confirmation (no board) | — (diagnosis only) | nothing | ≈ 5 min, router page |
| T6 | reference instrument comparison | E7 | an available thermometer/hygrometer | ≈ 10 min |

## T1 — F5 stuck test alarm (G criteria revision 2, unchanged)
Precondition before asking for power: room humidity clearly below 85 % (air-conditioning/dehumidifier running, or a
drier day), temperature 18–32 °C, so no room alarm starts. If the board is not NORMAL for 30 s, the tool records NOT
EVALUABLE (no key press) — that is a valid outcome, not a failure.
1. YOU: SW1 ON. 2. AUTO: capture, backend, probe, identity. 3. YOU, own terminal:
   `.\.venv\Scripts\python.exe tools\hw\stuck_alert_check.py --session <S>g --log <log> --expect-build "Nov 19 2026 19:52:46"`
   — UP, ~3 s, UP; photo of the ALERT screen; Enter; wait ~40 s; type what page 1 shows.
4. PASS = G1, G2, G3a, G3b, G3c (≤ 24.88 s), G4, G5 (`docs/hardware/hw06_g_h_retest.md` §2). The original 15 s
   comparison is reported separately and does not decide PASS.

## T2 — light change
With the room lit (lux > 50 on page 2): note the reading; cover only the AP3216C window with an opaque card for 15 s
(lux < 10; proximity may rise — record both); uncover. Expected: `#READ lux` follows; informational
`light_change` point events "dark" then "bright" after the 10 s dwell (thresholds 50 / 10 lux, `src/app/app.h`,
`task_monitor.c:94-95`; no alarm). Evidence: serial log + photo of page 2 before/during.

## T3 — stale indication and restart view (phone)
Phone monitoring ON, app open on Home. At the end of a session, before SW1 OFF: note "last update"; switch SW1 OFF;
keep the backend running; watch the app until Home shows "Server connected · board data stale" (backend
`stale_after_s` = 20 s, `backend/app/config.py`; later "offline" after `offline_after_s`); take a screenshot with the
clock visible; then switch monitoring OFF. Pass: stale shown within 20 s + one app poll after the last upload.

## T4 — on-device acoustic evaluation (after the instructor accepts M1)
`tools/hw/evaluate_acoustic.py` with `ml/manifest/playback_test.csv` (24 cry, 32 non-cry incl. speech, household,
music; split = test only, checked) — ≥ 20/≥ 20 for E1 and the cry trials double as the ≥ 10 E2 trials (phone
notification timing, delivery success/failure recorded separately). Before playback, **measure and record** the
output device, Windows volume and speaker-to-board distance with a ruler (`audio_endpoint.ps1` readout; the HW-05
distance was only estimated). Phone monitoring ON. The model stays frozen; no tuning. Report the confusion matrix,
P/R/F1, false positives, failures and both timing intervals exactly as the tool defines them.

## T5 — O1 confirmation (board OFF)
In the router's client list: which device (MAC) holds 192.168.0.100 now, and whether `92-00-DC-AD-B4-F9` belongs to
another household device. Record a screenshot. Interpretation in
`evidence/hardware/hw06_20261119T1559Z/FINDING_O1_upload_gap_after_wifi_recovery.md`.

## T6 — reference comparison
Place the reference thermometer/hygrometer next to the board for 10 min; record both every minute; report the mean
difference. Skip (and keep E7 PENDING) if no instrument is available.

## Approval text template (fill one block per session)
> I approve <session id> on the installed HW-04 image (ELF 63b2be03…), NO upload, rebuild, reset/halt or codec change:
> power-on, read-only probe netmute-hw04 + identity, then <T1 / T2 / T3 / T4 as listed>, then shutdown. Buzzer muted
> <unless: announced buzzer test in step …>. Speaker <device, volume %, measured distance with unit> (T4 only).
> Stop on any stop condition; no retry, re-run, criteria change or peripheral experiment.
