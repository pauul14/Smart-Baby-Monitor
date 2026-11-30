# HW-08 session 20261120T0708Z — candidate C3 feature-capture session (no evaluation claims)

Approval: `APPROVAL.md` (verbatim). Scope later reduced by the user (F = Codex 30-clip validation manifest + 10
silences, 29.7 cm only; second-distance captures G/H deferred), marker `F_scope_reduced`. Image: ONE upload of the
pinned `netfeat_c3` capture image, ELF `c0518509…`, BIN `250d29d5…` (`../prepared_HW-08.json`), sectors 0–5.
Buzzer muted throughout; phone monitoring OFF. **No evaluation claim is made from this session.** Onboard microphone M1
(PROVISIONAL; instructor acceptance pending; does not satisfy the external-microphone requirement).

| step | result | evidence |
|---|---|---|
| A/B | preflight probe `netmute-hw04` PASS (flash = HW-04 image) ≤ 20 min before upload; `ml/freeze.py --verify` FROZEN OK | `probe_preflight.txt` |
| C | ONE guarded upload (07:10:44Z), allowed for HW-08/netfeat_c3/c0518509; `#BOOT … reset=software, boot_id=1555674239`; `#ID … dump=1, buz=muted, model=cry-a021629081, thr=0.94`; `#FEATCFG,extractor=BMFEAT2` | `upload.log`, `serial.log` |
| D F5 | **PASS** (G criteria rev 3, `#ALM` trace): expiry 10.002 s after the 2nd press, count never > 1, environment alarm active | marker `D_F5_PASS` |
| E t30 | training capture at A4-measured 29.7 cm, 100 %: COMPLETE 110/0 clips, 898 windows. Captured before timed playback existed → post-hoc alignment salvage: 154/297 cry windows contained (39/40 cry clips; 1 inconsistent clip excluded), median start uncertainty 1.17 s; originals preserved | `ml/reports/capture_alignment_20261120T0708Zt30.json`, `ml/data/device/20261120T0708Zt30/` |
| F v30f | **reduced F** (user-authorised): `ml/manifest/playback_val_hw08f.csv` (sha prefix BDC3BEF0066B629F; 15 cry, 6 speech/3 speakers, 1 music, 8 household; val split only) + 10 silences = 40 trials, 07:52:30–07:58:11Z. COMPLETE 40/40, 0 rejected; S1–S4 PASS (Speakers (Realtek(R) Audio), 100 %, 30 cm "measured"); same boot_id. Timed playback + containment labels: 292 windows = 75 cry contained, 29 cry excluded (label −1), 188 non-cry; per-clip checkpoints 000–029 | `../capture_20261120T0708Zv30f/`, `ml/data/device/20261120T0708Zv30f/` |
| G/H | **DEFERRED** by the user (36.4 cm captures not run) | marker `F_scope_reduced` |
| K | `check_main_log` PASS (window period 1024 ms over 14,029 windows, 0 audio overruns, 0 I²C errors, stacks OK, no truncation); 0 `#FATAL`; 0 `#BUZ … muted=0`; speaker muted (verified); SW1 OFF (user, ≈12:57Z); backend stopped; no session tools running; COM3 gone | `check_main_log.json`, markers `K1_muted`, `K_check_main_log_PASS` |

## Deviations (preserved, not relabelled)
1. **Speaker left unmuted after F.** Output stayed unmuted at 100 % from 07:58Z (F end) until ≈11:10Z when noticed;
   no playback ran in that interval. Muted on request, verified. Marker `DEV_unmuted_after_F`.
2. **Unplanned board restart — §5 stop condition.** At 10:05:36.7Z the ST-LINK virtual COM port dropped and the board
   restarted at the same moment (old boot last line 10:05:36.528Z, uptime 10,481 s; new boot uptime 1.089 s at
   10:05:38.202Z; boot_id 1555674239 → 2642030732, same build). Its `#BOOT` line fell in the ~1 s disconnect and was
   not captured. Not operator-initiated: no upload, debugger, reset or key press; the user was asleep.
   **Cause: UNKNOWN** (the coincident USB link loss is consistent with a USB power interruption, but this is
   unconfirmed). It occurred ≈2 h after F; no capture was running and no captured data is affected. Per §5 the session
   ended there: the only step performed afterwards was shutdown K. Markers `DEV_unplanned_reboot`,
   `DEV_unplanned_reboot_cause`.
3. Serial capture reached its 14,400 s limit at 11:10:19Z and was not restarted (K needed no further log).

## Limits of the captured data (for the offline candidate work)
One room, one laptop speaker, one distance (29.7 cm), 100 % volume, onboard microphone; licensed prerecorded audio,
never an infant. Validation capture is small: 15 cry clips (75 contained windows), 6 speech clips from 3 speakers,
1 music clip, 8 household clips, 10 silence episodes. t30 cry labels rest on bounded (not measured) playback starts.
No test-split clip was played; the final evaluation playlist is untouched.
