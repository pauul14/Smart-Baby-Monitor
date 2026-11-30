# HW-04 — ONE integrated correction image, MICROPHONE FIRST (dark LCD, F1–F6)

**Status: EXECUTED 2026-11-19 (session `hw04_20261119T1335Z`): A, B, C PASS; ONE upload, image 63b2be03 now on the board; step E FAIL (M3 only; M1, M2, M4-M10 PASS); D, G, F, H DEFERRED; N, I excluded; shutdown K done. Results: `evidence/hardware/hw04_20261119T1335Z/SESSION.md`.** Text below = the approved plan (formerly "PREPARED, NOT APPROVED, NOT EXECUTED"). Nothing has been uploaded; the
board still holds the HW-03 image (netmute ELF `7542b19e…`). One image carries the dark LCD and every fix (user
decision 2026-11-19: no cosmetic-only upload followed by a bug-fix upload). Revision 2 supersedes the revision-1
image `372b4e47…` (never uploaded): the microphone path was re-reviewed and changed (§0, F4).

## 0. What changed since HW-03 (all offline; none of it is hardware-verified yet)
| item | change | where | offline check |
|---|---|---|---|
| **F4 flat microphone** | model input = **the LEFT I2S slot only, copied unchanged** (onboard mic, LINPUT1), exactly as the frozen feature contract states (`features.h`: "device: ES8388 ADC left channel"); HW-01..03 read the right slot (= headset input). New `#AUDLVL` per window: `in_*` = statistics of the exact buffer passed to the feature extractor, `l_*`/`r_*` = raw slots; each with DC, AC RMS, min, max, clipped samples | `src/drivers/audio_in.c/.h`, `src/app/task_audio.c`, `task_monitor.c`, `src/core/logic_ext.c` | `test_f4_mic_path` (exact copy, tone L/R, DC offset, clipping, stuck, empty) |
| Dark LCD (user requirement) | 13 `UI_*` RGB565 constants = Android dark charcoal/mint; colour only | `src/app/task_ui.c`, `docs/hardware/lcd_dark_palette.md` | contrast table (min 5.74:1), host preview |
| F1 event lost after outage | events packed before readings; confirm exactly the seqs written | `src/core/json.c`, `logic_ext.c`, `src/app/task_net.c` | `test_f1_upload_confirm` |
| F2 LED colour naming | `LED_BLUE` → `LED_YELLOW` (PF11, net GPIO_LED_B); docs corrected | `board_io.h`, `bsp.h`, `fault.c`, `task_ui.c` | build |
| F3 double key presses | EXTI on both edges + release-aware debounce (50 ms released) | `board_io.c`, `app_main.c`, `logic_ext.c` | `test_f3_key_debounce` |
| F5 test alarm latches | TEST alarm is one re-triggerable condition | `logic_ext.c`, `task_monitor.c` | `test_f5_test_alarm_single` |
| F6 no Wi-Fi rejoin | use a CONNECT already reported; hard-reset RW007 after 2 failed joins; `#NETSTAT mod_resets, rejoin_nojoin` | `src/net/net_port.c`, `logic_ext.c`, `task_health.c` | `test_f6_rejoin_policy` (policy only) |
| tools | `serial_capture.py`: append + disconnect/reconnect markers; `mic_response.py`: M1–M10 analysis incl. capture errors, classifier input, slots, stuck, clipping; HW-04 guard batch + `netmute-hw03` probe profile | `tools/` | tool tests |
| **unchanged** | cry features, model `cry-a021629081`, threshold 0.94, confirmation logic, buzzer-mute behaviour, controls, sensing, backend protocol | `ml/freeze.py --verify` = **FROZEN OK** | — |

### Microphone path review (revision 2)
- **Routing:** ES8388 ADCCONTROL2 = 0x10 (vendor "use onboard microphone"): left ADC = LINPUT1 = capsule `MIC_P`,
  right ADC = RINPUT2 = headset `VMIC_P` (schematic sheet 9, traced from the PDF drawing). Codec registers unchanged.
- **Slot order:** `HAL_I2SEx_TransmitReceive_DMA` enables I2S3ext before the master (RM0090 full-duplex rule), so the
  receiver is in step from the first frame; Philips framing sends left (WS low) first; ES8388 DATSEL = 00, ADCLRP = 0.
  Expected: even DMA halfwords = left. **Not hardware-verified** → step E reports both slots.
- **No mixing:** revision 1 summed L + R; withdrawn — it deviates from the frozen contract, adds the headset input's
  noise and could hide which input carries sound. No polarity/cancellation question remains (one slot, unchanged).
- **Scaling/clipping:** signed 16-bit PCM, unchanged copy; the frozen extractor scales by 1/32768. PGA +24 dB
  unchanged; clipping is measured (`in_clip`), not assumed.
- **Diagnostics = classifier input:** `in_*` is computed in the audio task on the same `mono[]` buffer that
  `bm_feat_push()` reads, over the halves of the same model window; `#WIN` and `#AUDLVL` are printed together.
- **Limits:** a PASS in step E shows capture and acoustic response only. It does **not** verify cry detection
  (needs the formal acoustic evaluation, not in HW-04) and does not settle the instructor's microphone decision.

## 1. Image and limits
| | |
|---|---|
| env | **`netmute`** = product `env:net` (frozen model, RW007/lwIP/Mbed TLS HTTPS uplink, no feature dump) + buzzer **boots MUTED** (unchanged: LEFT+DOWN toggles, `#BUZ`/`#BUZMUTE` logged, power cycle = muted) |
| ELF SHA-256 | **`63b2be0321d4d026c7eeae88dc91efac89602a2acf94d31f73e0d5469f72909c`** (revision 2; supersedes `372b4e47…`, never uploaded) |
| BIN SHA-256 | `9af524a4a9dc1bd6e05c16907c8b2a0b8d87d9746d06d4fa45759924ab58e0a7` (172,460 B) |
| sector map | load 0x08000000–0x0802A1AB → **sectors 0–5** (0–3: 16 KiB each, 4: 64 KiB, 5: 128 KiB); erase span 0x08000000–0x0803FFFF (same span as HW-03). Untouched: sectors 6–11, option bytes, OTP, backup registers, RTC, W25Q64 and RW007 firmware |
| pin | `evidence/hardware/prepared_HW-04.json` (2026-11-19 11:53:32 UTC); local copy `evidence/hardware/images/prepared_netmute_63b2be0321d4.elf/.bin` (git-ignored: contains Wi-Fi credentials + device token; never published) |
| guard | `BM_APPROVED_BATCH=HW-04` (env `netmute` only), preflight profile **`netmute-hw03`** ≤ 20 min (flash = HW-03 image byte for byte + sector-6 sample), **G3 ELF = pinned hash** |
| image content (offline) | `#AUDLVL … in_dc …` format, `mod_resets`, model `cry-a021629081`, mute key hint present; no synthetic-credential or "not provisioned" marker |
| offline evidence | `evidence/offline/offline_checks_20261119T115314Z.json`: ALL PASS — host C 16,619 checks, backend 13, tools 82, net/TLS 6, ML 8, cppcheck 0, 10 envs 0 project warnings, TLS self-test; `ml/freeze.py --verify` FROZEN OK |
| limits | **1 upload (2 inherent resets) by Claude; 0 other Claude resets/halts**; power by YOU: **ON once (A), OFF once (K)**. No retry or extra upload. Buzzer never unmuted |
| fallback | HW-03 image `prepared_netmute_7542b19ee56f.*` (pin `prepared_HW-03.json`); restoring it needs its own approval |
| do not rebuild | any `pio run -e netmute` changes the hash (`__DATE__`/`__TIME__`) → G3 refuses; re-run offline checks with `run_offline_checks.py --skip-build` |

## 2. Sequence — microphone first, then a GATE
| # | who | step | pass / evidence |
|---|---|---|---|
| A | YOU | USB-DBG connected with SW1 OFF (no ST-LINK expected), then SW1 **ON** once; the HW-03 image boots (buzzer muted). Laptop speaker **muted**, laptop on mains, phone monitoring **OFF** | "ready" |
| B | AUTO | `ml/freeze.py --verify` (FROZEN OK); ELF = pin; one ST-LINK; laptop IP 192.168.0.104; backend started; `probe_readonly.py --expect netmute-hw03` (flash = HW-03 image byte for byte); start ONE serial capture (`--stop-file`, new append/reconnect tool) | probe PASS 8/8 |
| C | AUTO | ONE upload of the pinned image (2 inherent resets). Boot identity: `#ID … ver=0.2.0, model=cry-a021629081, thr=0.94, net=1, buz=muted` with the new build stamp; `#AUDIO codec_ack=1, codec_cfg=1, i2s=1, bad_reg=0xff`; `#AUDLVL` lines present; wait ≥ 60 s until at least one `#HEALTH` line is logged (capture-error baseline) | Verified OK + identity |
| **E** | YOU + AUTO | **Microphone verification (F4), immediately after C:** room quiet; you unmute the laptop speaker at the approved volume/distance; `mic_response.py` — quiet 20 s, 1 kHz tone 15 s (played by the laptop), quiet 10 s, your 3–5 claps ~30 cm from the board in 10 s; you mute the speaker again | **M1–M10 all PASS** (below) |
| **GATE** | AUTO → YOU | Claude reports the measurements (per phase: classifier-input AC RMS and dB ratios, left/right slot levels, `#WIN` level, DC, clipping, capture-error deltas, P(cry) max labelled "not detection evidence") and **waits**. **E FAIL → no further tests: go to K**, evidence kept, diagnosis continues offline. **E PASS → continue only after you say "continue"** | your word |
| D | YOU | dark LCD + keys (F3): photo of page 1 (NORMAL, dark); RIGHT 3× slowly, then LEFT 1×; "done" | photo; exactly 3 `#KEY,RIGHT` + 1 `#KEY,LEFT` |
| G | YOU | stuck alert (F5): UP, ~3 s later UP again, no other key; photo of the ALERT screen; wait ≥ 15 s | one TEST condition; NORMAL + backend status `normal` within 15 s of the 2nd press |
| F | AUTO + YOU | backend outage (F1): server stopped 120 s; you press UP once, then DOWN once, during the outage; restart | R1–R6 PASS (R6: the outage test-alarm event reaches the backend) |
| N | YOU + AUTO | **OPTIONAL (approval text decides):** ten button→phone trials, phone monitoring ON, `button_notification_smoke.py --trials 10`; monitoring OFF afterwards. Supplementary delivery-latency evidence labelled BUTTON-triggered; it does **not** replace the required crying-trial evidence (E2) | smoke.json COMPLETE 10/10 |
| H | YOU (own terminal) | Wi-Fi outage (F6): `resilience_runner.py --scenario wifi` (router Wi-Fi OFF 150 s, ON) | R1–R7 PASS (R5: `#NET,link=up` within 240 s after the router is back) |
| K | AUTO, then YOU | shutdown (§4) | — |

Not repeated (passed in HW-03, untouched by this image): sensor responses, buzzer test, phone smoke (G of HW-03),
restart test. **Not in HW-04:** the acoustic evaluation E1/E2 (65–70 min) — it needs E PASS **and** the instructor's
approval of the onboard microphone recorded, then its own approval; required counts/durations stay unchanged.
Durations: A–C ≈ 10 min, E ≈ 3 min, gate report ≈ 5 min; after the gate D/G/F/H ≈ 30–40 min (+ 12–15 min with N).
Power: you switch **ON once (A) and OFF once (K)**; no restart step.

### Step E criteria (`tools/hw/mic_response.py`; 6 dB = ×2 RMS = +1.38 nats energy)
| check | rule |
|---|---|
| M1 | quiet phase measured: ≥ 10 valid windows with `#AUDLVL` |
| M2 | tone: median `#WIN` level ≥ quiet median + 1.38 nats |
| M3 | claps: max `#WIN` level ≥ quiet median + 1.38 nats |
| M4 | ≥ 95 % valid windows in every phase |
| M5 | no capture errors: `audio_overruns` and `audio_dma_err` unchanged from the last `#HEALTH` before to the first after |
| M6 | classifier input: median `in_ac`(tone) ≥ 2 × median `in_ac`(quiet) |
| M7 | classifier input: max `in_ac`(claps) ≥ 2 × median `in_ac`(quiet) |
| M8 | classifier input equals the left slot in every window (`in_*` = `l_*`) |
| M9 | not stuck: `in_max` > `in_min` in every window |
| M10 | not saturated: clipped samples ≤ 0.1 % in quiet/tone/quiet2, ≤ 1 % in the clap phase |

Informational: right-slot ratios (sound on `r` with a flat `l` = slot-order problem → diagnosis), dB values, DC offsets.

## 3. Stop conditions (any → stop, record, no retry)
Preflight failure; any upload-guard refusal (G1 batch/env, G2 preflight, G3 pin); image would reach a sector outside
§1; laptop IP ≠ 192.168.0.104; identity mismatch (model, threshold, `buz=muted`, codec/I2S not OK); `#FATAL`; any
reboot other than the two upload resets; `#BUZ … muted=0` at any time (the buzzer is never unmuted in HW-04);
**step E not all PASS → remaining tests deferred, go to K**; TLS verification failure (never bypassed); Wi-Fi: no
`#NET,link=up` within 240 s after the router is back (replaces HW-03's "> 3 failed joins": with the F6 fix, failed
joins and module resets WHILE the router is off are expected); heat or smell; you say stop.
Failed runs write INCOMPLETE.json with reasons; all evidence is kept. Any extra upload, reset, halt or peripheral
experiment (e.g. changing codec registers, gain or input selection on the board) needs a new approval.

## 4. Shutdown (K) — the same after a PASS, a FAIL or a stop
1. AUTO: `check_main_log.py` on the session log; note any open runner as INCOMPLETE.
2. YOU: laptop speaker muted; phone monitoring OFF (if N switched it on).
3. YOU: switch SW1 **OFF** (the capture records `# disconnected`; the log is kept).
4. AUTO: create `STOP_CAPTURE`; stop the backend; confirm no capture/runner/OpenOCD process remains.
5. AUTO: record results in `evidence/hardware/hw04_<S>/SESSION.md`, the findings and RESUME.md.
No debugger halt or reset is used for shutdown.

## 5. Exact commands (project root, PowerShell; `<S>` = session stamp; folder `evidence\hardware\hw04_<S>\`)
```powershell
$py = ".\.venv\Scripts\python.exe"; $d = "evidence\hardware\hw04_<S>"; $log = "$d\serial.log"
& $py ml\freeze.py --verify
& $py tools\hw\probe_readonly.py --expect netmute-hw03
& $py tools\hw\serial_capture.py --auto --seconds 10800 --stop-file $d\STOP_CAPTURE --out $log
& $py backend\run_server.py --config backend\config.local.toml
# the pinned ELF/BIN are in .pio/build/netmute/ (hash checked); NO build, NO auto-clean:
$env:BM_APPROVED_BATCH = "HW-04"; & "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -e netmute -t nobuild -t upload --disable-auto-clean
& $py tools\hw\mark.py $d <label> "<your words>"
& $py tools\hw\mic_response.py --session <S>m --log $log
# only after the gate (E PASS + your "continue"):
& $py tools\hw\resilience_runner.py --scenario backend --session <S>b --log $log --server-ip 192.168.0.104 --outage-s 120
& $py tools\hw\button_notification_smoke.py --session <S>n --log $log --trials 10      # only if N is approved
& $py tools\hw\resilience_runner.py --scenario wifi --session <S>w --log $log --server-ip 192.168.0.104 --outage-s 150
# shutdown:
& $py tools\hw\check_main_log.py $log --json $d\checks.json
New-Item $d\STOP_CAPTURE
```

## 6. Approval text (copy / edit; fill the blanks yourself)
> I approve HW-04 revision 2 (`docs/hardware/hw04_correction_batch.md`) exactly as documented: one upload of the
> pinned `netmute` image (ELF 63b2be03…) to sectors 0–5 with its 2 inherent resets; steps A, B, C, then
> microphone verification E with the laptop speaker unmuted only in E at volume ___ % and distance ___ (unit: ___);
> then the gate: on any E failure go straight to shutdown K; on E PASS continue with D, G, F, H (optional N
> INCLUDED / EXCLUDED — strike one) only after I say "continue"; step I excluded; the buzzer stays muted throughout.
> Stop on any §3 condition. No retry, extra upload, reset, halt or peripheral experiment.
