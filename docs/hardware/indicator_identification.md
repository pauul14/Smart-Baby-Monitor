# Indicator LEDs — observation vs. evidence (RESOLVED by HW-03 step E)

> **Resolved 2026-11-19 (HW-03 step E, LED test with one GPIO driven at a time, operator verbatim):**
> "1/3: red; 2/3: yellow; 3/3: I didn't see an LED light up." -> PF12 (`GPIO_LED_R`) = **red**,
> PF11 (`GPIO_LED_B`) = **yellow**. The HW-01 "yellow blinking" was therefore the PF11 heartbeat; "blue PWR" is
> D1 (+3V3). Code identifiers renamed `LED_BLUE` -> `LED_YELLOW` (finding F2). The text below is kept as history.

## Operator observation, HW-01 rev 3 step G (recorded verbatim, 2026-11-18)
> "yellow blinking, blue PWR steady, red steady."

The expected observation ("blue LED D4 blinking ~1 Hz, red LED off") is **NOT
confirmed**. No firmware fault and no pin remapping is inferred from colour alone.

## What the serial evidence shows (same run)
The proof firmware ran: 100 blink-task releases in 50 s at 500 ms ± 1 µs; the task
toggles PF11 (`GPIO_LED_B`) and initialises PF12 (`GPIO_LED_R`) to HIGH (= off for
an active-low cathode). The serial log cannot tell which physical LED or colour this produces.

## Schematic evidence (HW1.1, text extraction; no colours available)
| ref | sheet | connection | colour in schematic text |
|---|---|---|---|
| D4 | 6 "Onboard Device" | two cathodes: `GPIO_LED_R` → R17 2 kΩ → PF12, `GPIO_LED_B` → R16 2 kΩ → PF11; common to +3V3 | none printed; a net label `GPIO_LED_G` also appears near `LED_BLUE` on this sheet, and the vendor README calls the PF11 LED "green" (Lab 4 note) — naming is inconsistent |
| D1 | 2 (power) | on +3V3 with R10 2 kΩ, 0603 | value is a Chinese string in a font without Unicode mapping (undecodable) — probable power indicator |
| D9 | 12 "ST-Link debugger" | driven by the ST-LINK MCU net `LED_STLINK` via R64/R67 2 kΩ (two-resistor arrangement typical of a bicolour status LED) | none printed |
| LED1–LED19 | 6 | SK6805 RGB matrix (data PA7, enable PF2) — not driven by the proof firmware; PF2/PA7 left at reset state | — |

## Hypotheses (NOT conclusions — to be checked against board labels)
- "blue PWR steady" ↔ D1 (+3V3 power indicator).
- "red steady" ↔ D9 ST-LINK status LED (state set by the ST-LINK firmware after the
  OpenOCD session ended), **or** the PF12 die of D4 (would contradict the firmware's
  PF12 = HIGH unless the LED is wired/coloured differently than assumed).
- "yellow blinking" ↔ the PF11 die of D4 (colour naming in vendor material is inconsistent).

## Needed to close (no hardware operation)
The user reads the silkscreen designator printed next to each LED that was lit
(e.g. "D4", "D9", "D1", "PWR", "COM") and its position (next to the lower ST-LINK USB-C,
next to the LCD, near the keys). In HW-02 the firmware deliberately drives PF11 and PF12
in separate, logged phases (operator cue) so each die can be identified unambiguously.
