# Firmware task and synchronisation design (`env:main`)

STM32F407 @ 168 MHz, FreeRTOS V10.3.1 (1 kHz tick, preemptive, heap_4 48 KB in CCM).

## Tasks

| task | prio | trigger / period | work | stack (words) |
|---|---|---|---|---|
| audio | 6 | DMA half-transfer notification every 16 ms | copy mic channel, streaming features, model per 1.024 s window → `MSG_CRY_WIN` | 512 |
| sensor | 5 | `vTaskDelayUntil` 100 ms | IMU each tick (tilt/moved), AP3216C 500 ms, AHT21 2 s (trigger + fetch 100 ms later), `MSG_ENV` 1 s | 512 |
| monitor | 4 | `g_mon_q` (100 ms timeout) | thresholds/hysteresis, cry confirmation, alarms, keys, events, readings every 5 s, state snapshot | 640 |
| ui | 3 | `vTaskDelayUntil` 20 ms | buzzer pattern, LEDs; LCD every 500 ms | 512 |
| net | 2 | 5 s | JSON batch from the retention queue; HTTPS when `BM_WITH_NET` | 768 |
| health | 1 | 10 s | heap, stack HWM, CPU %, timing maxima, drops | 512 |
| timer service | 6 | — | FreeRTOS internal | 256 |

Rate-monotonic ordering: shortest deadline (audio half, 16 ms) highest. Logging
uses a mutex around a polled UART; only priority ≤ 4 tasks log in steady state, so
the audio and sensor loops never wait on the console (feature dumps are moved to
the health task for this reason).

## Inter-task communication

| object | type | producer → consumer | why |
|---|---|---|---|
| DMA ISR → audio | direct-to-task notification (counting) | ISR → audio | lightest ISR→task signal; count > 1 detects lost halves |
| `g_mon_q` (32 × `mon_msg_t`) | queue | sensor, audio, net, key ISR → monitor | single owner of all monitoring logic → no shared mutable logic state |
| `g_state` + `g_state_mtx` | mutex-protected snapshot | monitor → ui, net, health | consistent copy for display/telemetry |
| `g_evq` + `g_evq_mtx` | mutex-protected retention queue | monitor (push), net (read/confirm) | records survive Wi-Fi loss until the backend confirms |
| I2C2 mutex | mutex (priority inheritance) | sensor, audio (codec init) | shared bus |
| SPI2 mutex | mutex | net (RW007), flash | shared bus |
| console mutex | mutex | all loggers | whole-line output |
| RW007 INT ISR → net | task notification bit | ISR → net | wake the single RW007 owner |

ISR priorities (NVIC group 4; ≥ 5 may use FromISR): TIM6 HAL tick 3 (no RTOS
calls), audio DMA 5, RW007 INT 6, keys 8 (40 ms debounce in the ISR, then
queue). Queue-full conditions are counted (`monq_drops`, `evq_drop_*`) and
reported, never silent.

## Measurements reported on the console (evidence lines)
`#HEALTH` (every 10 s): heap free/min, monitor-queue drops, retention drops,
audio halves/overruns/DMA errors, audio work max µs, audio and sensor period
max µs, sensor lateness max µs, UI period/work max, I2C error/recovery counts.
`#TASK,<name>,prio,hwm,cpu_pct` per task. `#WIN` per audio window (probability,
level, validity, processing µs). `#EVT`, `#READ`, `#KEY`, `#TEL`, `#ACK`.

## Fault handling
- Sensor: 3 consecutive failures → quality FAULT, `sensor_fault` event, fault
  alarm; re-init every 10 s; recovers automatically. Values never shown/sent as
  normal while not OK (`null` + quality).
- I2C bus errors: 9-clock bus recovery + peripheral re-init (ported, Lab 4).
- Audio: no DMA activity for 200 ms or > 20 % invalid windows → `audio_fault`.
- Network: offline is a defined state (UI "OFFLINE", records retained,
  oldest readings dropped first); backend raises "device offline" after 30 s.
- CPU faults/stack overflow/malloc failure: `#FATAL` line, red LED, halt.
  Watchdog policy is decided at integration (an IWDG reset is a hardware
  action that needs its own approval).
