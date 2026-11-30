# HW-06 session 20261119T1559Z — G (F5) and H (F6) on the installed HW-04 image, revision 2

Approval: `APPROVAL.md` (verbatim; allowance recorded as empirically derived, telemetry-sampling limitation kept).
No upload, rebuild, reset/halt, codec change, playback or acoustic/cry evaluation. Buzzer muted throughout.
Power: SW1 ON once (A, ~16:00:50Z), OFF once (K, 16:30:31Z).

| step | result | evidence |
|---|---|---|
| A | PASS: USB-DBG with SW1 OFF (0 ST-LINK); mains + router stable, phone monitoring OFF, speaker muted (user + Windows readout) | user replies |
| B | PASS: probe `netmute-hw04` 8/8 (flash = HW-04 image byte for byte); `#ID` build 19:52:46, model, thr 0.94, net=1, buz=muted (boot_id 4131895461); audio counters 62.5/s, 0 capture errors, live `#AUDLVL`. Boot-only lines unavailable, as declared in the package | `probe_preflight.txt`, `../probe_20261119T160104Z/` |
| G | **NOT EVALUABLE** (G0 precondition failed; no key press requested): `rh_high` started 16:01:52 (87.15 %; room 86.7–87.3 %), state `alert` for the whole 30 s. **F5 remains unverified on hardware**; revision-2 criteria unused, original 15 s result therefore not available | `../stuck_20261119T1559Zg/` |
| H | **PASS R1–R7** (F6): router Wi-Fi OFF 16:13:20, ON 16:15:50; outage detected in 10.1 s; local UP → `test_alarm` (seq 156), DOWN → `local_ack`; `#NET,link=up` 16:17:46 = **116.3 s** after the router was back (limit 240 s; HW-03: no rejoin); outage event delivered; laptop IP unchanged. During the outage `mod_resets=12`, `join_attempts=26` (F6 policy: module resets while the router is off, expected) | `../resilience_wifi_20261119T1559Zw/` |
| O1 (after H) | **Observation, not a stop:** 16:18:33 TLS read time-out (rc −26624 = −0x6800), then every post failed at TCP connect (−3003) for **232 s** while the firmware's link state stayed UP (no module disconnect event, so the F6 rejoin policy was not triggered); **recovered by itself 16:22:25** (new handshake). No data lost: queue drained to `evq=0`, `evq_drop_e=0`, `evq_drop_r=0`. Cause unknown (possibly the router still settling after its restart — unverified) | `serial.log`, markers `POST_H_UPLOAD_FAIL`, `POST_H_RECOVERED` |
| K | done: check_main_log runtime checks all PASS (boot-only unavailable as declared); SW1 OFF; capture ended (6,014 lines, 1 disconnect = power-off); backend stopped; no tools running | `checks.json`, `check_main_log.txt` |

## Open after HW-06
- F5 (G): unverified on hardware — needs a room below the rh_high threshold at power-on (< 85 %; alarm clears < 82 %).
  The revision-2 rule and tool are ready; nothing else needs repeating.
- O1: a post-recovery upload outage the F6 policy does not cover (link reported UP, TCP connect failing). Offline
  investigation candidate: treat N consecutive TCP-connect failures like a link loss (rejoin). Firmware change and
  any test need separate approval. *(Superseded by the O1 offline analysis below: that change is NOT recommended.)*
- Cry detection NOT verified (acoustic/cry evaluation pending, gated by the instructor's microphone decision).

## O1 offline analysis (2026-11-20)
`FINDING_O1_upload_gap_after_wifi_recovery.md`: cause not confirmed; laptop/backend/router served the phone throughout
(49 requests answered); board got a new address .100 after the router restart; recovery came on the first connect
attempt carrying lwIP's ARP re-request (~270 s after rejoin). Leading hypothesis: misdirected replies via the laptop's
neighbour entry for .100. No firmware change recommended unless confirmed (router client list, test T5).
