/*
 * rw007.h - RW007 Wi-Fi module, SPI mode, for STM32 HAL + FreeRTOS.
 *
 * Wire protocol re-implemented from RT-Thread-packages/rw007 (Apache-2.0, commit
 * 94df57f, src/spi_wifi_rw007.c); see docs/rw007_protocol.md. No RT-Thread code
 * or API is used. The module is a WLAN NIC: it carries Ethernet frames and a small
 * command set; TCP/IP and TLS run on the MCU.
 *
 * Threading: single owner. Only the network task calls rw007_* (after rw007_init
 * with its own task handle). The INT/BUSY falling edge ISR only sets a task
 * notification bit. SPI2 is shared with the W25Q64 and taken via spi2_lock().
 */
#ifndef BM_RW007_H
#define BM_RW007_H

#include <stdbool.h>
#include <stdint.h>
#include "FreeRTOS.h"
#include "task.h"

#define RW007_MAX_DATA      1520u
#define RW007_NOTIFY_INT    (1u << 0)      /* task notification bit used by the ISR */

typedef enum {
    RW007_DT_STA_ETH = 1, RW007_DT_AP_ETH, RW007_DT_PROMISC, RW007_DT_CMD, RW007_DT_RESP, RW007_DT_CB, RW007_DT_BLE
} rw007_data_type_t;

typedef enum {
    RW007_CMD_INIT = 0, RW007_CMD_SET_MODE = 1, RW007_CMD_MAC_GET = 2, RW007_CMD_GET_SN = 4, RW007_CMD_GET_VSR = 5,
    RW007_CMD_JOIN = 7, RW007_CMD_DISCONNECT = 9, RW007_CMD_GET_RSSI = 13
} rw007_cmd_t;

typedef enum {
    RW007_EVT_INIT_DONE = 0, RW007_EVT_CONNECT = 1, RW007_EVT_CONNECT_FAIL = 2, RW007_EVT_DISCONNECT = 3
} rw007_event_t;

typedef struct {
    uint32_t exchanges, stage1_err, stage2_err, int_timeouts, tx_frames, rx_frames, rx_events, dropped_rx;
} rw007_stats_t;

/* Callbacks invoked in the owner task context during rw007_poll()/rw007_command(). */
typedef void (*rw007_eth_cb)(const uint8_t *frame, uint32_t len);
typedef void (*rw007_evt_cb)(uint32_t event);

extern rw007_stats_t g_rw007_stats;

/* Reset the module into SPI mode and wait for ready. Returns false on timeout. */
bool rw007_init(TaskHandle_t owner, rw007_eth_cb on_eth, rw007_evt_cb on_evt);
/* Synchronous command: returns the module's result (0 = OK) or a negative transport
 * error; up to *resp_len bytes of the response value are copied to resp. */
int rw007_command(rw007_cmd_t cmd, const void *param, uint32_t param_len, void *resp, uint32_t *resp_len,
                  uint32_t timeout_ms);
/* Queue one Ethernet frame for transmission (sent in the next exchange). */
bool rw007_send_eth(const uint8_t *frame, uint32_t len);
/* Service the link: waits up to wait_ms for INT or pending TX, performs exchanges
 * and dispatches received frames/events. */
void rw007_poll(uint32_t wait_ms);
/* Station join with WPA2-PSK (AES). ssid <= 32 bytes, pass <= 32 bytes. */
int rw007_join_wpa2(const char *ssid, const char *pass, uint32_t timeout_ms);
int rw007_get_rssi(void);   /* dBm, 0 if unknown */

#endif
