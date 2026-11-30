# Demonstration video script (≈ 6–7 min) — DRAFT 2026-11-21

Rules: show only real behaviour and real evidence; say "classroom prototype, not a medical device" at the start;
never an infant; licensed prerecorded audio only. Filming the board is a board session and needs its own approval.
**The board currently holds the diagnostic capture image `netfeat_c3` (`c0518509…`), not the product-test image**:
before filming, one approved upload of the archived HW-04 image `netmute` `63b2be03…` (probe `--expect netfeat-hw08`
first), buzzer muted unless an announced buzzer moment is approved. Segments
marked **[PENDING]** may only be filmed after their test is done; otherwise show the slide saying it is pending.

| t | shot | narration / action | evidence on screen | status |
|---|---|---|---|---|
| 0:00 | title + board | project, student **[MISSING]**, disclaimer | — | ready |
| 0:20 | board close-up | parts by silkscreen: LCD, keys, AHT2x, AP3216C, microphone M1, RW007 | vendor layout vs. board | ready |
| 0:50 | VS Code | the pinned image and its guard/probe records: `prepared_HW-04.json`, the approved restore upload, probe PASS | evidence files | needs the restore upload (approval) |
| 1:20 | board + LCD | power on: dark LCD pages 1–3 with units, buzzer-muted label; serial `#ID` line | LCD, serial | ready |
| 2:00 | board | fingertip on AHT2x (temp/RH rise); cover the AP3216C (proximity → obstruction event); tilt the board (`device_moved`) | `#READ`/`#EVT` lines, app | ready (re-shows HW-03 E) |
| 2:50 | phone app | Home: board online, live values, last update; History; Settings | app screens | ready |
| 3:20 | board + phone | UP = test alarm → LCD ALERT, red LED, phone notification "test"; Acknowledge on the phone → `#ACK,remote` | notification, serial | ready (button-triggered, not crying) |
| 4:00 | router/laptop | router Wi-Fi off: board keeps local alarms (UP), uploads queued; Wi-Fi on: board rejoins, backlog delivered, "wifi restored" event | serial, app History | ready (HW-06 H) |
| 4:50 | board OFF, phone | app shows "board data stale" after 20 s, then "Offline" | app Home | ready (HW-07 T3 recording exists on the phone; copy it into evidence) |
| 5:10 | speaker + board + phone | licensed **test** cry clip → LCD "CRYING?", phone notification "Possible baby crying detected" | notification + backend alert | **[PENDING]** — HW-07 (PROVISIONAL, onboard mic, baseline) detected 6/24 cries at 29.7 cm, so a live detection on camera is unreliable; no candidate passed (C2–C3G, `docs/ml.md`) → show a slide with the HW-07 provisional numbers and "candidates did not pass their predeclared criteria" |
| 5:40 | slides | offline test table (`docs/ml.md`), hardware results (`docs/report/project_report.md` §6, §9), findings F1–F7 and their status (F5: verified on the device trace, diagnostic image), memory/stack/timing table, diagrams, limitations (RAM-only queue, onboard mic pending acceptance, O1) | report | ready |
