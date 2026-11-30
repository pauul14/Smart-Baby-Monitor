# Microphone requirement — discrepancy and pending decision

## Facts

- PDF p. 1–2 and p. 4: "An external microphone or audio-capture module, since
  microphone input is not identified as an integrated resource of the reference
  Spark-1 board", and "Acquire audio through an external microphone".
- Vendor schematic HW1.1 sheet 9 ("Audio Codec") shows **M1 B4012AP422-003**
  (electret capsule), biased from VMIC (R37/R38 2.2 kΩ, R41 680 Ω). Traced in the HW-04 review: capsule
  MIC_P → **LINPUT1**, MIC_N → RINPUT1; the headset input VMIC_P → LINPUT2/RINPUT2. With ADCCONTROL2 = 0x10
  the left ADC = LINPUT1 (M1) and the right ADC = RINPUT2 (headset). ES8388 ADCDAT reaches the MCU on
  I2S3_ext_SD (PB4). *(Earlier text here said M1 → LINPUT2/RINPUT2; corrected 2026-11-20.)*
- The user has no external microphone module.

## Hardware verification done (it does not replace the instructor's decision)
- M1 is fitted: round capsule with mesh top between the CAN terminal and the 3.5 mm jack (HW-03 photo
  `evidence/hardware/hw03_20261119T0805Z/E8_board_mic_area_user_photo.png`).
- HW-01…HW-03 firmware read the right (headset) slot → flat input (finding F4). Since HW-04 the classifier reads
  the left slot (M1).
- HW-05 step R (`evidence/hardware/mic_20261119T1426Zm/`): quiet AC RMS 76, 1 kHz tone ×21.7 (+26.7 dB), claps
  up to ×7.8 (+17.9 dB) in 7/8 windows; headset slot flat; 0 capture errors, 0 stuck, 0 clipped samples.
  Deviation: speaker distance estimated (~40 cm), not measured. Quiet floor ≈ 16 during a mains power cut
  (HW-05) → most of the usual floor is room equipment noise.
- This verifies capture and acoustic response only. Cry detection on the device is NOT verified (E1/E2 pending).

## Status

**External-microphone compliance: PENDING.** Using onboard M1 is a substitution
that requires the instructor's acceptance. Until then the firmware is designed so
the audio front end is replaceable (the feature/model code only sees 16 kHz mono
PCM frames).

## What the user should ask the instructor (one question)

> "The Spark-1 HW1.1 schematic shows an onboard electret microphone (M1) on the
> ES8388 codec. May I use it as the audio-capture device for Project 1 instead of
> an external microphone module, provided I verify it physically and document its
> characteristics?"

## Verification status
1. Visual check of M1: **done** (HW-03 photo).
2. Capture response (silence vs. 1 kHz tone vs. clapping): **done** (HW-05 R, see above).
3. Instructor acceptance: **PENDING** — gates the on-device acoustic evaluation E1/E2.

## If the instructor requires an external module

Nothing is purchased or wired without approval. Preliminary, to be finalised
only if M1 is rejected: both I2S-capable peripherals are occupied (SPI2 = RW007 +
W25Q64, SPI3/I2S3 = ES8388), so an I2S MEMS module would displace the codec.
The least-change option is an **analogue electret-amplifier module (MAX9814 type,
3.3 V supply)** on a PMOD header pin that is an ADC input (PMOD exposes
PA4/PA5/PA6 = ADC12_IN4/5/6, schematic sheets 3 and 11), sampled at 16 kHz by
TIM-triggered ADC + DMA. Extra setup: 3 jumper wires (3V3, GND, OUT), a new ADC
driver, and re-recording of device-domain training features. The rest of the
pipeline (features, model, events) is unchanged.
