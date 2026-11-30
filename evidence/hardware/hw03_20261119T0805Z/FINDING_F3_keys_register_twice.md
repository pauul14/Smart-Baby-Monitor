# Finding F3 (HW-03 steps E, G, H): single key presses were registered twice

**Observed (serial log):** pairs of `#KEY` lines for one press, 135-240 ms apart: RIGHT +135 / +186 / +135 ms,
DOWN +205 / +220 ms, UP +240 / +221 ms; the buzzer toggle in E flipped twice once; UP in G raised two test alarms
(which exposed F5).
**Cause:** keys used falling-edge-only EXTI with a 40 ms per-key time filter. Contact bounce when a key is
RELEASED (100-250 ms after the press) produces a falling edge that was accepted as a new press.
**Fix (2026-11-19, offline):** EXTI on both edges; `bm_key_edge()` (`src/core/logic_ext.c`) accepts a LOW only if the
key was not already pressed and was last seen HIGH >= 50 ms earlier (press and release bounce ignored; a
deliberate second press >= ~50 ms after release still counts). Regression test `test_f3_key_debounce` replays the
logged timing. Hardware retest: HW-04 step D (RIGHT x5, UP x2 -> exactly one `#KEY` per press).
