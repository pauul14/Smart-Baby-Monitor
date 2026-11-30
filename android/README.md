# Baby Monitor Android app (classroom prototype)

Status 2026-11-19 ~16:00 local: APK **63022c78…** installed (dock hides on scroll-down, reappears on any scroll-up;
Reset enable fix). Before that: APK **1f36c5a4…** (back arrows on History/Settings; History "Reset" hides entries
on this phone only, server records kept, "Show all" undoes; tests 27/27). Before that: APK **349765c7…** installed (light/dark toggle, breathing state colours on the Home cards,
icon-only dock shown at the end of a page; screenshots `evidence/phone/ui_apk_349765c7/`). Before that: APK **7a609d9c…** installed (baby logo + alerts bell header, floating capsule dock;
screenshots `evidence/phone/ui_apk_7a609d9c/`). Before that: overview/detail APK **5af10343…** installed (Home = connection line, Sound and Room cards,
alert count, monitoring switch; details on tap; tests 26/26, lint 0; screenshots `evidence/phone/ui_apk_5af10343/`).
Before that: charcoal/mint APK **31e2a0a7…** installed (data kept; tests 19/19, lint 0;
screenshots `evidence/phone/ui_apk_31e2a0a7/`). Before that: redesigned APK **d1b1b5af…** (Apple Health/Home-style dashboard, tab bar, sensor tiles,
"—" + reason for missing data, About sheet) installed on the Realme 5 with data kept; JVM tests 17/17, lint 0.
Screenshots: `evidence/phone/ui_apk_d1b1b5af/`. (Older note:) restyled APK 4ddec2fe… had been built; JVM tests 7/7, lint clean
(`evidence/offline/android/BUILD_SUMMARY.md`, design `docs/ui_design.md`). Installed on the phone: the earlier
APK d6879ba7… (launched OK); the update to 4ddec2fe… needs the phone unlocked + on-phone confirmation.

## Test phone (user-provided, 2026-11-18)
Realme 5, Android 10 (API 29), Qualcomm Snapdragon 665, 3 GB RAM. USB debugging availability: **to be
confirmed**. Consequences: minSdk 26 covers it; notification channels apply (API 26+); no runtime
POST_NOTIFICATIONS permission on API 29 (only API 33+); the foreground service runs without a declared
type on API 29 (types are enforced from API 34); Realme's battery management may stop background apps —
the user may need to allow the app to run in the background (a phone setting = user decision).

## What it does (PDF p. 5)
| requirement | where |
|---|---|
| live temperature, humidity, light, cry state, device/network condition | `MainActivity` (polls `/api/v1/status` every 5 s while visible) |
| clearly labelled system notifications | `MonitorService` + `Notifier` (channels: crying, faults/offline, room conditions; every alert says "classroom prototype") |
| chronological history with filter | `HistoryActivity` (events + readings, newest first) |
| last successful update + stale distinction | `Format.lastUpdate` (server clock, backend `stale` flag); values shown as STALE / SENSOR FAULT / -- unless quality is ok |
| acknowledge | notification action (`AckReceiver`) and buttons in `MainActivity` → `POST /api/v1/alerts/{id}/ack` (reaches the device as `pending_acks`) |
| view alert settings | `SettingsActivity` (device thresholds reported by the firmware + server policy, read-only) |
| API/connectivity errors without freezing | all network calls on `Dispatchers.IO`, 5 s timeouts, error text in the UI |

## Security
HTTPS only (`network_security_config.xml` forbids cleartext). The app trusts **only** the
project CA in `res/raw/bm_ca.pem` (written by `tools/provision.py`, git-ignored); hostname
verification checks the server certificate's IP SAN. The app token is typed in Settings and
kept in app-private storage (`allowBackup=false`).

## Monitoring lifecycle (to be tested on the real phone)
- Monitoring runs in a foreground service (ongoing "monitoring active" notification) after
  "Start monitoring", and stops with "Stop monitoring".
- **Not supported:** delivery after Force stop, after the OS kills the app, or after a reboot
  (no boot receiver); battery-saver/vendor restrictions may delay polling. The app never
  implies delivery in those states; the backend's "device offline" alert covers the monitor
  side only. No Firebase/cloud push is used.
- Delivery receipts (`/api/v1/deliveries`) record notification time and the phone↔server clock
  offset for the end-to-end latency trials.

## Build (laptop, offline; ~3 min)
Toolchain (in ignored `.tools/`): JBR OpenJDK 25 from Android Studio, Android SDK platform 36 +
build-tools 36.1.0 + platform-tools. Gradle 9.9.1 wrapper, AGP 9.5.1 (built-in Kotlin), compileSdk/targetSdk
36, minSdk 26. `androidx.core` is pinned to 1.18.0 because 1.19.x requires compileSdk 37 (not installed).
1. Run `tools/provision.py` first (creates `app/src/main/res/raw/bm_ca.pem`, git-ignored). Without it the
   app builds but every server call reports "App not provisioned".
2. From the project root (PowerShell):
   ```powershell
   $env:JAVA_HOME = "$PWD\.tools\android-studio\jbr"; $env:GRADLE_USER_HOME = "$PWD\.tools\gradle-home"
   android\gradlew.bat -p android --no-daemon assembleDebug testDebugUnitTest lintDebug
   ```
   APK: `android/app/build/outputs/apk/debug/app-debug.apk` (debug-signed; classroom use only).
   Unit tests: `FormatTest`, `ParseTest` (synthetic JSON). Lint config and reasons: `app/lint.xml`.

## Install on the Realme 5 (USB debugging + ADB — the user's choice)
Phone steps (realme UI 1.0 on Android 10; menu names can differ slightly):
1. Settings → About phone → Version → tap **Build number** 7 times (enter the phone PIN if asked) →
   "You are now in developer mode".
2. Settings → Additional Settings → Developer options → **USB debugging** ON → OK.
3. Connect a **data** USB cable to the laptop. If the phone asks what the USB is for, choose
   **File transfer** (some realme phones only expose ADB in that mode).
4. Unlock the phone; a prompt "Allow USB debugging?" shows this laptop's RSA key fingerprint →
   tick "Always allow from this computer" (optional) → **Allow**.
5. If the phone later shows "Install via USB?" / a security check: tap **Install**. If it asks you to
   sign in to an account or pay for anything, **stop** and use file copy instead (zero spending,
   no accounts).
Laptop (project root):
```powershell
.\.venv\Scripts\python.exe tools\phone\install_apk.py --expect-sha256 d6879ba721ef4802810991838ddaa2a0ef4d2973619adbca7bcdfc4df64c48a9
```
It refuses unless exactly one authorised phone is connected and the APK hash matches, installs or
updates only `edu.bca182.babymonitor`, launches it, checks that its process stays alive, and records
`evidence/phone/install_<UTC>.json`. It reads only the model/Android version, this package's install
record and this app's own log lines — no other apps, files or screenshots.
**"Launched" is not "connected"**: talking to the backend additionally needs the backend running and
the firewall decision (`docs/hardware/hw03_package.md` §2). Until then the app shows SERVER UNREACHABLE
(or "Not configured" before Settings are filled in) — that is expected.
If `adb devices` lists nothing: try another cable/port and File-transfer mode; Windows may lack an ADB
USB driver — installing one (e.g. the free Google USB driver SDK package) needs your separate approval.

Fallback without developer options: copy `app-debug.apk` to the phone, open it in Files, allow
"Install unknown apps" for Files when Android asks.
Then open the app → Settings: server `https://192.168.0.104:8443` and the app token from
`secrets/tokens.txt` (typed on the phone, never sent in chat). If notifications stop when the screen is
off, realme UI battery settings may need "Allow background activity" for this app (user decision).
