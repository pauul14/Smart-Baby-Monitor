# Alert thresholds, hysteresis, confirmation and suppression

Classroom-prototype defaults. They are **not** medical or infant-safety limits.
All values are compiled into the firmware, reported to the backend in
`status.cfg`, and shown read-only in the app ("viewable local alert settings").
Each will be checked against live readings in hardware sessions and the final
values recorded here with the evidence.

| Signal | Start (on) | End (off) | Dwell | Event / local response | Rationale |
|---|---|---|---|---|---|
| Temperature high | ≥ 32.0 °C | < 31.0 °C | 60 s | `temp_high` start/end; ENV alarm (short beep / 5 s) | WHO Housing & Health Guidelines (2018) give a cold-season minimum (18 °C) but no single heat maximum; the UK 16–20 °C nursery advice is for temperate climates and would alarm continuously in a tropical room (Lab 4 board reading 31.5 °C). 32 °C flags conditions hotter than typical local indoor rooms while staying reachable by a safe controlled stimulus (fingertip warmth on the sensor). 1 °C hysteresis ≈ 3× the AHT2x ±0.3 °C typical accuracy; 60 s dwell rejects brief touches/drafts. |
| Temperature low | ≤ 18.0 °C | > 19.0 °C | 60 s | `temp_low` | WHO 18 °C minimum indoor guidance. |
| Humidity high | ≥ 85 % | < 82 % | 60 s | `rh_high` | Above typical tropical ambient (70–80 %) so the alarm is meaningful; ASHRAE/EPA comfort ranges (30–60 %) would alarm permanently here. 3 % band ≈ AHT2x ±2 % accuracy + margin. Controlled test: breathing near the sensor. |
| Humidity low | ≤ 25 % | > 28 % | 60 s | `rh_low` | Below the 30 % comfort lower bound. |
| Ambient light | dark < 10 lux / bright > 50 lux | (two-level hysteresis) | 10 s | `light_change` history only (no alarm) | Light context for the caregiver; not a safety condition. |
| Proximity obstruction | PS ≥ 600 counts | PS < 300 | 5 s | `obstruction` start/end; placement tick | Lab 4 measured hand-over-sensor ≈ 1023, away 0–10 counts; thresholds are re-measured at the first sensor session. Means "sensor covered / monitor misplaced", **not** infant presence (PDF p. 3). |
| Device moved | tilt ≥ 20° from reference | new pose stable 5 s | — | `device_moved` point event | IMU detects the **monitor** being moved or knocked over, never infant movement or breathing (PDF p. 3, p. 6). |
| Cry | window probability ≥ θ (θ fixed on the validation set, then frozen) | 5 consecutive negative windows | 2 of last 3 one-second windows | `cry` start (confidence) / end; CRY alarm (300 ms on/off) | k-of-n confirmation suppresses isolated false windows; θ is chosen on validation data only. |
| Cry repeat suppression | new episode < 60 s after the previous start | — | — | no new event/alarm | prevents alarm flooding; backend additionally merges cry alerts within 60 s. |
| Sensor fault | 3 consecutive failed reads | first good read | — | `sensor_fault` start/end; FAULT alarm (double beep / 3 s) | an unreadable sensor is a defined fault, never "normal" (PDF p. 6). |
| Stale value | no good read for 3 sample periods | next good read | — | value sent as `null` with quality `stale` | unknown ≠ normal. |
| Audio fault | codec/I2S error or > 20 % lost windows in 60 s | recovery | — | `audio_fault` | cry detection unavailable must be visible. |
| Device offline (backend) | no telemetry for 30 s | next telemetry | — | `offline` alert (one per outage) | backend `[alerts] offline_after_s`. |
| App stale display | data age > 20 s | fresh data | — | app shows STALE | 4 missed 5 s reports. |

**Acknowledgement.** The DOWN key (or the app) acknowledges all currently
sounding alarms: the buzzer stops, LEDs keep showing the active condition, and a
`local_ack` event (with the acknowledged event's `seq`) is sent. A *new* episode
(new start) re-arms the alarm for that kind. App acknowledgements reach the device
as `pending_acks` and are confirmed back through `acks_applied`.
