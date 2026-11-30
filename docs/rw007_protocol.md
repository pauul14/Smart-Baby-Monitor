# RW007 interface and networking selection

Source studied: `RT-Thread-packages/rw007` commit `94df57f856bc2e8661022a379aa1c3d6a3bc5149`
(2025-10-16), Apache-2.0. Files: `src/spi_wifi_rw007.c`, `inc/spi_wifi_rw007.h`,
`example/rw007_stm32_port.c`. RT-Thread structure layouts from
`components/drivers/wlan/wlan_dev.h` (v4.1.1; identical `rt_wlan_info` layout on master
`dev_wlan.h`). The package depends on RT-Thread (rt_spi, rt_event, rt_mempool,
rt_wlan framework), so it **cannot be used unchanged**; only the wire protocol is
re-implemented for STM32 HAL + FreeRTOS, with attribution.

## Board wiring (schematic sheet 10, U12)

| RW007 pin | net | MCU |
|---|---|---|
| nRST (2) | WIFI_RST | PG15 |
| INT/BUSY (5) | WIFI_INT | PG11 |
| nCS/BOOT1 (14) | WIFI_SPI_CS | PF10 (GPIO_SPI2_CS1) |
| CLK/RX/BOOT0 (11) | WIFI_SPI_CLK | PB13 SPI2_SCK |
| MOSI/TX (12) | WIFI_SPI_MOSI | PC3 SPI2_MOSI |
| MISO (15) | WIFI_SPI_MISO | PC2 SPI2_MISO |

SPI2 is shared with the W25Q64 (CS PB12) → one mutex owns SPI2.
UART/AT mode would need the module's TX/RX on an MCU UART; here those pins are
SPI2 signals, so **SPI mode is the only usable mode**.

## Boot sequence (vendor port example)

1. INT/BUSY input with pull-down; nRST low; CS high (BOOT1=1) and SCK idle low
   (BOOT0=0, SPI mode 0) select SPI mode at reset.
2. Wait 100 ms, release nRST.
3. Wait until INT/BUSY reads high (module ready), then 200 ms.
4. Switch INT/BUSY to pull-up and enable a falling-edge interrupt.

## Transfer protocol (one exchange, SPI mode 0, MSB first, ≤ 30 MHz; vendor default 15 MHz)

All multi-byte fields little-endian.

- **Master request** (16 B): `reserve1(u8) | flag:4 type:4 (u8) | reserve2(u16) | seq(u16) | M2S_len(u16) | magic1 0x67452301 | magic2 0xEFCDAB89`.
  `flag bit0 = MRDY` (master has a receive buffer). `type`: 1 = cmd phase, 2 = data phase.
- **Slave response** (16 B, clocked in simultaneously): `reserve1 | flag:4 type:4 | slave_rx_buf:4 slave_tx_buf:4 | reserve2 | seq | S2M_len | magic1 0x98BADCFE | magic2 0x10325476`.
  `flag bit0 = SRDY`; type 3 = slave cmd phase, 4 = slave data phase.

Sequence per exchange:
1. CS low; full-duplex 16 B (cmd phase). Keep CS low (vendor keeps CS asserted
   until stage 2 completes); check slave magic and type 3.
2. Wait for INT falling edge (timeout 100 ticks in vendor code).
3. Full-duplex 16 B again with `type = 2`; check magic, seq echo, type 4.
4. Length = max(M2S_len if SRDY, S2M_len) rounded up to 4; full-duplex data
   transfer; CS high.
5. Wait for INT again (end of data). If `slave_tx_buf > 0` the module has more
   data → repeat immediately.

Data packet: `data_len(u32) | data_type(u32) | buffer[≤1520]`. Types:
1 STA Ethernet frame, 2 AP frame, 3 promiscuous, 4 CMD, 5 RESP, 6 CB (event), 7 BLE.

Command payload: `cmd(u32) | len(u32) | value…`; response: `cmd | len | result(i32) | value…`.
Commands used: 0 INIT, 1 SET_MODE (u32 1 = station), 2 MAC_GET, 5 GET_VSR, 7 JOIN, 9 DISCONNECT, 13 GET_RSSI.
JOIN value = `struct rt_wlan_info` (security u32, band u32 = 1 (2.4 GHz),
datarate u32, channel i16, rssi i16, ssid{len u8, val[33]}, bssid[6], hidden u8)
followed by `passwd[33]` (RT_WLAN_PASSWORD_MAX_LENGTH 32 + 1); security
`SECURITY_WPA2_AES_PSK = 0x00400004`. Exact padding is checked by
`static_assert` against an offsets table in the port.
Events (type 6, `cmd` field): 1 CONNECT, 2 CONNECT_FAIL, 3 DISCONNECT, 9 SCAN_REPORT, 10 SCAN_DONE.

## Capabilities (verified from code, not assumed)

| capability | RW007 SPI mode | consequence |
|---|---|---|
| AT commands | none | not ESP-style |
| TCP/IP stack | none on module (raw Ethernet frames) | lwIP on the STM32 |
| TLS offload | none | mbedTLS on the STM32 |
| WPA2-PSK station join | yes (command 7) | credentials from ignored local config |

## Selected transport

HTTPS/1.1 over TLS 1.2 (mbedTLS through lwIP `altcp_tls`), one keep-alive
connection to the laptop backend; JSON bodies; `Authorization: Bearer <device token>`.
Rejected: MQTT (needs a broker install and the same TLS work), plaintext HTTP
with HMAC (integrity only, no confidentiality — not called secure).
