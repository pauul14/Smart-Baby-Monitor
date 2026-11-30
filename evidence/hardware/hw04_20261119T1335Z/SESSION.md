# HW-04 session 20261119T1335Z (revision 2, microphone first)

**Result: E FAIL (M3 only) -> remaining tests deferred, shutdown K done.** Approval: `APPROVAL.md` (verbatim).
Board now holds the HW-04 image (netmute ELF `63b2be0321d4d026c7eeae88dc91efac89602a2acf94d31f73e0d5469f72909c`).

| step | result | evidence |
|---|---|---|
| A | PASS: USB-DBG in with SW1 OFF (0 ST-LINK devices), laptop on mains (BatteryStatus 2), speaker muted, phone monitoring OFF (user), SW1 ON once | user replies |
| B | PASS: FROZEN OK; ELF/BIN = pin; one ST-LINK (COM3); laptop IP 192.168.0.104; backend up :8443; probe `netmute-hw03` 8/8 PASS 13:38:31Z (flash = HW-03 image byte for byte); capture started 13:38:40Z | `probe_preflight.txt`, `../probe_20261119T133831Z/`, `backend.log` |
| C | PASS: guard allowed (HW-04, netmute, ELF 63b2be03…); ONE upload, Verified OK, 2 inherent resets; one `#BOOT reset=software`; `#ID ver=0.2.0 build=Nov 19 2026 19:52:46 model=cry-a021629081 thr=0.94 feat=BMFEAT1 net=1 buz=muted`; `#AUDIO codec_ack=1 codec_cfg=1 i2s=1 bad_reg=0xff`; `#AUDLVL` present; `#NETSTAT … mod_resets=0,rejoin_nojoin=0`; `#HEALTH audio_overruns=0 audio_dma_err=0` | `upload.log`, `serial.log` |
| E | **FAIL: M3**; M1, M2, M4–M10 PASS | `../mic_20261119T1335Zm/` (levels.json, raw_windows.json, cues.jsonl, INCOMPLETE.json) |
| D, G, F, H | DEFERRED (E not all PASS) | — |
| N, I | EXCLUDED by the approval | — |
| K | done: `check_main_log` exit 0; speaker muted (user); SW1 OFF (user, 13:47:24Z, capture logged `# disconnected`); capture ended `reason=port-absent-at-end`, 1,761 lines; backend stopped; no capture/backend/OpenOCD process | `checks.json`, `check_main_log.txt` |

## Step E measurements (classifier input = left slot, `in_*` = `l_*` in every window)
| phase | windows valid | `#WIN` level median (max) | in_ac median (max) | r_ac median | in_dc | clipped |
|---|---|---|---|---|---|---|
| quiet 20 s | 19/19 | −13.13 (−13.07) | 76.45 (79.23) | 2.51 | −2.6 | 0 |
| tone 15 s | 14/14 | −11.60 (−11.54) | 162.87 (166.76) | 2.52 | −2.45 | 0 |
| quiet2 10 s | 9/9 | −13.20 (−13.08) | 73.85 (83.71) | 2.52 | −2.6 | 0 |
| claps 10 s | 9/9 | −13.04 (−12.90) | 545.62 (1026.06) | 2.49 | −2.7 | 2 (0.0014 %) |

Derived: tone/quiet in_ac ×2.13 (+6.57 dB), level +1.53 nats; clap max/quiet in_ac ×13.42 (+22.56 dB), clap level max
+0.23 nats; right slot tone +0.03 dB, claps +0.17 dB; audio_overruns 0→0, audio_dma_err 0→0.
P(cry) max per phase 0.321 / 0.383 / 0.211 / 0.001 — **not detection evidence**.

| check | result |
|---|---|
| M1 quiet measured | PASS |
| M2 tone `#WIN` level ≥ +1.38 nats | PASS (+1.53) |
| **M3 clap `#WIN` level ≥ +1.38 nats** | **FAIL (+0.23)** |
| M4 ≥ 95 % valid | PASS |
| M5 no capture errors | PASS |
| M6 input tone ×2 | PASS (×2.13) |
| M7 input claps ×2 | PASS (×13.4) |
| M8 input = left slot | PASS |
| M9 not stuck | PASS |
| M10 not saturated | PASS |

## Interpretation (offline reasoning; not hardware-verified beyond the numbers above)
- The capture now responds on the LEFT slot (onboard mic); the RIGHT slot (headset input) stays flat in every phase,
  consistent with the F4 diagnosis (HW-01..03 read the wrong slot). No capture errors, no stuck or saturated samples.
- M3 most likely fails by criterion design, not capture: `#WIN level` = frozen feature `out[64]`
  (`src/audio/features.c:202-203`) = mean over the window's frames of a log energy. A few loud clap frames in a window
  of many frames move a mean of logs very little (+0.23 nats observed) while the linear RMS rose 22.6 dB (M7).
  The tone (continuous) moved both consistently (+1.53 nats vs ln(2.13²) = 1.51). This is an explanation, not a pass:
  **E is recorded as FAIL** and the criterion is not changed after the fact.
- Cry detection is NOT verified (acoustic evaluation not run).

## Deviations
1. **Volume:** the tone played at **100 %** laptop volume (user statement after E), not the approved 50 %; the
   `cues.jsonl` answer is "100%". The distance was not entered at the prompt; the approval states 40 cm, the actual
   distance during E was not separately confirmed. Contributing cause: Claude's instruction to type `50 %, 40 cm`
   was easy to misread.
2. `mic_response.py` was run in the user's own terminal (it waits for Enter at the quiet and clap cues; Claude's
   shell cannot time the claps). It only reads the capture log and plays the tone.

## Not done / pending
D (dark LCD photo, keys F3), G (F5), F (F1 backend outage), H (F6 Wi-Fi) — deferred, need a new approval.
No further upload is needed for them (the HW-04 image is on the board). Acoustic evaluation: needs E PASS, the
instructor's microphone decision and its own approval.

## Follow-up (offline, after the session; this result is unchanged: E = FAIL)
M3 validated offline with the unchanged extractor (`tests/host/test_m3_feature_level.c`): brief claps barely move
the averaged log energy (single clap at +22.6 dB RMS -> +0.30 nats). A no-upload retest with criteria MR2 declared
in advance is prepared in `docs/hardware/hw05_mic_retest.md`. `mic_response.py --criteria MR1` reproduces this
session's FAIL exactly (`tests/tools/test_mic_response.py`).
