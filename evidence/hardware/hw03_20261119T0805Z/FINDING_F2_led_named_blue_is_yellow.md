# Finding F2 (HW-03 step E): the PF11 LED lights YELLOW; firmware and docs called it blue

**Observed (operator, verbatim, 08:38:59Z):** "On the repeated LED test: 1/3: red; 2/3: yellow; 3/3: I didn't see an
LED light up." Log: phase 1 = PF12 only, phase 2 = PF11 only (both LED tests). The schematic net is `GPIO_LED_B`;
the vendor README calls it green; the earlier code/docs said blue.
**Impact:** naming only (wrong colour in code identifiers and docs); behaviour correct.
**Fix (2026-11-19, offline):** `LED_BLUE` -> `LED_YELLOW`, `bm_led_blue` -> `bm_led_yellow`; pin macros keep the
schematic net name `LED_B_*` with the observed colour in the comment; `#LEDTEST` keeps the net name
`PF11_GPIO_LED_B_low_only` (log tools parse it). Docs corrected (inventory, indicator identification).
No hardware retest needed (no behaviour change).
