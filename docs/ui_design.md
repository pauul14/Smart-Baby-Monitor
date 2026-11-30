# UI design (Android app + RT-Spark LCD) — revised 2026-11-19 (Session 10b, charcoal/mint)

Direction (user, 2026-11-19): a minimalist dark monitoring app with confident type, one distinctive main card,
consistent rounded controls and deliberate spacing. Our own app content only: no phone frame, fake status bar,
notch or home indicator; Android's navigation mode is untouched (our window only colours the area behind the
3-button bar). Plain Android resources + existing AppCompat/Material widgets; no new dependency, no blur, no paid
assets; the only motion is a 140 ms tab cross-fade that follows the system animation scale.

## Tokens (`android/app/src/main/res/values/colors.xml`)
| token | value | contrast / use |
|---|---|---|
| background | #171C20 | screen (visibly non-white) |
| card / chip | #232B30 + 1 dp outline #2E383E | cards, tiles, chips (20 dp / 14 dp corners) |
| field | #1A2125, outline #313B41, focused: 1.5 dp mint | text fields, search |
| text / secondary | #F1F4F2 / #AAB6B5 | 13.0:1 / 6.9:1 on cards |
| tertiary | #7F8C8B | only the large "—" placeholder (≥ 3:1) |
| accent (mint) | #B7DDCF, text on mint #10211B | 9.8:1 on cards; 11.4:1 on filled buttons |
| ok / warn / danger | #8FD3A9 / #F2B66D / #FF8F87 (+ dark tints) | ≥ 6.5:1 on cards; warning colours only for real warnings |
| notification accents | #2E6B58 / #B3261E | Android 10 draws them on a light shade (6.2:1 / 6.5:1) |
Type: header 28 sp medium (−0.015 tracking) · section 18 sp medium · cry headline 22 sp medium · body 16 ·
label 13 · footnote 13 · tile value 26 sp medium with 14 sp unit. Spacing 4/8/12/16/20/24 dp; 20 dp side margins.

## Dock follows scroll direction (Session 10g, APK 63022c78…, user request)
- Scrolling DOWN hides the dock; scrolling UP even briefly (anywhere: mid-page or at the bottom) shows it again
  (6 dp threshold against jitter). Shown on opening a page, at the very top, and on pages that can't scroll; hidden
  while the keyboard is open. Verified on the phone with precise swipes (Home, long Settings page, short History).

## Back arrows and History reset (Session 10f, APK 1f36c5a4…, user requests)
- History and Settings show the same 48 dp back arrow as the detail pages (returns to Dashboard, like Android Back).
- History **Reset** (outlined pill next to the back arrow, disabled when there is nothing to reset) asks for
  confirmation, then hides every entry up to now **on this phone only** (`Prefs.historyResetAtMs`); new events and
  readings keep appearing; the status line offers "Show all (N hidden)" to undo. The laptop server keeps every record
  because they are project evidence (HW-03 E1/E2 and notification trials are counted from them); no backend change.

## Modes, motion and dock behaviour (Session 10e, APK 349765c7…, user requests)
- **Light / dark toggle** (sun / moon button beside the alerts bell; remembered; dark is the default). Light mode:
  background #EDF1EF (not white), white cards, text #15201C, secondary #56625F, accent #276A57 (white text on the
  accent button 5.5:1); all text >= 4.6:1 incl. on the card gradients. Dark tokens unchanged (`values-night`).
  System-bar icons follow the mode; notification accents are the same in both modes.
- **Home cards breathe**: the gradient's start colour eases between two shades of the state colour (2.6 s; 0.9 s for
  possible crying). Waiting is now a calm blue (was grey) so it reads as "waiting", not "off". No sound-level
  imitation; static when Android's animations are off; paused when Home is not visible; detail heroes are static.
- **Dock**: icons only (titles stay as spoken labels / tooltips), 58 dp capsule with 84 dp side margins, stronger
  selection pill; slide + fade 180 ms. (Visibility rule superseded in 10g: follows scroll direction.)

## Header and dock (Session 10d, APK 7a609d9c…, user request)
- Header: a line-art **baby mark** (mint, in a 48 dp tinted circle; spoken as "Baby Monitor") replaces the
  "Baby Monitor" text; on the right an **alerts bell** with the real count badge (red = urgent, amber = other,
  "?" = server not answering, no badge = none) opens the Alerts page. The Alerts row under the cards was removed.
  About (the classroom-prototype disclaimer, R35) stays one tap away: footer line on Home and Settings → About.
- **Floating dock** (iOS-style, no blur): opaque capsule (#2A343A, 30 dp radius, light rim, 12 dp shadow) lifted
  14 dp off the bottom with 44 dp side margins, 56 dp tall, 21 dp icons, 11 sp labels, small mint selection pill;
  page content scrolls underneath (bottom padding) and the dock hides while the keyboard is open. Sized down once
  after the user found the first version too big.

## Information hierarchy (Session 10c, APK 5af10343…): quiet overview → details on tap
**Home** (Dashboard tab) shows only what a parent needs at a glance:
1. "Baby Monitor" header + info action (About).
2. One tappable **connection line**: server and board in plain words ("Server connected · board online",
   "Server connected · no board yet", "Server connected · board data stale / offline / fault", "Server not answering",
   "Not set up"). → **Connection** page: Server (status, address, problem), Board (status, last update, Wi-Fi,
   firmware, device, faults), This phone (background monitoring On/Off).
3. Two large cards with a static, state-tinted gradient (mint = fine, amber = needs attention, red = urgent,
   grey = waiting/unknown) and an open-details badge:
   - **Sound** → Listening / Possible crying / Waiting / Not current / Board offline / Audio fault / Unknown.
     → **Sound** page: state, audio input, last update, cry threshold / confirmation / repeat suppression (from
     /settings), crying alerts with Acknowledge, recent crying events (from /events).
   - **Room** → temperature · humidity (neutral) plus ONE attention line (sensor fault or the room alert), or the
     state when readings are not current. → **Room** page: five sensors with value + unit, status (Current /
     Sensor fault / Not current / No reading) and alert thresholds; room alerts with Acknowledge.
4. (10d: moved to the header bell) Compact **Alerts** row with the real open count; urgent alerts (crying, board offline) first and red; when the
   server is not answering the count is "—" and "Unknown", never "0". → **Alerts** page: all open alerts with
   Acknowledge (Sending… → ✓ Done / Retry, no duplicate requests).
5. **Background monitoring: On/Off** switch with one explanatory line.
Detail pages have a Back button and a large title; Android Back returns to Home; no tab bar inside details (one
level only). The History and Settings tabs, the search and settings drafts are unchanged.
Truth rules (unit-tested in HomeTest/DashboardTest): no invented readings; unknown, waiting, stale and offline are
never shown as normal; readings are never coloured as alarming — only the attention line is.

## RT-Spark LCD (240×240) — unchanged in this pass (Android-only, as requested)
The LCD still uses the earlier light palette (#F2F2F7 background, white cards) with the same structure: title, key
instructions, tinted status card (NORMAL/ALERT/FAULT + BUZZER MUTED/SOUND), labelled rows, `--`/STALE/FAULT instead
of numbers. **Open decision for the user:** a matching dark LCD palette is a small, colour-only change in
`src/app/task_ui.c`, but it needs an offline rebuild, a new image hash and sector map, an updated HW-03 batch and
your approval before any upload. The pinned HW-03 image (netmute ELF 7542b19e…) is unchanged and still valid.

## Verification
Real-phone screenshots of Dashboard, History and Settings: `evidence/phone/ui_apk_31e2a0a7/` (`real_*` from the
real backend; `SYNTHETIC_*` from `tools/ui/ui_fixture_server.py`, layout only; `*_textscale130_*` via a debug-only
font-scale hook because realme blocks changing the system font scale over USB). Tools: `tools/ui/phone_screens.py`.
Untouched: frozen pipeline (`ml/freeze.py --verify` = FROZEN OK), thresholds, confirmation rules, backend API and
protocol, authentication, saved settings, monitoring and notification logic.
