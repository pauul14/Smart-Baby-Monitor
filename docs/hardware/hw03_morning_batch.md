# HW-03 revision 4 — MORNING attended batch (integration, observations, on-device evaluation)

**Status: APPROVED 2026-11-19 (50 % / 40 cm) — EXECUTED 2026-11-19 08:08–11:05 UTC (session 20261119T0805Z; results in §7); results are recorded in `evidence/hardware/hw03_<S>/`.** Prepared 2026-11-19 (~01:10 local);
**image + APK re-pinned ~02:10 local after the UI pass** (old pins kept as fallbacks, see §1).
Supersedes `hw03_package.md` rev 3 (netfeat image, training capture). Reason: the user chose on 2026-11-19
to freeze the cry model from file-based training, so no device training capture is needed. The tested
image now carries the frozen model, and the buzzer boots muted.
Legend: **YOU** = you act/observe · **AUTO** = Claude runs it · **★** = Claude waits for your "ready".

## 0. State before execution (refreshed 2026-11-19 ~16:10 local, 08:10 UTC, from live checks)
| item | actual state | evidence |
|---|---|---|
| approval | **APPROVED by the user 2026-11-19**: rev 4 exactly as documented; speaker **50 %** volume at **40 cm**, unmuted only in F and I | user message |
| board | OFF / unplugged since 2026-11-18 (no ST-LINK enumerated now); flash = HW-02 image; last action: park (reset halt) 2026-11-18 16:51 UTC | `evidence/hardware/park_20261118T165102Z/` |
| pinned image | ELF **7542b19e…** = `evidence/hardware/images/prepared_netmute_7542b19ee56f.elf` (BIN bc54c3e6…); identity strings present (model cry-a021629081, `#ID … buz=`, `#BUZMUTE`) | `prepared_HW-03.json` |
| build folder | `.pio/build/netmute/` had been cleaned → the pinned ELF/BIN were **copied back (not rebuilt)**; dry run `pio run -e netmute -t nobuild --disable-auto-clean` compiled nothing and left both hashes unchanged | this session |
| phone | RMX1911 / Android 10, app APK **63022c78…** installed (data kept), monitoring OFF, app in light mode | `evidence/phone/ui_apk_63022c78/` |
| phone → backend | real authenticated requests 200 from 192.168.0.103 (A0 done; re-checked 07:54 UTC) | `evidence/phone/app_backend_20261119T075418Z/` |
| laptop | Wi-Fi 192.168.0.104 ("<home Wi-Fi> 2", Public), on mains; Option A firewall rule present and enabled | live checks |
| backend | running (PID 11372, the firewall-rule program), real config, TLS 8443 | live check |
| model / tools | FROZEN OK; 8 step tools present; 68 tool tests pass | this session |

## 1. Image and limits
| | |
|---|---|
| env | **`netmute`** = product `env:net` (frozen model, RW007/lwIP/Mbed TLS HTTPS uplink, no feature dump) + buzzer **boots MUTED** |
| ELF SHA-256 | **`7542b19ee56fc395a0b83b40e16e8e9a7d2e37558b5c8bc42c032fb121f34fd5`** (supersedes 02993bfd…, which differs only by the old LCD layout) |
| BIN SHA-256 | `bc54c3e6a29a5a97dbdfc97cb91f2efc6c9be14b470c60c471fcea968f41b864` (171,100 B) |
| flash | 0x08000000–0x08029C5B → **sectors 0–5**, erase span 0x08000000–0x0803FFFF; sectors 6–11, option bytes, OTP, backup registers, RTC, W25Q64 and RW007 firmware untouched |
| guard | `BM_APPROVED_BATCH=HW-03`, preflight `main-hw02` ≤ 20 min, **G3 ELF = pinned hash** (`evidence/hardware/prepared_HW-03.json`) |
| secrets | the image contains Wi-Fi credentials + device token; local copy only in git-ignored `evidence/hardware/images/` |
| limits | **1 upload (2 inherent resets) by Claude; 0 other Claude resets/halts**; **2 power cycles by YOU** (start of session; restart test step J). No retry or extra upload. |
| product image (not uploaded here) | `env:net`, ELF `4ff5baa43c08f430bf7a3eee329a82ebfeb8acf42e63390f3cadc730da5e38cf` (`prepared_PRODUCT-net.json`; supersedes 6ca89f02…) — buzzer always enabled |
| fallback (old LCD layout, same model/mute) | netmute ELF `02993bfd…`, files `evidence/hardware/images/prepared_netmute_02993bfd12d2.*`, pin `prepared_HW-03_fallback_netmute_02993bfd.json`. Using it needs a separate approval (the guard pins only the current ELF) |

### Buzzer behaviour in `netmute` (exact)
- Boots **muted**. Alarm logic, LCD "ALERT"/"(SOUND)", red/blue LEDs, events, backend alerts and phone
  notifications are unchanged; only the buzzer output is gated.
- Every change of the would-be buzzer pattern is logged as `#BUZ,pattern=<off|cry|fault|env|placement>,muted=<0|1>`.
  The `#ID` line carries `buz=muted|on`; the LCD status card shows "BUZZER MUTED" ("MUTED (ALARM)" while an alarm
  would sound) and the key hint line ends with "L+DN mute".
- **Toggle only with your hands: hold LEFT + press DOWN** (`#BUZMUTE,muted=…,by=keys`). No runner, backend or app
  can unmute it. Power cycles and resets return it to muted.
- Unmuted only in step E (announced buzzer test), then muted again at once in the same step.

### Laptop speaker
Stays **muted** except steps F and I, where Claude asks you to unmute it and set the recorded volume.
You mute it again right after each step.

## 2. Sequence
| # | who | step | pass / evidence |
|---|---|---|---|
| A0 | — | **DONE 2026-11-19 03:36–03:37 UTC**: APK 4ddec2fe… found already installed (hash checked on the phone); backend started; app → 13× authenticated `GET /api/v1/status` 200 from 192.168.0.103 (401 without/with a wrong token) | `evidence/phone/app_backend_20261119T033612Z/` |
| A | YOU | plug in and switch the board OFF, then ON (it starts the HW-02 image; if the humidity beep starts, press DOWN); phone on home Wi-Fi; laptop on mains | "ready" |
| B | AUTO | pre-checks (one ST-LINK, laptop IP 192.168.0.104, firewall rule, ELF = pin); `probe_readonly.py --expect main-hw02`; start ONE serial capture (`--seconds 14400 --stop-file`); the backend is already running since A0 (one instance; restarted only if it stopped) | PASS |
| C | AUTO | upload `netmute` (2 resets) → `#ID … model=cry-a021629081,thr=0.94,…,dump=0,net=1,buz=muted`; `#BUZ … muted=1` | Verified OK + identity |
| D | AUTO + YOU | network: `#NET,link=up`, `#TEL … ok=1`, readings in the DB; YOU open the app → live values + "last update"; AUTO: backend outage 120 s (laptop server only; **Wi-Fi untouched**) → buffered readings delivered after restart | D-checks |
| ★E | YOU | **observations, recorded verbatim** (incl. the new LCD layout: title, key hint line, status card, 3 pages — photo welcome): LEFT+RIGHT → LED TEST 1/3…3/3 (say what lights); RIGHT ×3 pages; fingertip on the temperature sensor 60 s; cover light sensor 10 s, shade 10 s; tilt > 30° and back; is a round mic capsule fitted (bottom edge, between audio jack and green CAN terminal)? **Announced buzzer test:** LEFT+DOWN (unmute) → UP → do you hear it? → DOWN (ack, stops) → LEFT+DOWN (muted again) | `#LEDTEST/#READ/#KEY/#EVT/#BUZ/#BUZMUTE` + your words |
| ★F | YOU + AUTO | microphone response: YOU unmute laptop audio at the recorded volume; `mic_response.py` (quiet 20 s, 1 kHz tone 15 s, quiet 10 s, YOUR claps 10 s); then mute | tone and claps ≥ quiet + 6 dB |
| ★G | YOU + AUTO | phone monitoring ON; `button_notification_smoke.py --trials 1`: UP → phone notification → Acknowledge → `#ACK,remote` | smoke.json (button check, not crying evidence) |
| ★H | YOU (own terminal) | `resilience_runner.py --scenario wifi --server-ip 192.168.0.104` (router Wi-Fi OFF 150 s, ON); Claude's connection drops meanwhile | R1–R7 (labelled **Wi-Fi** loss) |
| ★I | AUTO (YOU quiet) | **E1 + E2** `evaluate_acoustic.py --manifest ml\manifest\playback_test.csv`; laptop audio unmuted at the recorded distance/volume; phone monitoring ON (delivery receipts); 56 clips × 65 s + 5 silences ≈ 65–70 min | COMPLETE needs ≥ 20 cry + ≥ 20 non-cry accepted and ≥ 10 cry trials; detection vs delivery failures counted separately |
| ★J | YOU | restart semantics: switch the board OFF/ON once | new `#BOOT` / boot_id; backend boot event; queue loss documented |
| K | AUTO, then YOU | final log checks; `STOP_CAPTURE`; stop the backend; confirm no tools are running → YOU switch the board OFF; laptop audio muted; phone monitoring OFF | — |

Realistic duration: **≈ 2.5–3 h** (B–D 20 min, E 15, F 3, G 5, H 10, I 70, J 5, K 5, plus pauses).
Video clips for the demonstration may be recorded by YOU during E, G, H and I (phone camera).

## 3. Stop conditions (any → stop that step, record, no retry)
Preflight failure; any G1/G2/G3 refusal; image would reach sector 6; laptop IP ≠ 192.168.0.104; identity
mismatch (model, threshold, buz=muted); `#FATAL`; unexpected reboot outside step J; `#BUZ … muted=0`
outside step E; TLS verification failure (never bypassed); > 3 failed Wi-Fi joins; heat or smell; you say stop.
Runners write INCOMPLETE.json with reasons. Any extra upload, reset or halt needs a new approval.

## 4. Recovery
Power switch OFF is always safe. The HW-02 image (`evidence/hardware/images/main_20261118T133259Z_04251d5d96dd.bin`)
can be restored only by a new approved upload. Firewall rule removal: `hw03_package.md` §2. If the
router does not return, local alarms continue on the board.

## 5. Exact commands (project root, PowerShell; `<S>` = session stamp)
```powershell
$py = ".\.venv\Scripts\python.exe"; $log = "evidence\hardware\hw03_<S>\serial.log"
& $py tools\hw\probe_readonly.py --expect main-hw02
& $py tools\hw\serial_capture.py --auto --seconds 14400 --stop-file evidence\hardware\hw03_<S>\STOP_CAPTURE --out $log
& $py backend\run_server.py --config backend\config.local.toml
# the pinned ELF/BIN are already in .pio/build/netmute/ (copied, hashes checked); NO build, NO auto-clean:
$env:BM_APPROVED_BATCH = "HW-03"; & "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -e netmute -t nobuild -t upload --disable-auto-clean
& $py tools\hw\mark.py evidence\hardware\hw03_<S> <label> "<your words>"
& $py tools\hw\mic_response.py --session <S> --log $log
& $py tools\hw\button_notification_smoke.py --session <S> --log $log --trials 1
& $py tools\hw\resilience_runner.py --scenario backend --session <S>b --log $log --server-ip 192.168.0.104
& $py tools\hw\resilience_runner.py --scenario wifi --session <S>w --log $log --server-ip 192.168.0.104 --outage-s 150
& $py tools\hw\evaluate_acoustic.py --session <S> --log $log --manifest ml\manifest\playback_test.csv
& $py tools\hw\check_main_log.py $log --json evidence\hardware\hw03_<S>\checks.json
New-Item evidence\hardware\hw03_<S>\STOP_CAPTURE
```

## 6. Approval text (copy / edit)
> I approve HW-03 rev 4 (`docs/hardware/hw03_morning_batch.md`) exactly as documented: one upload of the pinned
> `netmute` image (ELF 7542b19e…) to sectors 0–5 with its 2 inherent resets; the sequence A–K with me present;
> the announced buzzer test in step E only; laptop speaker unmuted only in steps F and I at volume ___ % and
> distance ___ cm. Stop on any §3 condition. No retry, extra upload, reset or halt.

## 7. Results (session 20261119T0805Z; detail in `evidence/hardware/hw03_20261119T0805Z/SESSION.md`)
- **PASS:** A, B, C (one upload, Verified OK, identity correct), E (with findings), G (smoke 1/1), J, K.
- **PARTIAL / INCOMPLETE:** D (backend outage R6 FAIL → F1), F (mic input flat → F4), H (no Wi-Fi rejoin → F6; §3 stop applied).
- **DEFERRED:** I (E1/E2 playback evaluation) until F4 is fixed; needs a new approval.
- **Deviation (user-directed):** step F used a Bluetooth speaker at Windows 20 % and "~20" with the unit UNKNOWN (not clarified yet; not to be guessed) instead of the laptop speaker at 50 % / 40 cm.
- **Findings for the next image:** F1 event lost when a near-full upload is confirmed; F2 PF11 LED is yellow (named blue); F3 key presses register twice; F4 mic input carries no signal; F5 test alarm latches ALERT; F6 no Wi-Fi rejoin after link loss. Also pending: dark charcoal/mint LCD palette (user requirement).
- **Host fix made during the session:** backend `timeout_keep_alive=30` (every 2nd TLS post was failing).
