# Diagrams (Mermaid — rendered by GitHub / VS Code Markdown preview)

All facts come from the source: pins `src/bsp/board_pins.h`, tasks `src/app/`, protocol `backend/app/main.py`.

## 1. System architecture
```mermaid
flowchart LR
  subgraph Board["RT-Spark (STM32F407ZGT6, FreeRTOS)"]
    MIC["Onboard mic M1 → ES8388 codec"] -->|I2S3 DMA 16 kHz| AUD["task_audio (prio 6)<br/>BMFEAT1 features + MLP"]
    SEN["AHT21 (soft-I2C) · AP3216C · ICM-20608 (I2C2)"] --> SENT["task_sensor (prio 5)"]
    AUD -->|g_mon_q| MON["task_monitor (prio 4)<br/>thresholds · cry 2-of-3 · alarms · events"]
    SENT -->|g_mon_q| MON
    KEYS["Keys UP/DOWN/LEFT/RIGHT"] --> MON
    MON -->|g_state (mutex)| UI["task_ui (prio 3)<br/>LCD · LEDs · buzzer"]
    MON -->|retention queue g_evq| NET["task_net (prio 2)"]
    HEALTH["task_health (prio 1)<br/>#ID · #HEALTH · #NETSTAT"]
  end
  NET -->|SPI2| RW["RW007 Wi-Fi (2.4 GHz)"]
  RW -->|"HTTPS (TLS 1.2, pinned private CA, IP SAN)"| BE["Laptop backend<br/>FastAPI + SQLite :8443"]
  BE -->|"HTTPS polling (app token)"| APP["Android app (Realme 5)<br/>status · history · notifications · ack"]
  APP -->|ack| BE -->|pending_acks in response| NET
```

## 2. Crying → phone notification (sequence)
```mermaid
sequenceDiagram
  participant M as Mic/ES8388
  participant A as task_audio
  participant Mo as task_monitor
  participant N as task_net (RW007/lwIP/TLS)
  participant B as Backend
  participant P as Android app
  M->>A: 1.024 s window (I2S DMA halves)
  A->>A: BMFEAT1 72 features → MLP p(cry)
  A->>Mo: cry_msg(p, valid)
  Mo->>Mo: p ≥ 0.94 in 2 of last 3 windows → CRY start event, alarm (buzzer gated by mute in test images)
  Mo->>N: event into retention queue
  N->>B: POST /api/v1/device/telemetry (HTTPS) — retried until confirmed
  B->>B: store event, create/merge alert (60 s)
  P->>B: GET /api/v1/alerts (foreground service polling)
  B-->>P: new alert → system notification "Possible baby crying detected"
  P->>B: POST /api/v1/alerts/{id}/ack · /api/v1/deliveries
  B-->>N: pending_acks in next response → #ACK,remote on the board
```

## 3. Cry classifier pipeline (offline → device)
```mermaid
flowchart LR
  D["Licensed datasets<br/>ESC-50 · donateacry · Mini LibriSpeech · librosa music · synthetic silence"] --> S["make_splits.py<br/>group-disjoint train/val/test"]
  S --> F["build_features.py<br/>firmware feature extractor (BMFEAT1)<br/>+ device-like augmentation (train)"]
  F --> T["train.py<br/>select on VALIDATION only"]
  T --> E["export → src/audio/cry_model_data.h<br/>C/Python parity tests"]
  E --> Z["freeze.py (hashes)"]
  Z --> O["evaluate_test.py — ONCE (offline test)"]
  Z --> H["on-device E1/E2 with the frozen image"]
```

## 4. Pin map (from `src/bsp/board_pins.h`, schematic HW1.1)
```mermaid
flowchart TB
  MCU["STM32F407ZGT6"]
  MCU ---|"PA9/PA10 USART1"| CON["ST-LINK VCP console 115200"]
  MCU ---|"PF12 / PF11"| LED["LED R / LED B"]
  MCU ---|"PB0"| BUZ["Buzzer BUZ1"]
  MCU ---|"PC5 UP · PC1 DOWN · PC0 LEFT · PC4 RIGHT"| KEY["Keys"]
  MCU ---|"PF1 SCL · PF0 SDA (I2C2)"| I2C["ICM-20608 0x68 · AP3216C 0x1E · ES8388 0x10"]
  MCU ---|"PE0 SCL · PE1 SDA (soft I2C)"| AHT["AHT21 0x38"]
  MCU ---|"PC7 MCK · PB3 CK · PA15 WS · PB5 SD · PB4 ext_SD (I2S3)"| COD["ES8388 audio"]
  MCU ---|"PB13 SCK · PC2 MISO · PC3 MOSI (SPI2)"| SPI["RW007 (CS PF10, INT PG11, RST PG15) · W25Q64 (CS PB12, unused)"]
  MCU ---|"FSMC 0x6803FFFE/0x68040000 · RST PD3 · BL PF9"| LCD["LCD (FSMC, 240 px wide)"]
```

## 5. Hardware approval gate
```mermaid
flowchart LR
  P["prepare_image.py<br/>hash + sector map → prepared_&lt;batch&gt;.json"] --> R["User reviews batch document"]
  R -->|explicit approval| U["pio run -t upload"]
  U --> G{"upload_guard.py<br/>G1 batch/env · G2 fresh preflight profile · G3 ELF = pinned hash"}
  G -->|all pass| F["OpenOCD program + verify"]
  G -->|any fails| X["UPLOAD REFUSED (recorded)"]
```
