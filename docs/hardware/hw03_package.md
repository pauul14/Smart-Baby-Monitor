> **SUPERSEDED 2026-11-19 by `hw03_morning_batch.md` (revision 4).** Kept for the firewall options (§2,
> Option A was applied by the user and verified) and history; its netfeat image pin is no longer current.

# HW-03 package (revision 3) — integration, outstanding observations, training capture

**Status: PREPARED for review — NOT approved; nothing in this file has been executed.**
Supersedes HW-03 rev 1/rev 2 (`approval_batches.md`). Prepared 2026-11-18 (UTC ~15:55).
Nothing here is approved until you reply with the approval text in §9. That reply may approve the
firewall part (§2) and the board part (§3–§8) separately.

Legend: **YOU** = you act or observe · **AUTO** = Claude runs it unattended and reports ·
**★** = Claude stops and waits until you say "ready".

---

## 0. Prepared and verified (offline, 2026-11-18)
| item | state | evidence |
|---|---|---|
| provisioning | done by you; one CA (P-256, valid to 2028-11-17); server cert SAN **192.168.0.104** + 127.0.0.1, signed by the CA, key matches; same CA in the app resource and in the firmware header; secrets git-ignored | checked offline, no secret printed |
| backend (real config) | starts with the real cert/tokens on 127.0.0.1: app token → 200, no/wrong token → 401, system CA store rejects the project cert | `evidence/offline/backend_real_config_loopback.json` |
| APK | built with the project CA; SHA-256 `d6879ba721ef4802810991838ddaa2a0ef4d2973619adbca7bcdfc4df64c48a9`; 7/7 unit tests; lint 0 errors / 0 warnings | `evidence/offline/android/BUILD_SUMMARY.md` |
| firmware image | `env:netfeat`, provisioned, pinned (§3) | `evidence/hardware/prepared_HW-03.json` |
| training manifest | `ml/manifest/playback_train.csv`: 100 clips (40 cry, 60 non-cry), all present, SHA-256 match, licensed, split = train only | runner check |
| laptop network (read-only) | Wi-Fi 192.168.0.104/24 (DHCP), gateway 192.168.0.1, profile **Public**; Radmin VPN 26.11.11.178 (Private); no Python/BCA182 firewall rules; nothing listening on 8443 | — |

**Before HW-03 (already authorised, separate from this package):** install the APK on the Realme 5
(`tools/phone/install_apk.py`, guide in `android/README.md`).

---

## 1. What you must do vs. what runs unattended
| YOU | AUTO (Claude) |
|---|---|
| run the elevated firewall commands (§2) — Claude has no administrator shell | port check, preflight, upload, all log checks |
| switch the board ON; confirm you are watching at each ★ | one continuous serial capture for the whole session |
| say what LEDs/LCD/buzzer do (recorded verbatim) | backend start/stop; app/backend checks |
| touch / cover / tilt the board when asked; clap at ★2 | microphone measurement; tone playback |
| phone: Settings in the app, start/stop monitoring, tap Acknowledge | notification smoke bookkeeping |
| run the resilience runner in **your** terminal and switch router Wi-Fi off/on | training playback of 100 clips + silences (≈ 20–25 min, you only keep the room quiet) |
| at the end: switch OFF and unplug the board | offline retrain → validation → export/parity → builds (no upload) |

---

## 2. Firewall / network profile (exact changes; YOU run them in **PowerShell as Administrator**)
The backend listens on TCP 8443. Without an inbound rule the board and phone cannot reach it, and §5
steps ★3–★4 stop. Choose **one** option.

### Option A (recommended) — keep the Wi-Fi profile **Public**, one narrow rule
No profile change, so none of Windows' other Private-profile rules switch on.
```powershell
New-NetFirewallRule -DisplayName "BCA182 baby-monitor backend (TCP 8443, home Wi-Fi)" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8443 -LocalAddress 192.168.0.104 -RemoteAddress 192.168.0.0/24 -InterfaceAlias "Wi-Fi" -Profile Public -Program "$env:USERPROFILE\.platformio\python3\python.exe"
```
Residual risk: on another Public network that also uses 192.168.0.0/24 and gives this laptop
192.168.0.104, a running backend would be reachable (still TLS + token). Remove the rule after the
project (below) and it is gone.

### Option B (your earlier choice) — profile **Private** + the same rule scoped to Private
```powershell
Set-NetConnectionProfile -InterfaceAlias "Wi-Fi" -NetworkCategory Private
New-NetFirewallRule -DisplayName "BCA182 baby-monitor backend (TCP 8443, home Wi-Fi)" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8443 -LocalAddress 192.168.0.104 -RemoteAddress 192.168.0.0/24 -InterfaceAlias "Wi-Fi" -Profile Private -Program "$env:USERPROFILE\.platformio\python3\python.exe"
```
**Side effect found (read-only check):** 44 inbound-allow rules that are enabled only for Private
would also start applying on the home Wi-Fi — Network Discovery (10), Remote Assistance (4),
Cast to Device (3), mDNS, DIAL, Connected Devices Platform, AllJoyn, several Store apps.

### Both options
- Scope: inbound TCP 8443 only; adapter "Wi-Fi" only (Radmin VPN excluded); to 192.168.0.104 only;
  from 192.168.0.0/24 only; only that interpreter (the venv's python.exe is a redirector that
  starts this base interpreter).
- If Windows shows "Allow Python to communicate…" when the backend starts: **Cancel**.
- Verification (Claude, read-only, no admin):
  `Get-NetFirewallRule -DisplayName "BCA182*" | Format-List DisplayName,Enabled,Direction,Action,Profile` and its
  `Get-NetFirewallAddressFilter`, `Get-NetFirewallPortFilter`, `Get-NetFirewallInterfaceFilter`,
  `Get-NetFirewallApplicationFilter`; `Get-NetConnectionProfile`.
- **Removal after the project** (Administrator):
  `Remove-NetFirewallRule -DisplayName "BCA182 baby-monitor backend (TCP 8443, home Wi-Fi)"`
  and for Option B also `Set-NetConnectionProfile -InterfaceAlias "Wi-Fi" -NetworkCategory Public`.
- Router: no change. The DHCP address 192.168.0.104 must still be the laptop's at the start
  (checked in step A). If it changed, stop: re-provision and re-prepare.

---

## 3. Image and upload scope
| | |
|---|---|
| env | `netfeat` = main firmware + `#ID` + LED re-test + RW007/lwIP 2.2.1/Mbed TLS 3.6.8 HTTPS uplink + opt-in feature dump (features only, never audio) |
| ELF SHA-256 | `31e7f3a5e20ba9d7d7e1faf731d7e652542aec0c5623a99f5b3049201f2305f1` |
| BIN SHA-256 | `7dfe8908cb3ff4f89f3dc27334317131876aafa6223505cd77dba6374ba2643e` (163,524 B) |
| flash load | 0x08000000–0x08027EC3 (from the ELF program headers) |
| sectors written | **0–5**; erase span 0x08000000–0x0803FFFF. Sectors 6–11, option bytes, OTP, backup registers, RTC, external W25Q64 and RW007 firmware: **untouched** |
| contains | Wi-Fi SSID/password, device token, server address and CA — the image is a secret; local copy only in git-ignored `evidence/hardware/images/prepared_netfeat_31e7f3a5e20b.*` |
| guard | `BM_APPROVED_BATCH=HW-03`; G2 preflight profile `main-hw02` ≤ 20 min old; **G3: ELF must equal the pinned hash** (a rebuild changes the hash because the build date/time is embedded, and is refused). A no-change rebuild was checked and kept the same hash. |
| maximum | **1 upload (with its 2 inherent resets); 0 power cycles by Claude**; no retry, no second upload |

Effects: DBGMCU debug bits during OpenOCD examine (temporary); erase+program+verify of sectors 0–5;
then at run time as HW-02 (sensors, codec, I2S DMA, LCD, LEDs, buzzer, keys) plus RW007 reset/SPI,
Wi-Fi association with your 2.4 GHz network, DHCP, TLS to 192.168.0.104:8443. Laptop: backend
writes SQLite under `backend/data/` (local).

---

## 4. Preflight (AUTO, fail-closed; any failure = STOP before upload)
1. Exactly one ST-LINK (COM3, 0483:374B); laptop Wi-Fi = 192.168.0.104; firewall rule present as approved.
2. `tools/hw/probe_readonly.py --expect main-hw02`: OpenOCD rc 0; device 0x413; 1024 KB; flash
   byte-identical to the archived HW-02 image; sector 4/5 samples erased.
3. `tools/build/prepare_image.py` record unchanged; current ELF = pinned hash.

---

## 5. Operator sequence
| # | who | step | pass / evidence |
|---|---|---|---|
| A | YOU | board ON (USB to laptop), phone on the home Wi-Fi with the app installed, laptop on mains | you say "ready" |
| B | AUTO | §4 preflight | PASS |
| C | AUTO | start ONE capture for the whole session: `serial_capture.py --auto --seconds 14400 --stop-file evidence\hardware\hw03_<UTC>\STOP_CAPTURE --out evidence\hardware\hw03_<UTC>\serial.log`; start backend (`backend\run_server.py`) | log growing; backend up |
| D | AUTO | `$env:BM_APPROVED_BATCH="HW-03"; pio run -e netfeat -t upload` | "Verified OK"; `#ID,fw=bm-main,…,model=cry-46d8323100,thr=0.88,feat=BMFEAT1,dump=1,net=1` within 15 s |
| ★1 | YOU | **observations** (your words recorded verbatim via `tools/hw/mark.py`): hold LEFT then press RIGHT → LCD "LED TEST 1/3…3/3", 4 s each: say what lights; UP → buzzer, DOWN → stops; RIGHT ×3 → pages; fingertip on the temperature sensor 60 s; cover the light sensor 10 s, shade it 10 s; tilt > 30° and back; say whether a round microphone capsule is fitted at the bottom edge between the audio jack and the green CAN terminal | `#READ/#KEY/#EVT` changes in the log |
| ★2 | AUTO + YOU | `mic_response.py`: quiet 20 s, laptop 1 kHz tone 15 s, quiet 10 s, **your claps** 10 s | tone and claps ≥ quiet + 6 dB; ≥ 95 % valid windows |
| ★3 | YOU + AUTO | phone app → Settings: `https://192.168.0.104:8443` + the app token from `secrets\tokens.txt` (typed on the phone, never in chat); log shows `#NET,link=up`, `#TEL ok=1`; app shows live values + "last update"; `button_notification_smoke.py --trials 1`: you press UP → phone notification → you tap Acknowledge → `#ACK,remote` | smoke.json (labelled button check, not crying evidence) |
| ★4 | YOU (own terminal) | `resilience_runner.py --scenario backend` (stop backend 2 min, restart), then `--scenario wifi --server-ip 192.168.0.104` (router Wi-Fi OFF 150 s, ON). Claude's connection drops during the Wi-Fi outage; the runner needs no internet | R1–R7, COMPLETE/INCOMPLETE |
| ★5 | AUTO (YOU keep quiet) | `capture_training.py --session <id> --log <serial.log> --manifest ml\manifest\playback_train.csv --train`; laptop speaker at the recorded distance/volume; app monitoring OFF | features.npz saved and re-opened; ≥ 30 cry and ≥ 40 non-cry accepted; then retrain/validate/export/parity/builds offline (**no upload**) |
| E | AUTO | final log checks; create `STOP_CAPTURE` (footer `reason=stop-file`); stop backend; confirm no OpenOCD/runner/capture process | — |
| F | YOU | switch the board OFF and unplug | you confirm |

Realistic duration: **75–95 min** (preflight/upload 8, Wi-Fi bring-up 3, observations 10,
microphone 2, smoke 5, backend outage 5, Wi-Fi outage 8–12, training capture 20–25, wrap-up 5,
plus pauses). The capture has a 4 h ceiling and ends only via the stop file.

---

## 6. Training capture rules
Training split only (`split=train`); validation/test clips are never played here, and the held-out
test set is not touched before the model is frozen (HW-04). Features only (72-dim BMFEAT1 per window);
no audio leaves or is stored from the board. Speaker distance/volume recorded in the session. Never a
real infant. The new model is not uploaded in HW-03.

## 7. Stop conditions (any one → stop, record, no retry)
Preflight failure; G1/G2/G3 refusal; image would reach sector 6; laptop IP ≠ 192.168.0.104; no
`#ID` with dump=1 and net=1; `#FATAL`; TLS verification failure (never bypassed); > 3 failed Wi-Fi
joins; phone not on 192.168.0.0/24; heat or smell; you say stop. Runners write INCOMPLETE.json with
reasons instead of discarding failures. Any extra upload, reset or power cycle needs new approval.

## 8. Recovery
- Board: power switch OFF is always safe. The HW-02 image (`evidence/hardware/images/main_20261118T133259Z_04251d5d96dd.bin`)
  can be restored only by a new approved upload.
- Network: if the router does not come back, the board keeps local alarms; the laptop stays local.
- Firewall/profile: removal commands in §2.
- Backend data: `backend/data/` is local and can be deleted after the project.
- If the laptop's address changes later: re-run provisioning (`--force`), rebuild the APK and the image,
  re-prepare (new hashes) and re-review.

## 9. Approval text (copy, choose, edit)
> Firewall: I will run Option **A** / **B** from `docs/hardware/hw03_package.md` §2 myself.
> Board: I approve HW-03 rev 3 exactly as documented: one upload of the pinned `netfeat` image
> (ELF 31e7f3a5…) to sectors 0–5 with its 2 inherent resets, the operator sequence in §5, and the
> training capture in §6. Stop on any §7 condition. No retry or extra upload/reset/power cycle.

## Appendix — exact commands (project root, PowerShell)
`<S>` = session stamp chosen at step C, e.g. `20261119T0900Z`; the session folder is `evidence\hardware\hw03_<S>`.
```powershell
$py = ".\.venv\Scripts\python.exe"; $log = "evidence\hardware\hw03_<S>\serial.log"
& $py tools\hw\probe_readonly.py --expect main-hw02                                         # B (AUTO)
& $py tools\hw\serial_capture.py --auto --seconds 14400 --stop-file evidence\hardware\hw03_<S>\STOP_CAPTURE --out $log   # C (AUTO)
& $py backend\run_server.py --config backend\config.local.toml                              # C (AUTO)
$env:BM_APPROVED_BATCH = "HW-03"; & "$env:USERPROFILE\.platformio\penv\Scripts\pio.exe" run -e netfeat -t upload   # D (AUTO)
& $py tools\hw\mark.py evidence\hardware\hw03_<S> led_test "<your words>"                   # ★1 (AUTO records)
& $py tools\hw\mic_response.py --session <S> --log $log                                     # ★2
& $py tools\hw\button_notification_smoke.py --session <S> --log $log --trials 1             # ★3
& $py tools\hw\resilience_runner.py --scenario backend --session <S>b --log $log --server-ip 192.168.0.104   # ★4 (YOU)
& $py tools\hw\resilience_runner.py --scenario wifi --session <S>w --log $log --server-ip 192.168.0.104 --outage-s 150   # ★4 (YOU)
& $py tools\hw\capture_training.py --session <S> --log $log --manifest ml\manifest\playback_train.csv --train   # ★5 (AUTO)
& $py tools\hw\check_main_log.py $log --json evidence\hardware\hw03_<S>\checks.json        # E (AUTO)
New-Item evidence\hardware\hw03_<S>\STOP_CAPTURE                                            # E (AUTO) ends the capture
```
