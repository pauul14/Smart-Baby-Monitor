# Finding F4 (HW-03 step F INCOMPLETE): the board's microphone input carries no usable signal

- mic_response (BT speaker, Windows 20 %, distance "~20" with the unit UNKNOWN [corrected 2026-11-19: the earlier text said "cm", which the user never stated]; a deviation from the approved laptop speaker at 50 % / 40 cm, directed by the user): quiet median -19.98, tone median -19.99
  (max -19.92), quiet2 -19.96, clap max -19.92 nats; required tone/clap >= quiet + 1.38 -> M2, M3 FAIL; 100 % valid windows.
- Whole HW-03 session: ~3,000 #WIN windows, level -20.02 ... -19.55, including the step-E buzzer beeping on the same
  board. Earlier sessions are the same: HW-02 2026-11-18 (776 windows, median -19.94, max -19.79), buzzer sessions
  (max -18.94). => the capture runs (I2S/DMA valid windows, model runs) but the input is a near-silent digital floor.
- The capsule IS fitted (operator photo E8: round mesh capsule next to the CAN terminal).
- Most likely cause: ES8388 ADC input routing / mic bias / PGA gain configuration in the firmware (not the sound source).
  To diagnose OFFLINE after the session (codec register map vs RT-Spark schematic: which LINx/RINx pair the capsule uses,
  MICBIAS enable, PGA gain, ADC volume/mute, I2S format), then rebuild + re-pin + approval.
- Consequence: on-device crying detection cannot work with this input; step I (E1/E2 playback) would only measure
  silence until this is fixed.

---
## Offline diagnosis and fix (2026-11-19, after the session; NOT hardware-verified until HW-04)
- **Root cause found in the schematic drawing** (`.ref/schematic/SCH_Spark-1_V1_0.pdf`, sheet 9 "Audio Codec";
  wires and labels decoded from the PDF page drawing): capsule M1 `MIC_P` -> ES8388 **LINPUT1** (pin 24),
  `MIC_N` -> **RINPUT1** (pin 23); the headset net `VMIC_P` -> **LINPUT2 (22) and RINPUT2 (21)** (one vertical
  wire joins them). With ADCCONTROL2 = 0x10 (vendor "use onboard microphone": left ADC = LINPUT1, right ADC =
  RINPUT2) the onboard mic is the **LEFT** I2S slot; the firmware read the **RIGHT** slot (`src[2i+1]`) = the
  unplugged headset input -> near-silent floor in HW-01..HW-03. Our `docs/hardware/inventory.md` row 12
  ("MIC -> RINPUT2, right channel") was the wrong premise (corrected).
- Fix (`src/drivers/audio_in.c`): codec registers unchanged (vendor-tested value); the model input is the
  saturated sum L + R (R = unplugged headset input, contributes only its noise floor; the sum does not depend on
  the I2S slot order, which is not hardware-verified). New `#AUDLVL,rms_l,rms_r,pk_l,pk_r` line per window shows
  which slot carries sound.
- Not changed: features, model, threshold, confirmation logic (`ml/freeze.py --verify` = FROZEN OK). The model has
  never been evaluated on this board's real microphone signal; HW-04 step E (mic response) must PASS before any
  acoustic evaluation. Instructor approval for using the onboard microphone remains a separate requirement.

### Revision 2 of the fix (2026-11-19, offline; supersedes the L + R sum above, never uploaded)
- Model input = the LEFT slot only, copied unchanged (`bm_pcm_take_left`), as the frozen feature contract states
  (`src/audio/features.h`: "device: ES8388 ADC left channel"). The L + R sum was withdrawn: it deviated from the
  contract, added the headset input's noise and could hide which input carries sound.
- Slot order: the HAL enables I2S3ext before the master, Philips framing sends left first; expected even halfwords =
  left. Not hardware-verified.
- `#AUDLVL` per window: `in_*` = the exact buffer passed to the feature extractor; `l_*`/`r_*` = raw slots; DC, AC RMS
  (mean removed), min, max, clipped samples (`bm_pcm_acc_*`, host test `test_f4_mic_path`).
- `tools/hw/mic_response.py` M1-M10: level and classifier-input response (>= 6 dB), capture errors, input = left slot,
  not stuck, not saturated; names a right-slot-only response as a slot-order problem.
- Hardware proof pending: HW-04 step E. Cry detection is NOT verified by step E.

## HW-04 hardware result (session 20261119T1335Z, image 63b2be03)
Step E: **FAIL on M3 only** (M1, M2, M4-M10 PASS). Left slot (classifier input) now responds: AC RMS quiet 76.5,
tone 162.9 (+6.6 dB), claps max 1026 (+22.6 dB); right slot flat (2.5) in every phase -> consistent with the
slot-order diagnosis. No capture errors, not stuck, not saturated. M3 (#WIN level +1.38 nats on claps) got
+0.23 nats: the level is the mean of 64 per-frame log energies (features.c:239/203), which brief claps barely move.
Recorded as FAIL; criterion not changed after the fact. Deviation: tone at 100 % volume (approved 50 %).
Details: `evidence/hardware/hw04_20261119T1335Z/SESSION.md`. Cry detection NOT verified.
