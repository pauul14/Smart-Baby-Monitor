# Finding F5 (HW-03 step G): two test alarms within 10 s leave the board latched in ALERT

**Observed:** after the phone acknowledgement (09:16:29Z, `#ACK,remote,seq=777`, `#BUZ,pattern=off`) the operator
reported "red alert still stayed and buzzer muted". UP had registered twice 0.2 s apart (test alarms 4/5, seq 776/777).

**Cause (`src/app/task_monitor.c` + `src/core/logic.c`):** every UP calls `bm_alarm_raise(BM_AL_TEST)`, which increments
`active_count[TEST]`, and restarts one 10 s timer; on expiry `bm_alarm_clear(BM_AL_TEST)` decrements ONCE. Two UPs inside
10 s -> count 2 -> 1 after expiry -> `any_alarm` stays true forever: state "alert", red LED steady, LCD ALERT, pattern
"cry" (silent while muted) until an ack; acks only set `acked`, they never decrement. Remote ack matches only the latest
ref seq (777), so the ack for 776 is ignored. Also seen in step E (UP 09:07:00 and 09:07:10 -> likely latched since ~09:07:20).
Combined with F3 (DOWN and UP each registered twice within 0.2 s twice today) a single press can trigger it.

**Recovery now:** none needed beyond the planned step J power cycle (no extra reset). Not a §3 stop condition.
**Fix to prepare OFFLINE:** test alarm = single latched instance (raise only if not active; re-press extends the timer and
updates the ref seq; expiry clears to 0); host unit test "two presses in 10 s -> NORMAL after expiry"; key debounce
(F3) checked/hardened. Rebuild + re-pin + approval with the other fixes.

---
## Offline diagnosis and fix (2026-11-19, after the session; NOT hardware-verified until HW-04)
- Confirmed: each UP called `bm_alarm_raise(TEST)` (count + 1) but the 10 s expiry called `bm_alarm_clear` once.
- Fix: `bm_alarm_retrigger()` (`src/core/logic_ext.c`) keeps the TEST alarm a single condition (count = 1,
  refreshed reference, re-armed sound); one expiry ends it. `task_monitor.c` uses it for UP.
- Regression test: `test_f5_test_alarm_single` (also replays the old stacking to show the defect).
- Hardware retest: HW-04 step G (two UP presses within 10 s -> NORMAL again after the window).
