# Finding F1 (HW-03 step D, R6 FAIL): an outage-time event can be lost when the backlog fills an upload

**Observed:** backend-outage test 08:23–08:25 UTC. Test alarm `#EVT seq=148 type=test_alarm` (08:24:01) was queued
(no retention_drop). After recovery, post 112 logged `records=17, seq=144..160, ok=1, len=3012`. The database holds
readings 144–147, 149–161 for this boot but NO event seq 148 and no TEST alert; all 39 posts after the restart got 200.

**Cause (firmware, `src/core/json.c` + `src/app/task_net.c`):**
1. `bm_json_telemetry()` writes the oldest ≤24 queue records into a 3072-byte body in two passes: readings first, then
   events; a record that does not fit (len + 64 > cap) ends that pass. Post 112 filled up during the readings pass, so the
   event 148 was not written (17 readings 144–147, 149–161 were).
2. `task_net.c` then assumes the included records are the first `included` queue entries: `first_seq = at(0)`,
   `last_seq = at(included-1)` = 160, and `bm_evq_confirm(first, min(stored_through, last))` removes every queue record
   with seq 144..160 — including the never-sent event 148. (Reading 161 was sent but not confirmed → re-sent later, ignored
   as a duplicate.)
**Impact:** only when a single upload is nearly full (backlog after an outage); then events queued in that range can be
silently dropped on the board. Normal operation (1–2 records per post) is not affected.
**Not a §3 stop condition.** Recorded; step D = R1–R5 PASS, R6 FAIL.

**Fix to prepare OFFLINE after the session (needs rebuild + new pin + user approval):** confirm exactly the records that
were written (the JSON writer returns their seq list; `bm_evq_confirm_list()`), and pack events BEFORE readings so
alarms are never the ones left out; host unit test reproducing post 112 (16 readings + 1 event over the cap).

---
## Offline diagnosis and fix (2026-11-19, after the session; NOT hardware-verified until HW-04)
- Confirmed in code as described above.
- Fix: `bm_json_telemetry_seqs()` packs EVENTS before readings and returns the seq of every record actually
  written; `task_net.c` confirms with `bm_evq_confirm_list()` = exactly those seqs (<= stored_through). A record
  inside the sent seq range that was not written now stays queued (`src/core/json.c`, `src/core/logic_ext.c`).
- Regression test: `tests/host/test_core.c` `test_f1_upload_confirm` (synthetic replay of post 112: 4 readings,
  test-alarm seq 148, 19 readings into the 3072-byte body; plus range-gap and stored_through cases).
- Hardware retest: HW-04 step F (backend outage 120 s, R6).
