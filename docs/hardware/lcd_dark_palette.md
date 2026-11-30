# RT-Spark LCD — dark charcoal/mint palette (user requirement 2026-11-19)

**Requirement (user, during HW-03):** the final RT-Spark screen uses the dark charcoal/mint theme of the Android
app, not the light palette. Implemented as a **colour-only** change: the 13 `UI_*` RGB565 constants in
`src/app/task_ui.c`. Layout, text, controls, sensing, networking, model and buzzer-mute behaviour are unchanged
by this part of the HW-04 image.

## Mapping (Android `values-night/colors.xml` → RGB565, rounded per channel)
| constant | Android token | sRGB | RGB565 |
|---|---|---|---|
| UI_BG | bg | #171C20 | 0x18E4 |
| UI_CARD | card | #232B30 | 0x2166 |
| UI_TEXT | text_primary | #F1F4F2 | 0xEF9D |
| UI_SECOND | text_secondary | #AAB6B5 | 0xADB6 |
| UI_LINE | hairline | #313B41 | 0x31E8 |
| UI_ACCENT | accent (mint) | #B7DDCF | 0xB6F9 |
| UI_ACC_TINT | accent_tint | #26352F | 0x29A6 |
| UI_OK | ok | #8FD3A9 | 0x8E95 |
| UI_OK_TINT | ok_tint | #26352F | 0x29A6 |
| UI_WARN | warn | #F2B66D | 0xEDAD |
| UI_WARN_TINT | warn_tint | #3A3123 | 0x3984 |
| UI_BAD | danger | #FF8F87 | 0xFC70 |
| UI_BAD_TINT | danger_tint | #3D2629 | 0x3925 |

## Contrast of every text/background pair the firmware draws (WCAG 2.x, computed on the QUANTISED 5-6-5 colours)
| text | background | ratio | where |
|---|---|---|---|
| UI_TEXT | UI_BG | 15.18:1 | title |
| UI_TEXT | UI_CARD | 12.66:1 | values, last event |
| UI_SECOND | UI_BG | 8.23:1 | page number, footer |
| UI_SECOND | UI_CARD | 6.86:1 | row labels, card title |
| UI_ACCENT | UI_BG | 11.66:1 | key hint line |
| UI_ACCENT | UI_ACC_TINT | 8.75:1 | LED TEST overlay |
| UI_OK | UI_CARD | 8.11:1 | "online" |
| UI_OK | UI_OK_TINT | 7.30:1 | NORMAL |
| UI_WARN | UI_CARD | 7.83:1 | STALE / FAULT / OFFLINE / NO AUDIO |
| UI_WARN | UI_WARN_TINT | 7.09:1 | FAULT status |
| UI_WARN | UI_OK_TINT / UI_BAD_TINT | 7.05 / 7.89:1 | "BUZZER MUTED" / "MUTED (ALARM)" chip |
| UI_BAD | UI_CARD | 6.38:1 | CRYING? |
| UI_BAD | UI_BAD_TINT | 6.43:1 | ALERT |
| UI_BAD | UI_OK_TINT / UI_WARN_TINT | 5.74 / 5.78:1 | "SOUND" chip (product image) |

All text pairs ≥ 4.5:1 (AA, normal text); the smallest is 5.74:1. `UI_LINE` on `UI_CARD` (1.27:1) is a decorative
row divider, as in the app. **Limits:** ratios are computed from nominal sRGB values; the ST7789 panel's gamma,
viewing angle and backlight are not modelled. The on-panel appearance is confirmed only by an operator photo in an
approved session (HW-04 step D).

## Preview (host render, NOT device evidence)
`.venv\Scripts\python tools\ui\lcd_preview.py` → `evidence/offline/ui_preview/lcd_*.png`, fit report: no problems.
