# Finding O1 — 232 s upload gap after the Wi-Fi recovery (HW-06, after step H)

Status: **cause NOT confirmed.** Offline analysis of existing logs and code only (no board, no network probes).
Outcome of the event itself: no data lost, recovered without any action, H (F6) result unaffected.

## Timeline (UTC, 2026-11-19)
| time | source | event |
|---|---|---|
| 16:13:20 | runner cues | router Wi-Fi switched OFF (H) |
| 16:15:50 | runner cues | router Wi-Fi switched ON |
| 16:17:42 | laptop WLAN-AutoConfig 8001; NetworkProfile 10000 | **laptop** re-associated (its earlier attempt at 16:13:31 had failed); Windows created a new network profile "<home Wi-Fi> 2" (category Public) |
| 16:17:46 | serial `#NET,link=up`; backend log line 291 | board rejoined and uploads resumed — from a **new address 192.168.0.100** (port 55689). In HW-03, HW-04, HW-05 and earlier tonight the board always used .101 (backend logs, incl. HW-03's own Wi-Fi outage) |
| 16:17:46–16:18:13 | serial / backend | ~11 posts OK from .100 (https_ok 139→145) |
| 16:18:13–16 | laptop Firewall 2097/2099; NetworkProfile 4004 | Windows re-added the "Core Networking – Teredo (ICMPv6)" rules; a network-state change ("host name changed") — no change to the TCP 8443 rule |
| 16:18:18→33 | serial `#NET,link=down rc=-26624` | the post sent at ~16:18:18 got no response: TLS read time-out (−0x6800 = MBEDTLS_ERR_SSL_TIMEOUT, 15 s) |
| 16:18:33–16:22:19 | serial `#TEL ok=0`, `#NETSTAT last_err=-3003` | every attempt failed at **TCP connect** (`tcp_open`, 10 s, `net_https.c:132`): SYNs sent, no SYN-ACK received. Firmware link state stayed UP (state 6); no module disconnect event, `join_attempts` and `mod_resets` unchanged (26 / 12) |
| 16:22:24–25 | serial `#NET,link=up`, `handshakes=3` | the next connect succeeded at once; backlog delivered (seq 214–271), queue `evq=0`, `evq_drop_e=0`, `evq_drop_r=0` |

## Evidence that narrows the location
1. **Laptop, backend and router served other clients during the whole gap:** 49 phone requests (192.168.0.103 GET
   /status, ~5 s apart) were answered between the board's last post before the gap (backend log line 301) and its first
   post after it (line 351). The laptop's Wi-Fi logged no event between 16:17:42 and the end of the session.
2. **Firewall not involved:** the only firewall changes in the window were ICMPv6 Teredo rules (16:18:13); the TCP 8443
   allow rule covers the Public profile the new network got; the phone's TCP 8443 requests kept working.
3. **Board side:** frames sent per 10 s stayed 2–5 (consistent with SYN retransmissions); frames received fell from
   13–30 to **0–3** (occasional 7–11), so the board still received some frames (not a dead radio) but not the replies.
   `tcp_new()` exhaustion (MEMP_NUM_TCP_PCB 2) is ruled out: it fails at once, not after 10 s.
4. **Recovery timing:** lwIP 2.2.1 (`etharp.c:67-68,757-762`; `opt.h:655` ARP_MAXAGE 300 × 1 s, not overridden in
   `src/net/lwipopts.h`) sends an ARP re-request for a *used* stable entry once its age is ≥ 270 s (unicast; broadcast
   ≥ 285 s), i.e. on the first transmission after that age. The board resolved the laptop at rejoin (16:17:43–46). Its
   connect attempts were ~15 s apart: the attempt at ~16:22:09 (entry age ≈ 263–266 s, no re-request) failed; the
   attempt at ~16:22:24 (age ≈ 278–281 s, re-request sent with it) **succeeded immediately**. An ARP request from the
   board also refreshes the laptop's neighbour entry for the board's address (RFC 826). The firmware took no
   recovery action in that period.
5. **Address-conflict detection is off on the board:** `LWIP_DHCP_DOES_ACD_CHECK 0` (`src/net/lwipopts.h:23`).
6. Laptop neighbour cache now (read-only, board OFF): 192.168.0.100 → `92-00-DC-AD-B4-F9` (Stale). The board's RW007
   MAC is not logged by the product firmware, so this entry cannot be attributed to the board or to another device.

## Hypotheses (none confirmed)
- **H1 — duplicate address / misdirected replies (leading):** after the outage the board was given .100; if another
  device still used .100, the laptop's neighbour entry for .100 could switch to that device (e.g. when it sent an ARP),
  so the laptop's replies (response, then SYN-ACKs) went to the wrong station until the board's ARP refresh at ~270 s
  rewrote the laptop's entry. Fits: initial success, onset, the phone being unaffected, some broadcasts still received,
  and the recovery time. Not shown: that another device used .100 at that time.
- **H1b — stale or unusable neighbour entry on the laptop for .100** (without a second device), corrected by the
  board's ARP re-request. Same mechanism and timing as H1; needs an explanation of how the entry became wrong.
- **H2 — unicast delivery to the board stopped at the link layer** (access point or RW007 receive path) while
  association and some broadcast reception continued. Fits the low receive count; does **not** explain why recovery
  came exactly on the first attempt that carried the board's ARP re-request, so it is less likely.
- Not supported by the evidence: firewall, laptop Wi-Fi loss, backend down, TCP PCB exhaustion.

## Confirmation without touching the board
- In the router's client list: which MAC holds 192.168.0.100 while the board is OFF, and whether `92-00-DC-AD-B4-F9`
  is another household device (H1 supported) or appears only when the board is on (then it is the board's MAC).
- Next time the board is on for an approved session anyway: record the laptop's neighbour entry for the board's address
  at the start (read-only) to learn the board's MAC; compare.

## Recommendation
**No firmware change now.** There is no confirmed defect and no unmet requirement: R21/E5 ask for queueing during Wi-Fi
loss and reconnection — the board kept all events, rejoined (F6 PASS, 116 s), and this later gap ended by itself with
nothing lost. If H1 is confirmed, the justified change is to enable lwIP DHCP address-conflict detection
(`LWIP_DHCP_DOES_ACD_CHECK 1`, so a conflicting lease is declined) — a rebuild, new pin and its own approved upload.
A generic "rejoin after N failed connects" would be a new feature and is not recommended on this evidence.
