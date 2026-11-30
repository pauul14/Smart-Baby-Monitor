# HW-09 — cry-focused board-domain capture (NO upload) — 2026-11-21 03:56–04:30Z

Package: `docs/hardware/hw09_cry_capture.md`. Approval: `APPROVAL.md` (verbatim; interpreted as §9). Markers: `markers.jsonl`.
**Corrected setup (C3F amendment 4):** distances were laptop-chassis-edge to board-edge: ≈ 30 cm for h9t30/h9v30
and an estimated 35–36 cm for h9t36/h9v36 (A4 long edge + gap, not the A4 diagonal). Speaker-to-microphone distances
are unknown. Block names keep their nominal labels; nothing here is verified at exactly 29.7 or 36.4 cm.

Result: **all 40 planned trials captured** (36 cry + 4 ambient non-cry), 0 rejected, no replacement or extra trial,
one power-on (03:59:03Z) and one power-off (04:30Z), one boot_id (3900479983) throughout, no `#BOOT`/`#FATAL`,
buzzer muted throughout. No upload, reset, halt or codec experiment. No evaluation claim; no C3F model exists yet and
no validation score was inspected.

| step | result |
|---|---|
| preflight | FROZEN OK; manifests = plan; laptop 192.168.0.104 on mains; speaker 100 % muted |
| A | SW1 off + cable (user); phone monitoring off (user); SW1 ON |
| B | probe `--expect netfeat-hw08` **PASS** (flash = archived HW-08 capture image byte for byte; `../probe_20261121T035923Z/`); identity build Nov 20 2026 02:48:09, dump=1, buz=muted, BMFEAT2 |
| D1 `h9t30` | 29.7 cm, 8/8 train cries, 39 contained cry windows (`../capture_20261121T0356Zh9t30/`) — **deviations below** |
| D2 `h9v30` | 29.7 cm, 10 val cries + 2 ambient, 12/12, 55 contained cry windows; "chickens outside only" |
| E | muted → 36.4 cm (A4 diagonal) → unmuted |
| F1 `h9t36` | 36.4 cm (typed 36 cm, measured), 8/8 train cries, 38 contained; "chickens outside only" |
| F2 `h9v36` | 36.4 cm, 10 val cries + 2 ambient, 12/12, 56 contained; "chickens outside only" |
| K | muted; SW1 OFF; capture/backend stopped; `check_main_log.json` (see below) |

## Deviations (kept, not hidden)
1. **h9t30 flags misread:** all 8 per-clip answers were `a` with notes like "100 speaker 3 sec" (the operator read
   the prompt as asking about the playback). Preserved as recorded; they do not describe room sounds.
2. **h9t30 board moved:** the user moved the board "right beside my laptop chassis" around clip 8 (user statement);
   the IMU logged `device_moved` at 04:05:11Z, 3 s into clip 8. Clip 8 is the loudest of the block (median 2.83 nats
   above room). Recorded per amendment 2 as distance UNCERTAIN for the block; user statement: clips 1–7 at 29.7 cm.
   The board was put back at 29.7 cm before D2 (user).
3. **Prompt changes at the user's request** (C3F amendments 2 and 3, declared before any validation data/model):
   D2–F2 had no per-clip flags; one end-of-block room description; D2/F2 reused the confirmed setup of the
   preceding block at the same distance (endpoint re-read automatically: same device, 100 %, unmuted).
4. **Second IMU `device_moved` at 04:22:22Z**, between F1 (ended 04:21:52Z) and F2 (Enter 04:22:40Z), not reported
   by the user. User afterwards (verbatim): "distance did not move at f2 it was still around 36cm" -> F2 recorded at
   36.4 cm per the operator; the IMU event (e.g. table or cable touched) is kept on record.
7. **Setup photos** (user, taken 04:13Z during h9v30; `photo_29p7cm_setup_close.png`, `photo_29p7cm_setup_wide.png`):
   board to the right of the laptop on the same desk. A photo cannot verify the 29.7 cm figure (the A4 sheet is not in
   the picture and the speaker sits under the chassis); the operator's A4 measurement stands. The phone in the photo
   shows the baby-monitor app's dashboard open (incl. a "possible crying" card from the live baseline model); the
   operator had reported "phone monitoring off" — no phone sound was reported; recorded as an observation only.
5. **check_main_log FAIL on boot-banner checks only** (boot, sensor/LCD/codec init, LED test): serial capture
   started ~10 s after power-on (documented A→B order), so these one-time lines were not captured. All runtime
   checks PASS (window period, ≥ 95 % valid windows, no overruns, heap, stack, no fatal, no truncation).
6. The live BASELINE model in this image logged its own events (not evaluated; LCD "quiet" seen by the user during
   D1 is that model, not a capture fault). Room: chopping in the kitchen during D1 (block note), chickens outside.

## Not done here
Training/validation of C3F (offline, per `ml/c2/BENCHMARK.md` "Candidate C3F" + amendments 1–3). Codex APK
`android/dist/ack_all_54ce34b1.apk` (sha256 54ce34b1…) NOT installed (needs separate approval).
8. **Distance reconstruction photos** (user, taken after the session, board OFF; stored git-ignored in
   `evidence/hardware/images/hw09_photos/` because the A4 document's cover shows personal names): an A4 document laid
   horizontally from the laptop chassis's right edge toward the board. 29.7 cm = A4 long edge from chassis edge to the
   board's nearest edge; 36 cm = A4 long edge plus a ~5–6 cm gap (my estimate from the page scale, not a measurement;
   the package specified the A4 diagonal). Reference points are the chassis edge and the board edge, not the speaker
   grille (under the chassis) or the microphone M1, so the acoustic path is somewhat longer than the stated figures.
   Recorded as the operator's reconstruction.
