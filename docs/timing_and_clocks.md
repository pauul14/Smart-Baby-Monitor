# Timestamps, retention, reconnect and restart semantics

## Clocks
- **Device**: uptime ms (FreeRTOS 1 kHz tick) + `boot_id` (32-bit value from the
  hardware RNG at each boot) + per-boot record `seq` (1, 2, …). The device does
  not need wall-clock time and makes no RTC/backup-domain writes.
- **Backend**: UTC ms from the laptop clock (Windows time sync). Authoritative.
- **Phone**: its own clock; the app estimates `phone − server` offset from the
  `server_time_ms` field in each API response (offset ≈ phone receive time −
  server time − RTT/2).

## Capture-time reconstruction
Every telemetry request carries the device uptime at send time `U_req`; every
record carries its own uptime `U_rec` from the same boot. The backend stores
`captured_at = received_at − (U_req − U_rec)`. Error = the request's one-way
transit delay (≤ the measured HTTPS round-trip, recorded per trial), plus
crystal drift over the backlog age (≤ 50 ppm → ≤ 3 ms per minute of outage).

## Notification evidence plan (revised 2026-11-18)
- **HW-03 smoke check** (`tools/hw/button_notification_smoke.py`; done 2026-11-19: press -> backend alert +1.7 s -> phone +4.2 s, one trial, see the HW-03 SESSION.md erratum): UP key → test_alarm → backend →
  phone → app Acknowledge → `#ACK,remote`. Labelled "test-alarm/button-to-notification"; it bypasses
  audio acquisition and classification, so it is NOT the formal crying evidence.
- **Formal E2** (frozen model, PENDING: after the instructor's microphone decision, test T4 in `docs/hardware/remaining_tests.md`, inside `tools/hw/evaluate_acoustic.py`): ≥ 10 crying trials
  (the requirement is ≥ 10 trials, not ≥ 10 successes). Each trial correlates clip id → device
  `#EVT type=cry,state=start` → backend alert id → phone delivery receipt. Outcomes:
  `no_detection` (detection failure), `detected_no_backend_alert` / `detected_alert_no_receipt`
  (delivery failures), `detected_delivered`; false positives on non-cry clips are reported the same way.
- Two distinct intervals per delivered trial: **playback start → phone notification** (laptop
  clock → phone time converted to the server clock; includes the OS audio-output delay, acquisition,
  1.024 s windows, 2-of-3 confirmation, ≤ 5 s report period, TLS POST, backend, ≤ 5 s app poll) and
  **device cry event → phone notification** (from the backend's reconstructed capture time of the
  confirmed device event). The true capture-to-notification interval (sound at the microphone →
  notification) is **not directly measured**: the OS audio-output delay is **unmeasured** and no
  bound is claimed. Phone↔server offset error ≤ half the app's API round trip. The laptop is both playback host and backend, so no extra
  clock offset applies between those two.

## End-to-end latency measurement (evidence E2)
capture → notification = `notified_at_client_ms − client_offset_ms − captured_at`.
Uncertainty = transit delay of the device request + error of the phone offset
estimate (≤ half the app's API RTT). Both bounds are logged per trial.

## Retention and reconnect
- Records wait in a RAM queue of 64 entries until the backend confirms them
  (`stored_through`). Full queue: oldest **reading** dropped first; events are
  dropped only if no reading remains; drops are counted and reported
  (`queue_drops`, `queue_overflow` event).
- The backend de-duplicates by `(device_id, boot_id, seq)`, so retries after a lost
  response are safe.
- Wi-Fi loss: acquisition, alarms and local display continue; the network task
  retries with back-off (1, 2, 4 … 30 s); after reconnection the backlog is sent
  oldest first, followed by a `wifi_restored` event.
- **Restart/power loss**: the RAM queue is lost (documented limitation). The
  next boot sends a `boot` event with the reset cause; the backend shows the
  `boot_id` change. Optional W25Q64 persistence needs a storage approval.
