# Component inventory, pin map and functions (RT-Spark / Spark-1, HW1.1)

Sources: vendor schematic `SCH_Spark-1_V1_0.pdf` (Rev HW1.1, 10 sheets,
SHA-256 `1442c30c…457d3f`, local copy in git-ignored `.ref/schematic/`), the
assignment PDF (pp. 1–3), and hardware evidence recorded on this user's board in
the earlier Lab 4 project `pauul14/RT-Spark-Smart-Item-Guardian` (commit
dd82fd1, 2026-11-18). Lab 4 evidence is **historical**: this project re-checks
every module it uses under its own firmware before relying on it.

Status key: **H** = verified on hardware in Lab 4 (historical), **P** = pending
in this project, **S** = schematic only (not physically verified), **N/A** = not present / not used.

| # | Resource | Interface / pins (sheet) | Project function | Status | Notes |
|---|---|---|---|---|---|
| 1 | STM32F407ZGT6, 1 MB flash, 128 KB SRAM + 64 KB CCM | HSE 8 MHz X2, LSE 32.768 kHz X1 (5) | MCU, 168 MHz | H (SYSCLK 168 MHz from HSE) | DBGMCU ID re-read in HW-01 |
| 2 | ST-LINK/V2-1 (STM32F103) | SWD, NRST, VCP→USART1 PA9/PA10 (12) | flashing, console 115200 8N1 | H | lower USB-C; USB 0483:374B |
| 3 | AHT21 temp/RH (PDF names AHT10; board/photo differ) | soft-I2C PE0 SCL / PE1 SDA, 0x38 (5/6) | room temperature/humidity readings, thresholds, alarms | H (CRC ok) | PDF p.1 says AHT10; Lab 4 measured an AHT2x-protocol part (AHT21 driver, CRC). Record as discrepancy |
| 4 | AP3216C ALS/PS/IR | I2C2 PF1/PF0, 0x1E, INT PG13 (6) | ambient light (lux) + **proximity only for obstruction/placement** | H | PDF p.3: proximity is not infant presence |
| 5 | ICM-20608-G accel/gyro | I2C2, 0x68, INT PG12 (6) | **device** movement/tilt (fixture disturbed/moved) | H (WHO_AM_I 0xAF) | not infant motion/breathing |
| 6 | ST7789V3 LCD 240×240 | FSMC 8-bit NE3 PG10, A18 PD13, D0–D7, RST PD3, BL PF9 (8) | local status/readings/alarm screen | H (ID 0x81B3) | |
| 7 | LED D4 red/yellow | PF12 / PF11 (net GPIO_LED_B), active low (6) | yellow = heartbeat/normal, red = alert/fault | **V** (HW-03 step E, operator: PF12 red, PF11 yellow) | earlier docs said blue: wrong (finding F2) |
| 8 | 19× SK6805 RGB matrix | PA7 TIM3_CH2 + DMA1 S5, ~OE PF2 (6) | optional state colour | P | optional; not required |
| 9 | Active buzzer BUZ1 | PB0 via SS8050, HIGH = on (6) | cry/environment alarm sound | H | |
| 10 | Keys UP/DOWN/LEFT/RIGHT | PC5/PC1/PC0/PC4 to GND (6) | acknowledge/mute, test, screen | H | SW6 = NRST |
| 11 | ES8388 audio codec | I2C2 0x10; I2S3: MCK PC7, CK PB3, WS PA15, SD PB5, ext_SD PB4 (3, 9) | microphone ADC for cry detection (**pending instructor acceptance**) | H (I2C ACK + register read only) | JTAG-only pins re-assigned; SWD unaffected |
| 12 | Microphone M1 B4012AP422-003 electret | MIC_P → ES8388 LINPUT1, MIC_N → RINPUT1 (schematic sheet 9, traced from the PDF drawing 2026-11-19); headset VMIC_P → LINPUT2 + RINPUT2; vendor ADCCONTROL2=0x10 "use onboard microphone" = left LINPUT1 / right RINPUT2 | audio source: **LEFT** I2S slot (HW-01..03 read the right slot = finding F4) | **S** | capsule fitted (HW-03 photo E8); capture response verified HW-05 R (tone +26.7 dB, claps +17.9 dB; speaker distance estimated); instructor acceptance pending |
| 13 | RW007 Wi-Fi (Realthread, SPI mode) | SPI2 PB13/PC2/PC3, CS PF10, INT/BUSY PG11, nRST PG15 (10) | Wi-Fi NIC: Ethernet frames over SPI; host runs lwIP + TLS | H (reset pulse → INT activity only) | protocol: `docs/rw007_protocol.md` |
| 14 | W25Q64 SPI NOR, 8 MB (schematic lists W25Q128) | SPI2, CS PB12 (7) | optional persistent event log (gated) | H (JEDEC EF4017, read-only) | writes need separate approval |
| 15 | RTC + CR1220 holder | LSE, VBAT (4/5) | not required: timestamps come from backend time sync | P (no battery assumed) | avoids backup-domain writes |
| 16 | microSD socket (SDIO) | PC8–PC12, PD2, CD PF3 (7) | not used (no card assumed) | N/A | |
| 17 | IR TX/RX | PB1 / PF8 (6) | not used — no monitoring function | N/A | excluded: no meaningful role |
| 18 | CAN TJA1042, RS485 SP3485 | CAN1 PB8/PB9; USART6 PG14/PG9, DE PG8 (11) | not used — Wi-Fi is the uplink | N/A | excluded: no partner node |
| 19 | USB-FS device (upper USB-C) | PA11/PA12 (11) | not used | N/A | |
| 20 | Headphone jack (ES8388 LOUT/ROUT) | (9) | not used (buzzer is the local alarm) | N/A | |
| 21 | Expansion headers (PMOD ×2, Pi header, Spark-10P) | (11) | nothing attached | N/A | no accessories assumed |

## External hardware (bill of materials)

| item | status | reason |
|---|---|---|
| External microphone module | **none purchased / none fitted** | The PDF (p. 1–2) requires an external microphone because the *reference* board lists none; the actual schematic shows M1 on the ES8388. Using onboard M1 needs **instructor acceptance** (pending). If refused, a compatible module recommendation is prepared in `docs/audio_microphone_decision.md` — no purchase or wiring without approval. |
| USB-C data cable | user-owned | ST-LINK flashing/console + power |
| Laptop (Windows, Acer Swift 3) | user-owned | backend server, build host, test speaker |
| Android phone (mom's) | user-owned | app testing (physical device) |
| Reference thermometer/hygrometer | **unknown** | needed for ambient comparison; mark limitation if unavailable |

## Board-revision checks still required (HW sessions)

- MCU identity and flash size (HW-01 step B).
- Presence of M1 (visual inspection near the ES8388 / audio jack) and a working
  ADC capture with a sound-level change (later batch).
- RW007 firmware version via `RW00x_CMD_GET_VSR` (later batch).
