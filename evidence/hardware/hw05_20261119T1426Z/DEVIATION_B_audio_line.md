# HW-05 step B deviation (approved by the user, 2026-11-19 14:36:19Z)

User approval (verbatim):
> Proceed.
> I approve this specific Step B deviation: the boot-only #AUDIO line was missed because capture attached after startup. Record it as unavailable in this session, with the matching flash/identity, advancing audio counters, zero capture errors and live #AUDLVL as supporting evidence-not equivalent proof of codec_ack or bad_reg.
> Continue directly to microphone retest R under the existing HW-05 limits. Do not power-cycle, reset, halt, upload or change codec settings to recover the missing line.
> Keep all MR2 measurement and setup criteria unchanged. On any R failure or other stop condition, perform shutdown K. On PASS, report the measurements and wait for my "continue."

## Status: #AUDIO (codec_ack, codec_cfg, i2s, bad_reg) = UNAVAILABLE in this session
Cause: #AUDIO is printed once at boot; the ST-LINK VCP (COM3) only enumerates after SW1 powers the board; the capture
started 2026-11-19T14:29:20Z at device uptime ~17 s. (HW-04 captured it only because the upload reset the board.)
Package gap: hw05_mic_retest.md step B did not account for this.

## Supporting evidence (NOT equivalent proof of codec_ack or bad_reg)
- probe netmute-hw04 8/8 PASS (flash = HW-04 image byte for byte): `../probe_20261119T142921Z/`
- #ID build=Nov 19 2026 19:52:46, model=cry-a021629081, thr=0.94, feat=BMFEAT1, net=1, buz=muted (boot_id 1075380922)
- #HEALTH audio_halves 1911 -> 3180 over 20.306 s = 62.5 halves/s (= 16000 Hz / 256); audio_overruns=0, audio_dma_err=0
- #AUDLVL live: left slot in_ac ~78 (HW-04 quiet 76.5), right slot ~2.6
- no #BOOT after capture start; uptime monotonic; no #FATAL; no #BUZ muted=0

Also recorded: backend log shows 192.168.0.103 (phone) polling GET /api/v1/status (app open); phone monitoring OFF per user.
