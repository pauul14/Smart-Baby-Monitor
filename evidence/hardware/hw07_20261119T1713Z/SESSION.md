# HW-07 session 20261119T1713Z — no-upload evidence session (F5, light, PROVISIONAL cry evaluation, stale state)

Approval: `APPROVAL.md` (verbatim). Installed image HW-04 `env:netmute` ELF 63b2be03 — no upload, rebuild, reset/halt,
codec change, model/threshold change or re-run. Buzzer muted throughout. Power: SW1 ON once, OFF once (17:44:52Z).
Before the session (user-requested): backend-only fix F7 (`/status` faults derived from the device's fault events),
offline ALL PASS `evidence/offline/offline_checks_20261119T171255Z_f7.json`.

| step | result | evidence |
|---|---|---|
| A | speaker muted at 100 %, Spotify + Chrome closed, no BT/headphones (Windows readout + user). **Deviation:** the user switched SW1 ON at action 3 (misread the cue), so the "no ST-LINK while SW1 OFF" check was skipped; this was the session's single power-on | marker `A_deviation` |
| B | PASS: probe `netmute-hw04` 8/8 (flash = HW-04 image); `#ID` build 19:52:46, cry-a021629081, thr 0.94, net=1, buz=muted; audio counters advancing, 0 capture errors; boot-only lines unavailable (declared) | `probe_preflight.txt`, `../probe_20261119T171609Z/` |
| T1 F5 | **NOT EVALUABLE**: `rh_high` started at uptime 63.2 s (88.08 %); state `alert` throughout the 30 s precondition; no key press. **F5 remains unverified on hardware** | `../stuck_20261119T1713Zg/` |
| T2 light | **PASS L1–L5**: base 0.0 lux (4 readings); flashlight 608.6–927.8 lux, `light_change` value 724.15; off 0.0 lux, `light_change` value 0.0; no obstruction (prox ≤ 14) | `../light_20261119T1713Zl/` |
| T4 cry (PROVISIONAL) | COMPLETE 61/61 trials, 0 invalid, no setup change (S1–S4 PASS: Speakers (Realtek(R) Audio), 100 %, 30 cm via A4 long edge 29.7 cm, "measured"); trials 17:25:01–17:41:43Z. Results below | `../eval_20261119T1713Ze/` |
| T3 stale | phone screen recording made by the user (Home, clock visible) across SW1 OFF — **file kept on the phone, not copied into the evidence folder**. Server side: last telemetry 17:44:51.048Z → stale from +20 s (17:45:11Z, `stale_after_s` 20) → offline alert id 35 at 17:45:22.296Z (+31.2 s, `offline_after_s` 30) | `backend.log`, backend DB (read-only), marker `T4_done` |
| E7 | reference instrument **UNAVAILABLE** (none stated by the user; no purchase) | — |
| K | runtime log checks all PASS (window period, valid windows, sensor quality, no overruns, heap, stacks, no #FATAL, no truncation); 0 #BOOT after capture start; no `#BUZ … muted=0`; capture ended at power-off; backend stopped; no tools running | `checks.json` |

## T4 — PROVISIONAL engineering evidence (onboard microphone M1; instructor acceptance pending; does NOT satisfy the external-microphone requirement)
**Classification** (device cry-start event = frozen MLP cry-a021629081, threshold 0.94, firmware 2-of-3 + suppression):
| | detected | not detected |
|---|---|---|
| cry (24) | TP 6 | FN 18 |
| non-cry (37: 15 speech, 2 music, 15 household, 5 live silence) | FP 0 | TN 37 |
Precision 1.00, recall 0.25, F1 0.40. The 2-of-3 rule applied to the device's own `#WIN` outputs agrees with the device
events in 61/61 trials (misses come from the model outputs, not the event logic). 13/24 cry clips reached p ≥ 0.94 in at
least one window but only 6 in two of three consecutive windows; 1/37 non-cry clips reached ≥ 0.94 in one window (no
event). Missed clips are not simply quieter (clip RMS median −19.4 dBFS missed vs −22.1 dBFS detected). Offline test for
comparison (dataset audio, digital path): recall 0.81 clean / 0.77 device-like — the on-device recall here is much lower.
**Notification delivery:** 6/6 detected cries delivered to the phone; 0 delivery failures.
**Timing (6 delivered trials):** playback start → phone notification 6,046 / 8,988 / 10,264 ms (min/median/max);
device cry event → phone notification 2,607 / 4,336 / 5,475 ms; playback → backend alert 3,537–8,140 ms.
Capture-to-notification is NOT measured: it equals playback→notification minus the unmeasured OS audio-output delay
(no bound claimed); phone clock offset error ≤ half the app's API round trip.
**Limits:** onboard microphone; laptop-speaker playback of licensed recordings at an A4-measured ~30 cm (29.7 cm) and
100 % volume; one room, one session; not real infants. No tuning was done or is proposed from these results.
