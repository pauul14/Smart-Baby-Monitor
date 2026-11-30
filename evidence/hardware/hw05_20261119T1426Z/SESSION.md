# HW-05 session 20261119T1426Z — no-upload microphone retest + D/G/F/H

Approval: `APPROVAL.md`. Image: HW-04 netmute 63b2be03 (no upload, no reset, no halt, no codec change). Buzzer muted
throughout. Power: SW1 ON once (A), OFF once (K, 15:12:49Z). Ended by a §4 stop (mains power outage, laptop IP changed).

| step | result | evidence |
|---|---|---|
| A | PASS (USB-DBG with SW1 OFF: 0 ST-LINK; mains; speaker muted; phone monitoring OFF and no BT/headphones per user) | user replies |
| B | PASS with an APPROVED DEVIATION: boot-only `#AUDIO` line UNAVAILABLE (capture attached ~17 s after power-on). Probe `netmute-hw04` 8/8 PASS (flash = HW-04 image byte for byte); `#ID` build 19:52:46, model, thr 0.94, buz=muted | `DEVIATION_B_audio_line.md`, `../probe_20261119T142921Z/` |
| R | Tool: all 15 MR2 checks PASS. **Not a clean pass of the original protocol: S3 (measured distance) UNVERIFIED**, actual distance unknown (operator estimate ~40 cm). Acoustic response and capture integrity recorded separately (below) | `GATE_REPORT.md`, `../mic_20261119T1426Zm/` |
| D | **PASS**: dark charcoal/mint palette on the panel (photo; screen state ALERT because of rh_high); exactly 3 `#KEY,RIGHT` + 1 `#KEY,LEFT` (F3 fix shown on hardware) | `D_photo_page1.png`, `serial.log` |
| G | **NOT EVALUABLE / DEFERRED** (user decision): rh_high active (85 % on / 82 % off; room 83–85 %), so the state stays `alert` whatever the TEST condition does. **F5 unverified on hardware.** Criteria unchanged | `G_humidity_reads.log`, `G_alarm_events.log` |
| F | **PASS R1–R6** (R6: the outage-time test_alarm reached the backend; failed in HW-03 → F1 fix shown on hardware). Outage ~7.1 min instead of 120 s (operator round trips); evq_drop_e = 0, evq_drop_r = 41 (readings dropped first, by design) | `../resilience_backend_20261119T1426Zb/`, `F_runner_stdout.txt` |
| H | **NOT RUN / DEFERRED**: mains power outage at ~15:11Z; router down; laptop on battery and on a phone hotspot (172.20.10.3 ≠ 192.168.0.104 = §4 stop). F6 unverified on hardware | markers `MAINS_POWER_OUTAGE`, `STOP_IP`; `serial_snapshot_20261119T151139Z.log` |
| K | done: check_main_log runtime checks all PASS; boot-only items unavailable (banner not captured, same cause as B), not failures; speaker muted; SW1 OFF; capture ended (8,856 lines, 1 disconnect = power-off); backend stopped; no tools running | `checks.json`, `check_main_log.txt` |

## R measurements (classifier input = left slot)
Demonstrated acoustic response (independent of S3): tone (0.9 FS, 100 %) in_ac 1647 vs quiet 76 = ×21.7 (+26.7 dB),
`#WIN level` +6.18 nats; claps 7/8 windows ≥ 2× quiet, max ×7.8 (+17.9 dB); right slot flat (+0.05 / +0.21 dB);
D1 (old M3 quantity) +0.84 nats — diagnostic only.
Capture integrity (independent of S3): overruns 0 → 0, DMA errors 0 → 0, 51/51 windows paired, 0 stuck, 0 clipped,
in = left slot in every window. Setup S1/S2/S4 verified by Windows readouts. P(cry) maxima not detection evidence.
**Cry detection NOT verified** (acoustic/cry evaluation not run).
Observation: during the power outage the quiet in_ac fell from ~76 to ~16 → the earlier quiet floor was mostly room
equipment noise (fan/air-conditioner), not microphone self-noise.

## Plan to verify F5 later (G only; nothing that already passed is repeated)
- Precondition checked before asking for power: none of the room alarms would be active — humidity < 82 % (rh_high
  off) and temperature/light inside their limits; the board must show NORMAL on page 1 before G starts.
- Session: power-on → read-only identity (#ID build 19:52:46 + probe `netmute-hw04`, no upload) → wait until
  `state=normal` is seen in telemetry for ≥ 30 s → G exactly as documented (UP, ~3 s, UP; photo; ≥ 15 s; NORMAL +
  backend `normal` within 15 s of the 2nd press) → K. About 15 min. H (F6) can share the same session if the router
  and mains are stable. Not repeated: R, D, F (passed here), and the HW-03 passes.
- If humidity cannot be brought below 82 %, G stays not evaluable; the criteria are not changed.
