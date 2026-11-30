# HW-05 — microphone retest on the INSTALLED HW-04 image (NO upload), then D/G/F/H

**Status: PREPARED, NOT APPROVED, NOT EXECUTED.** No rebuild, no upload, no debugger reset or halt, no codec/gain/input
experiment. The board already holds the HW-04 image (netmute ELF `63b2be0321d4…`, BIN `9af524a4…`), installed and
identified in HW-04 (`evidence/hardware/hw04_20261119T1335Z/`). **HW-04's step E result stays FAIL (M3)**; this
retest does not change it.

## 1. Offline validation (done; synthetic or recorded data only, no hardware claim)
### 1.1 M3 with the unchanged feature extractor
`tests/host/test_m3_feature_level.c` runs the frozen `src/audio/features.c` (BMFEAT1) through the firmware's exact
path (256-sample chunks → `in_*` statistics → `bm_feat_push`). Output: `evidence/offline/m3_validation_20261119.md`
(93 checks, 0 failed).

| case (quiet floor = noise, AC RMS 76.45) | in_ac vs quiet | `#WIN level` change |
|---|---|---|
| sustained 1 kHz tone, ×2 RMS | ×1.99 (+6.0 dB) | **+1.39 nats** (= the 6 dB rule) |
| sustained tone at HW-04's measured level | ×2.13 (+6.6 dB) | +1.52 (hardware: **+1.53**) |
| 1 clap per window, 5–40 ms decay, at HW-04's clap level | ×13.1–13.8 (+22.3–22.8 dB) | **+0.30 to +0.92** |
| 3–5 claps per window, same level | ×13.3–13.4 | +0.73 to +3.19 (depends on clap length/count) |
| 1 clap per window at ×2 RMS | ×1.97–2.06 | +0.12 to +0.29 |

The harness reproduces the hardware quiet level (−13.105 vs −13.13) and the tone response (+1.52 vs +1.53), so it
uses the same scale and framing. **Finding:** `#WIN level` is the mean of 64 per-frame log energies
(`features.c:239`, `:203`). A sustained sound moves it as expected; brief claps barely move it even at +22 dB RMS.
MR1-M3 therefore cannot test a transient response. HW-04's clap level (+0.23 nats at ×13.4 RMS) matches the
single-short-clap case.

### 1.2 Window pairing and phase alignment (recorded HW-04 data)
- All 51 `#WIN` lines pair with an `#AUDLVL` line with the same device time `t`. Windows are 1,024 ms apart, and
  `n = 16384` in every window except the first after boot (16,640, explained by the extractor's first frame).
- Each window was matched against the cue times in the capture log. Every window used lies inside its phase.
  Windows straddling a phase change were excluded (232504 during tone generation, 247863 at the tone's end,
  267318 at the clap Enter). The first tone window was slightly partial (in_ac 154 vs median 163), which doesn't
  change the median.
- 8 of 9 clap windows contain clap peaks (in_max 9,208–32,767), yet `level` stayed between −13.27 and −12.90. So the
  claps were captured; the averaged log energy just didn't register them.
- Latent weakness fixed: the old window filter accepted windows ending up to 0.5 s after a phase. The tool now counts
  only windows that lie wholly inside a phase (`in_phase()`, tested).

### 1.3 Laptop output (read-only Windows Core Audio readout, `tools/hw/audio_endpoint.ps1`)
The default playback device is `Speakers (Realtek(R) Audio)`, form factor 1 (speakers), volume range −96…0 dB.
During HW-04 the volume was 100 % (0 dB). **At 50 %, Windows applies −10.51 dB** (measured while muted by setting
50 % and restoring 100 %; nothing played).

## 2. Criteria MR2 (declared now, before the run; `tools/hw/mic_response.py --criteria MR2`)
Unchanged from HW-04: M1, M2 (sustained tone, `#WIN level` ≥ +1.38 nats), M4, M5 (capture errors), M6 (tone on the
classifier-input RMS ×2), M7, M8 (input = left slot), M9 (not stuck), M10 (clipping).
| new / revised | rule |
|---|---|
| **M3r** (replaces M3) | ≥ **2** clap-phase windows with classifier-input `in_ac` ≥ 2 × quiet median (3–5 claps requested) |
| D1 (diagnostic only) | the old M3 quantity: clap max `#WIN level` − quiet median (nats) and whether the old rule was met |
| M11 | every `#WIN` in a phase has an `#AUDLVL` with the same `t`, and vice versa |
| S1 | output device: Windows default playback = `Speakers (Realtek(R) Audio)`, form factor speakers, **and** you type `laptop speakers` |
| S2 | volume: Windows master volume = the approved % **and** your stated % equals it |
| S3 | distance: your measured distance **with a unit** equals the approved distance (±2 cm) |
| S4 | at tone start and after the tone: same device, same volume, not muted |

S1–S3 are asked separately **before any sound is played**. A missing unit, a number that contradicts Windows, a wrong
device or a wrong distance is rejected and re-asked, at most 3 times per item. After that the tool stops INCOMPLETE
**without playback**. If S4 fails before the tone, it stops without playback too. **PASS = all M1–M11 (M3r) and S1–S4.**
MR1 stays in the tool: it reproduces HW-04's recorded FAIL exactly (tested). Under MR2 the HW-04 record would still
not pass (no setup confirmation, volume deviation).

Test signal: 1 kHz, 15 s at **0.9 of full scale** (HW-04: 0.3). This is a test-stimulus change only, declared here.

### Setup decision: 50 % is likely to fail the tone checks
Prediction from HW-04's tone component (143.8 RMS at 100 % with 0.3 full scale; HW-04's distance was not recorded,
quiet floor 70–79):
| volume | tone amplitude | predicted tone/quiet `in_ac` | M2/M6 |
|---|---|---|---|
| 50 % (−10.51 dB) | 0.3 | ×1.15 (+1.2 dB) | fail |
| 50 % | 0.9 | ×1.96 (+5.8 dB) | **borderline, likely fail** |
| 100 % | 0.3 | ×2.13 (+6.6 dB, = HW-04) | 0.6 dB margin |
| **100 %** | **0.9** | **×5.7 (+15.2 dB)** | **clear margin; peaks ≈ 650 of 32,767, no clipping** |

**Recommendation: laptop speakers, 100 %, 40 cm, tone 0.9 FS.** If you keep 50 %, the run is valid, but a failure of
M2/M6 would then most likely be a stimulus-level problem and still counts as an E FAIL (→ K).

## 3. Sequence (approved items only; you switch power ON once and OFF once)
| # | who | step | pass / evidence |
|---|---|---|---|
| A | YOU | USB-DBG cable in with SW1 OFF; laptop speaker **muted**; laptop on mains; phone monitoring OFF; Bluetooth speaker / headphones **not connected**; then SW1 **ON** once | "on" |
| B | AUTO | `ml/freeze.py --verify` FROZEN OK; one ST-LINK; laptop IP 192.168.0.104; backend started; **read-only probe `--expect netmute-hw04`** (SWD memory reads only: no reset, no halt, no write to flash; temporary debug-register settings as in HW-03/HW-04) = flash equals the HW-04 image byte for byte; ONE serial capture (append/reconnect); identity: `#BOOT` (one, power-on), `#ID … build=Nov 19 2026 19:52:46, model=cry-a021629081, thr=0.94, net=1, buz=muted`; `#AUDIO codec_ack=1 codec_cfg=1 i2s=1 bad_reg=0xff`; `#AUDLVL` present; ≥ 60 s until a `#HEALTH` line (capture-error baseline) | probe PASS, identity |
| **R** | YOU + AUTO | **Microphone retest (MR2):** you place the laptop speaker at the approved distance, set the approved volume, unmute; you run `mic_response.py` in your own terminal; separate S1–S3 answers; quiet 20 s, tone 15 s, quiet 10 s, claps (Enter, ~1 s, then 3–5 claps ~30 cm from the board within ~8 s); **mute** afterwards | M1–M11 (M3r) + S1–S4 PASS |
| **GATE** | AUTO → YOU | Claude reports per phase: classifier-input AC RMS and dB ratios, left/right slots, `#WIN` level, D1, DC, clipping, capture-error deltas, P(cry) max ("not detection evidence"), setup readouts — and **waits**. **R FAIL or stopped → K**, evidence kept. **R PASS → D, G, F, H only after you say "continue"** | your word |
| D | YOU | dark LCD + keys (F3): photo of page 1 (NORMAL, dark); RIGHT 3× slowly, then LEFT 1×; "done" | photo; exactly 3 `#KEY,RIGHT` + 1 `#KEY,LEFT` |
| G | YOU | stuck alert (F5): UP, ~3 s later UP again, no other key; photo of the ALERT screen; wait ≥ 15 s | one TEST condition; NORMAL + backend `normal` within 15 s of the 2nd press |
| F | AUTO + YOU | backend outage (F1): server stopped 120 s; you press UP once, then DOWN once, during the outage; restart | R1–R6 PASS (R6: the outage event reaches the backend) |
| H | YOU (own terminal) | Wi-Fi outage (F6): `resilience_runner.py --scenario wifi` (router Wi-Fi OFF 150 s, ON) | R1–R7 PASS (`#NET,link=up` ≤ 240 s after the router is back) |
| K | AUTO, then YOU | shutdown (§5) | — |

**Excluded:** optional button trials N; acoustic evaluation / cry evaluation (stays PENDING: needs an R PASS, the
instructor's microphone decision and its own approval); buzzer test (the buzzer stays muted throughout).
Durations: A–B ≈ 7 min, R ≈ 4 min, gate ≈ 5 min → **R fails: ≈ 20 min**; **R passes and you continue: ≈ 50–60 min**.

## 4. Stop conditions (any → stop, record, no retry)
Any `#BOOT` other than the power-on boot in A; probe not PASS or flash ≠ HW-04 image; identity mismatch (build, model,
threshold, `buz=muted`, codec/I2S); `#FATAL`; `#BUZ … muted=0`; laptop IP ≠ 192.168.0.104; mic tool stops INCOMPLETE
(setup rejected 3×, S4) or any R check FAILS → remaining tests deferred, go to K; TLS verification failure; Wi-Fi: no
`#NET,link=up` within 240 s after the router is back; heat or smell; you say stop. **No** upload, rebuild, debugger
reset/halt, codec/gain/input change or re-run of R in this session. Every log is kept; failed runs write INCOMPLETE.json.

## 5. Shutdown (K) — same after PASS, FAIL or stop
1. AUTO: `check_main_log.py` on the session log; note any open runner as INCOMPLETE.
2. YOU: laptop speaker muted; volume back to what you like.
3. YOU: switch SW1 **OFF** (the capture logs `# disconnected`, the log is kept).
4. AUTO: create `STOP_CAPTURE`; stop the backend; confirm no capture/runner/OpenOCD process remains.
5. AUTO: results into `evidence/hardware/hw05_<S>/SESSION.md`, the findings and RESUME.md.

## 6. Commands (project root, PowerShell; `<S>` = session stamp)
```powershell
$py = ".\.venv\Scripts\python.exe"; $d = "evidence\hardware\hw05_<S>"; $log = "$d\serial.log"
& $py ml\freeze.py --verify
& $py tools\hw\probe_readonly.py --expect netmute-hw04          # read-only; no reset, no halt
& $py tools\hw\serial_capture.py --auto --seconds 10800 --stop-file $d\STOP_CAPTURE --out $log
& $py backend\run_server.py --config backend\config.local.toml
# R - in YOUR terminal (it waits for Enter); volume = the approved value:
.\.venv\Scripts\python.exe tools\hw\mic_response.py --session <S>m --log $log --criteria MR2 `
    --expect-device "Speakers (Realtek(R) Audio)" --expect-volume 100 --expect-distance-cm 40 --tone-amp 0.9 `
    --expect-build "Nov 19 2026 19:52:46"
# only after the gate (R PASS + your "continue"):
& $py tools\hw\resilience_runner.py --scenario backend --session <S>b --log $log --server-ip 192.168.0.104 --outage-s 120
& $py tools\hw\resilience_runner.py --scenario wifi --session <S>w --log $log --server-ip 192.168.0.104 --outage-s 150
& $py tools\hw\check_main_log.py $log --json $d\checks.json
New-Item $d\STOP_CAPTURE
```
No `pio` command appears in HW-05; the upload guard has no HW-05 batch, so it refuses any upload (`test_hw05_is_a_no_upload_batch`).

## 7. Offline evidence for this package
`evidence/offline/offline_checks_20261119T141216Z_hw05.json`: ALL PASS. That covers host core 16,619 checks; host M3
validation 93 checks; tools 117 tests; backend 13; net/TLS 6; ML 8 (validation-set parity only, no held-out set);
cppcheck 0; TLS self-test. Firmware not rebuilt (`--skip-build`); `.pio/build/netmute/firmware.elf` still 63b2be03…;
`ml/freeze.py --verify` FROZEN OK.

## 8. Approval text (copy; change only the volume if you choose 50 %)
> I approve HW-05 (`docs/hardware/hw05_mic_retest.md`) exactly as documented, with NO upload, rebuild, debugger
> reset/halt or codec experiment, on the installed HW-04 image (ELF 63b2be03…): A power-on, B preflight with the
> read-only probe `netmute-hw04` and identity checks, then microphone retest R with criteria MR2 using laptop speakers
> `Speakers (Realtek(R) Audio)` at **100 %** volume and **40 cm**, tone 0.9 of full scale, unmuted only during R.
> On any R failure or stop, go straight to shutdown K. On R PASS, report the measurements and wait for my "continue"
> before D, G, F and H. Optional N and the acoustic/cry evaluation are EXCLUDED; the buzzer stays muted. Stop on any
> §4 condition. No retry, re-run, extra upload, reset, halt or peripheral experiment.
