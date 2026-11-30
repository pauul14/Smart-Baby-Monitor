# Finding F6 (HW-03 step H INCOMPLETE): the board does not rejoin Wi-Fi after the access point returns

- Router Wi-Fi OFF ~09:22:50Z (cue), board `#NET,link=down` 09:23:12Z; router ON cue answered 09:25:47Z.
- R1 R2 R3 R4 R7 PASS; R5 FAIL (no `#NET,link=up` within 240 s), R6 FAIL (consequence).
- After the router returned the laptop and phone rejoined (laptop kept 192.168.0.104), but the board stayed in
  `#NETSTAT state=3` (NET_LINK_LOST) with join_attempts 20 -> 33 (09:25:43 -> 09:31:58Z), every join failing;
  uploads keep failing (`#TEL ... ok=0`, backlog seq 871..924 incl. the outage test alarms).
- §3 stop condition "> 3 failed Wi-Fi joins" met -> step H stopped and recorded, no retry.
- Local monitoring unaffected (R3, R4 PASS).
- Likely area (to diagnose OFFLINE): RW007 rejoin path after link loss in `src/net/net_port.c` / `rw007.c` (e.g. the
  module needs a disconnect/reset before a new JOIN, or a stale state blocks association), possibly interacting with the
  router's restart timing. Planned step J power cycle will show whether a cold start joins normally.

---
## Offline diagnosis and fix (2026-11-19, after the session; NOT hardware-verified until HW-04)
- Evidence re-read: after the AP returned (~09:26Z) the board's received-frame counter kept rising (rx 2820 -> 2937)
  while every JOIN "failed" -> the RW007 most likely re-associated by itself. `net_bringup()` cleared the pending
  event before each JOIN, so a CONNECT that had already arrived was discarded and the new JOIN never completed.
  Step J (cold start) joined at the first attempt.
- Fix (`src/net/net_port.c` + `bm_rejoin_action()` in `src/core/logic_ext.c`): a CONNECT seen since the link loss
  brings the link up (DHCP) without a new JOIN; after 2 consecutive failed JOINs the RW007 is hard-reset and
  re-initialised (the cold-start path). `#NETSTAT` gains `mod_resets` and `rejoin_nojoin`.
- Regression test: `test_f6_rejoin_policy` (policy only; RW007 behaviour itself is hardware-only).
- Hardware retest: HW-04 step H (router OFF 150 s / ON; R5 rejoin within 240 s).
