# Architecture and key decisions

Educational classroom prototype only. Not a medical or safety-certified infant
monitor; it cannot replace direct adult supervision (PDF p. 6).

## Data flow

```
 ES8388 + mic M1 ──I2S3 DMA──► audio task: 1 s windows → log-mel features → cry model
 AHT21 / AP3216C / ICM20608 ─► sensor task (I2C, periodic)          │
                                    │ readings (queue)              │ cry windows (queue)
                                    ▼                               ▼
                              monitor task: thresholds, hysteresis, confirmation,
                              alarm suppression, event creation (seq, uptime, boot_id)
                               │ events/readings ─► event queue + RAM retention ring
                               │ state ──────────► ui task: LCD, LEDs, buzzer, keys (ack/mute)
                               ▼
                         net task (owns RW007 SPI driver, lwIP raw API, mbedTLS)
                               │ HTTPS POST /api/v1/device/telemetry (bearer token, TLS 1.2,
                               │ server cert checked against a pinned local CA)
                               ▼
     Laptop backend (FastAPI + SQLite): validate, de-duplicate, store, derive alerts
     (debounce), device-offline fault, time sync in responses, pending acks to device
                               ▲
                               │ HTTPS GET/POST /api/v1/... (app token)
     Android app: status, stale indication, notifications (foreground monitoring
     service polling), history, acknowledgement, alert-settings view
```

## Decisions (with evidence)

| # | Decision | Why (evidence) | Status |
|---|---|---|---|
| D1 | PlatformIO `framework = stm32cube`, FreeRTOS V10.3.1 vendored from STM32CubeF4 1.28.1, custom board manifest | PDF p. 2; package versions in `docs/dependency_versions.md` | done (builds) |
| D2 | RW007 in **SPI mode** driven by a new HAL port of the vendor SPI framing; **lwIP 2.1.2** (Cube package) on the MCU; RW007 only moves Ethernet frames | Vendor driver `spi_wifi_rw007.c` (Apache-2.0): frames `DATA_TYPE_STA_ETH_DATA`, commands INIT/SET_MODE/JOIN/MAC_GET/GET_VSR; no AT command set and no TCP/TLS offload exists in SPI mode. Board wires RW007 only to SPI2 + INT + RST (schematic sheet 10), so UART/AT mode is not reachable. See `docs/rw007_protocol.md` | done: on the board since HW-03 (versions superseded: **lwIP 2.2.1**, see `docs/dependency_versions.md`) |
| D3 | **HTTPS (TLS 1.2, mbedTLS 2.16.2 on MCU)** to the local backend; per-device bearer token; server certificate validated against a pinned private CA (SAN = laptop LAN IP) | PDF p. 5 requires authentication + transport protection; no MQTT broker is installed (Mosquitto absent), FastAPI serves HTTPS directly; MCU has a hardware RNG for TLS entropy. Certificate *validity dates* cannot be checked before the device has trusted time (no RTC battery assumed) — chain + host checks still enforced; documented limitation | done: on the board since HW-03 with **Mbed TLS 3.6.8** (`docs/tls_selection.md` supersedes 2.16.2) |
| D4 | **On-device cry inference** (log-mel features + small model) — to be confirmed by measured RAM/CPU on the board; backend receives only event metadata + confidence (no audio) | Keeps cry alarms working during Wi-Fi loss (PDF p. 4–5 resilience), minimal bandwidth, best privacy (PDF p. 4 "no continuous identifiable audio"). Fallback if measurements fail: send compact log-mel features to backend | done: measured 4.23 ms per 1.024 s window, 0 overruns (HW-06); fallback not needed |
| D5 | Audio: ES8388 ADC via I2S3 full-duplex (SPI3 master TX with MCLK, I2S3ext RX), 16 kHz, 16-bit, DMA circular double buffer in SRAM (not CCM) | Schematic sheet 9: ADCDAT → I2S3_ext_SD (PB4); MCLK from PC7; ES8388 slave mode | done: M1 fitted (HW-03), classifier reads the LEFT slot = M1 since HW-04 (F4), response verified HW-05 |
| D6 | Events retained in a RAM ring during Wi-Fi loss (survive outages, not power loss). Optional W25Q64 persistence only after a separate storage approval | PDF p. 3 "if enabled"; external flash writes are gated | done: outages HW-05/HW-06 without event loss; 64 items lost at power-off (HW-03 J), no persistence enabled |
| D7 | Timestamps: device sends `boot_id`, `seq`, `uptime_ms` and, after first sync, `epoch_ms` (offset from backend `server_time_ms` in each response); backend reconstructs capture time for pre-sync events from the boot's uptime↔server-time mapping | Avoids RTC/backup-domain writes; explicit uncertainty documented in `docs/timing_and_clocks.md` | done: outage events stored with reconstructed capture time (HW-05/06 R6) |
| D8 | Backend: Python 3.11 FastAPI + stdlib `sqlite3`, uvicorn TLS on the LAN; no cloud, no public tunnel | PDF p. 5 permits local server; prompt forbids cloud/tunnels without approval | done |
| D9 | Android (Kotlin, min SDK to be set after the phone's Android version is known): foreground "monitoring" service polls the backend; system notifications for new alerts; no FCM | No cloud notification service allowed; behaviour after force-stop is explicitly unsupported | done: minSdk 26, APK installed on the Realme 5 (Android 10), used in HW-03…06 |

## Inference placement trade-off

| metric | on-device (planned) | backend features | backend raw audio |
|---|---|---|---|
| RAM on MCU | DMA 2×2 KB + frame/feature buffers + model (est. < 24 KB) | similar minus model | larger buffers |
| uplink | ~0.2 KB per event | ~1.3 KB/s continuous | 32 KB/s continuous |
| works offline | yes | no | no |
| privacy | no audio leaves device | features only | identifiable audio |
| measured feature + inference time (DWT, HW-06) | 4,226 µs median / 4,231 µs max per 1.024 s window | | |
| audio overruns under network load (HW-06) | 0 in 83,175 DMA halves | | |
