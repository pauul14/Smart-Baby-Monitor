# HW-03 rev 4 session 20261119T0805Z

Approval (user, 2026-11-19): rev 4 exactly as documented; ONE upload of netmute ELF
7542b19ee56fc395a0b83b40e16e8e9a7d2e37558b5c8bc42c032fb121f34fd5 to sectors 0-5 with its 2 inherent resets;
sequence A-K with the user present; announced buzzer test in E only; laptop speaker unmuted only in F and I at
50 % volume and 40 cm distance. Stop on any section 3 condition. No retry, extra upload, reset or halt.

## Pre-checks done before step A (all PASS)
- pinned ELF/BIN restored to .pio/build/netmute (hashes = pin); nobuild dry run compiled nothing
- laptop 192.168.0.104 on mains; firewall Option A present; backend PID 11372 running (real config)
- phone APK 63022c78 installed, monitoring OFF; FROZEN OK; tool tests 68/68

## Log (UTC, verbatim user observations in quotes)
Every step is time-stamped in `markers.jsonl` (verbatim user words, or LOG CHECK / AUTO notes by Claude).

## Results (written 2026-11-19 ~11:05 UTC, before monitoring OFF was confirmed)
| step | result | evidence |
|---|---|---|
| A | PASS: SW1 OFF -> ST-LINK absent as expected (powered only with SW1 ON); ON 08:11:43Z, "did not beeped" | markers |
| B | PASS: one ST-LINK (COM3), laptop .104, backend up; probe PASS 8/8 (flash = HW-02 image); capture started 08:11:56Z | probe_20261119T081145Z |
| C | PASS: ONE upload, Programming Finished / Verified OK / Resetting Target; `#ID ... model=cry-a021629081,thr=0.94,feat=BMFEAT1,dump=0,net=1,buz=muted`, `#BUZ muted=1` | upload_console.log |
| D | PARTIAL: app live values PASS (user words); device_moved = real tilt (log); host fix uvicorn keep-alive 30 s; backend outage R1-R5 PASS, **R6 FAIL -> F1** | resilience_backend_20261119T0805Zb |
| E | PASS with findings: LCD 3 pages (photos); LED test red / yellow / none (**F2**: PF11 is yellow, code says blue); U8 +2.15 C / +4.6 %; cover prox 1023 + obstruction events; light not demonstrable (dark room); tilt 62.6 deg + device_moved; mic capsule fitted (photo); buzzer heard, DOWN stopped it, re-muted 09:07:59Z; double key registrations (**F3**) | markers, photos |
| F | INCOMPLETE: **F4** mic input flat (~-20 all session). Deviation directed by the user: BT speaker, Windows 20 %, "~20" with the unit UNKNOWN (not clarified yet; not to be guessed) instead of laptop speaker 50 % / 40 cm | mic_20261119T0805Zm, FINDING_F4 |
| G | COMPLETE 1/1: phone receipt ~1 s, `#ACK,remote`; **F5** ALERT latched after 2 test alarms in 10 s | smoke_20261119T0805Zg, FINDING_F5 |
| H | INCOMPLETE: R1 R2 R3 R4 R7 PASS, R5 R6 FAIL; no rejoin after router returned (**F6**); section 3 stop ">3 failed Wi-Fi joins" -> stopped, no retry | resilience_wifi_20261119T0805Zw, FINDING_F6 |
| I | DEFERRED (user choice) until F4 is fixed; new approval needed | markers |
| J | PASS: new boot_id 1730667435; buz=muted; Wi-Fi joined on 1st attempt after cold start; backend boot + wifi_restored events; F5 latch cleared; 64 queued unsent items lost at power-off (RAM queue, by design; evq_drop_e=0). Capture gap 0-20 s after boot (tool has no reconnect; second file serial_after_J.log) | serial_after_J.log |
| K | PASS (laptop side): check_main_log serial.log 17/17; capture stopped 10:58:40Z; backend stopped; no tools running; board OFF + BT speaker disconnected (user 11:03Z); phone monitoring OFF (user 11:1xZ, marker K_monitoring_off) -> session CLOSED | check_main_log_*.json |

Limits held: exactly 1 upload; 2 user power cycles (A, J); buzzer unmuted only inside E; no retry, extra reset or halt.
Image at the end = netmute 7542b19e (`.pio/build/netmute/firmware.elf` hash re-checked 10:59Z).

## Errata (2026-11-19, after the session; raw evidence files left unchanged)
- `mic_20261119T0805Zm/levels.json` field `volume_distance` contains "(cm assumed, unconfirmed)", text Claude passed
  to the runner. The user never stated the unit: the distance is "~20" with the unit UNKNOWN until the user clarifies
  it. The "cm" assumption is withdrawn; FINDING_F4 corrected accordingly.
- Step F setup (BT speaker, Windows volume 20 %) is a DEVIATION from the approved laptop speaker at 50 % / 40 cm.
- **Step G timing (erratum 2026-11-20, offline re-derivation; raw files unchanged):** the result-table text "phone receipt
  ~1 s" (marker G_result, written by Claude) is WRONG, and `smoke_20261119T0805Zg/smoke.json` `latency_ms` 54,471 is
  measured from the runner's cue (t0, printed ~50 s before the press), not from the press. From stored evidence:
  `#KEY,UP` 09:15:39.182 (serial.log) -> backend test alert created 09:15:40.866 (+1.7 s, alerts id 9) -> phone
  notification 09:15:43.411 host clock (+4.2 s; deliveries id 5: notified_at_client 09:15:40.355 minus client offset
  -3,056 ms; offset uncertainty = half the app's API round trip, not recorded). One BUTTON-triggered trial only - not
  crying-to-notification evidence (E2).
