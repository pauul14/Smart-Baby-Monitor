# HW-02 operator sheet (one short session)

Locations are given by the **silkscreen labels printed on the board**; please find them
before the session (look, do not touch). Lab 4 notes: the power switch SW1 is the
self-locking push switch on the right edge, above the two USB-C sockets; both sockets are
powered through it. The ST-LINK socket is the **lower** USB-C.

| control / part | label | what you will do |
|---|---|---|
| power switch | SW1 (PWR) | only when told: ON before the session, OFF at the end |
| arrow keys | UP / DOWN / LEFT / RIGHT (SW2–SW5) | UP = test alarm, DOWN = acknowledge, LEFT/RIGHT = LCD pages |
| reset key | SW6 | **never press** (an extra reset is not approved) |
| LCD | 1.3" square screen | shows "LED TEST n/3", then readings |
| temperature/humidity sensor | **U8** (AHT21) | rest a fingertip on/next to it for 60 s |
| light/proximity sensor | **U7** (AP3216C) | cover it with a fingertip 10 s, then shade it (hand 5 cm above) 10 s |
| microphone | **M1** (round capsule, if fitted) near the codec U11 / audio jack | only look: is it fitted? |
| buzzer | BUZ1 | will beep during the test alarm (UP) until DOWN |

## Timeline (starts when the upload finishes; Claude gives a countdown)
| t | action | note it |
|---|---|---|
| 0–12 s | watch the LEDs while the LCD shows LED TEST 1/3 (PF12), 2/3 (PF11), 3/3 (none), 4 s each | which LED (label, colour) is lit in each phase; if missed say "missed" |
| 12–75 s | hands off, room quiet | — |
| 75–90 s | speak normally / clap 30–50 cm from the board | — |
| 90–150 s | fingertip on U8 | — |
| 150–160 s | fingertip covering U7 | — |
| 160–170 s | hand ~5 cm above U7 (shade) | — |
| 170–185 s | tilt the whole board > 30°, then put it back flat | — |
| ~190 s | press UP once (test alarm, buzzer), wait ~5 s, press DOWN once | buzzer heard? stopped after DOWN? |
| ~200 s | press RIGHT, wait 3 s, RIGHT, wait 3 s, RIGHT | pages changed? |
| any time | look for M1 | fitted / not fitted / unsure |
Then reply with all observations in one message. Exact times are taken from the serial log
(`#KEY`, `#READ`, `#WIN` lines), so small timing differences do not matter.
