/*
 * rw007.c - RW007 SPI-mode driver (see rw007.h and docs/rw007_protocol.md).
 *
 * Exchange (one "transfer" in the vendor driver):
 *   stage 1: CS low, 16-byte master request (type 1, MRDY, seq, M2S_len) clocked
 *            against the slave response (expect magic + type 3); CS high.
 *            Clear stale INT, wait for INT (<= 100 ms).
 *   stage 2: CS low, 16-byte request (type 2) -> slave response (magic, seq echo,
 *            type 4, SRDY, S2M_len, slave_tx_buf); then the data phase of
 *            max(M2S_len if SRDY, S2M_len) bytes rounded up to 4, full duplex; CS high.
 *            Wait for INT again (end of data). slave_tx_buf > 0 -> module has more.
 */
#include "rw007.h"
#include "board_io.h"
#include "board_pins.h"
#include "bsp.h"
#include "spi_flash.h"
#include <string.h>

#define MASTER_MAGIC1 0x67452301u
#define MASTER_MAGIC2 0xEFCDAB89u
#define SLAVE_MAGIC1  0x98BADCFEu
#define SLAVE_MAGIC2  0x10325476u
#define PKT_HDR       8u                              /* data_len u32 + data_type u32 */
#define PKT_MAX       (PKT_HDR + RW007_MAX_DATA)      /* 1528, multiple of 4 */
#define INT_TIMEOUT_MS 100u

/* RT-Thread rt_wlan_info layout (wlan_dev.h v4.1.1 == master dev_wlan.h) + password */
typedef struct {
    uint32_t security;
    uint32_t band;
    uint32_t datarate;
    int16_t channel;
    int16_t rssi;
    uint8_t ssid_len;
    uint8_t ssid[33];
    uint8_t bssid[6];
    uint8_t hidden;
} rtw_info_t;
typedef struct {
    rtw_info_t info;
    char passwd[33];
} rtw_ap_value_t;
_Static_assert(offsetof(rtw_info_t, ssid_len) == 16, "rt_wlan_info layout");
_Static_assert(offsetof(rtw_info_t, bssid) == 50, "rt_wlan_info layout");
_Static_assert(sizeof(rtw_info_t) == 60, "rt_wlan_info size");
_Static_assert(sizeof(rtw_ap_value_t) == 96, "rw007_ap_info_value size");
#define SECURITY_WPA2_AES_PSK 0x00400004u

rw007_stats_t g_rw007_stats;
static TaskHandle_t s_owner;
static rw007_eth_cb s_on_eth;
static rw007_evt_cb s_on_evt;
static uint16_t s_seq;
static uint8_t s_tx[PKT_MAX] __attribute__((aligned(4)));
static uint8_t s_rx[PKT_MAX] __attribute__((aligned(4)));
static uint32_t s_tx_len;                  /* 0 = nothing queued */
static int32_t s_wait_cmd = -1;            /* command whose response is awaited */
static bool s_resp_ready;
static int32_t s_resp_result;
static uint8_t s_resp_val[128];
static uint32_t s_resp_len;

static inline void put16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static inline void put32(uint8_t *p, uint32_t v) { for (int i = 0; i < 4; i++) p[i] = (uint8_t)(v >> (8 * i)); }
static inline uint16_t get16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static inline uint32_t get32(const uint8_t *p) { return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }

static inline void cs(bool low) { HAL_GPIO_WritePin(WIFI_CS_PORT, WIFI_CS_PIN, low ? GPIO_PIN_RESET : GPIO_PIN_SET); }

void app_wifi_int_isr(void)
{
    BaseType_t woken = pdFALSE;
    if (s_owner) xTaskNotifyFromISR(s_owner, RW007_NOTIFY_INT, eSetBits, &woken);
    portYIELD_FROM_ISR(woken);
}

static void clear_int(void)
{
    uint32_t v;
    (void)xTaskNotifyWait(0, RW007_NOTIFY_INT, &v, 0);
}

static bool wait_int(uint32_t ms)
{
    uint32_t v = 0;
    if (xTaskNotifyWait(0, RW007_NOTIFY_INT, &v, pdMS_TO_TICKS(ms)) == pdTRUE && (v & RW007_NOTIFY_INT)) return true;
    g_rw007_stats.int_timeouts++;
    return false;
}

static void dispatch(void)
{
    uint32_t len = get32(s_rx), type = get32(s_rx + 4);
    if (len > RW007_MAX_DATA) { g_rw007_stats.dropped_rx++; return; }
    const uint8_t *b = s_rx + PKT_HDR;
    if (type == RW007_DT_STA_ETH) {
        g_rw007_stats.rx_frames++;
        if (s_on_eth) s_on_eth(b, len);
    } else if (type == RW007_DT_CB && len >= 4) {
        g_rw007_stats.rx_events++;
        if (s_on_evt) s_on_evt(get32(b));
    } else if (type == RW007_DT_RESP && len >= 12) {
        uint32_t cmd = get32(b), vlen = get32(b + 4);
        if ((int32_t)cmd == s_wait_cmd) {
            s_resp_result = (int32_t)get32(b + 8);
            uint32_t avail = len - 12u;          /* bytes actually present after cmd/len/result */
            uint32_t n = vlen < avail ? vlen : avail;
            s_resp_len = n < sizeof s_resp_val ? n : (uint32_t)sizeof s_resp_val;
            memcpy(s_resp_val, b + 12, s_resp_len);
            s_resp_ready = true;
        }
    } else {
        g_rw007_stats.dropped_rx++;
    }
}

/* returns -1 error, 0 done, 1 module has more data */
static int exchange(void)
{
    uint8_t req[16], resp[16];
    uint16_t seq = s_seq = (uint16_t)(s_seq >= 65533u ? 1u : s_seq + 1u);
    uint16_t m2s = (uint16_t)(s_tx_len ? s_tx_len : 0u);
    memset(req, 0, sizeof req);
    req[1] = (uint8_t)((1u << 4) | 0x01u);            /* type = master cmd phase, flag = MRDY */
    put16(req + 4, seq);
    put16(req + 6, m2s);
    put32(req + 8, MASTER_MAGIC1);
    put32(req + 12, MASTER_MAGIC2);
    g_rw007_stats.exchanges++;

    if (!spi2_lock(200)) return -1;
    cs(true);
    bool ok = spi2_transfer(req, resp, 16);
    cs(false);
    spi2_unlock();
    clear_int();
    if (!ok || get32(resp + 8) != SLAVE_MAGIC1 || get32(resp + 12) != SLAVE_MAGIC2 || (resp[1] >> 4) != 3u) {
        g_rw007_stats.stage1_err++;
        vTaskDelay(1);
        return -1;
    }
    (void)wait_int(INT_TIMEOUT_MS);

    req[1] = (uint8_t)((2u << 4) | 0x01u);            /* master data phase */
    if (!spi2_lock(200)) return -1;
    cs(true);
    ok = spi2_transfer(req, resp, 16);
    if (!ok || get32(resp + 8) != SLAVE_MAGIC1 || get32(resp + 12) != SLAVE_MAGIC2 || get16(resp + 4) != seq ||
        (resp[1] >> 4) != 4u) {
        cs(false);
        spi2_unlock();
        g_rw007_stats.stage2_err++;
        vTaskDelay(1);
        return -1;
    }
    bool srdy = resp[1] & 0x01u;
    uint32_t s2m = get16(resp + 6);
    uint8_t slave_tx_buf = (uint8_t)(resp[2] >> 4);
    if (s2m > PKT_MAX) s2m = 0;
    uint32_t n = srdy ? m2s : 0u;
    if (s2m > n) n = s2m;
    n = (n + 3u) & ~3u;
    if (n) {
        if (srdy && m2s) memset(s_tx + m2s, 0, (n > m2s ? n - m2s : 0));
        ok = spi2_transfer(srdy && m2s ? s_tx : NULL, s2m ? s_rx : NULL, (uint16_t)n);
    }
    cs(false);
    spi2_unlock();
    if (m2s) {
        if (srdy && ok) g_rw007_stats.tx_frames++;
        s_tx_len = 0;                                 /* sent or dropped (vendor behaviour); TCP retransmits */
    }
    if (ok && s2m) dispatch();
    (void)wait_int(INT_TIMEOUT_MS);
    return slave_tx_buf > 0 ? 1 : 0;
}

void rw007_poll(uint32_t wait_ms)
{
    uint32_t v = 0;
    bool kick = s_tx_len != 0;
    if (!kick) kick = xTaskNotifyWait(0, RW007_NOTIFY_INT, &v, pdMS_TO_TICKS(wait_ms)) == pdTRUE;
    if (!kick) return;
    int r, extra = 1, guard = 16;
    do {
        r = exchange();
        if (r == 0 && extra-- > 0) r = 1;            /* vendor: one more read after a successful exchange */
    } while (r == 1 && --guard > 0);
}

bool rw007_send_eth(const uint8_t *frame, uint32_t len)
{
    if (len == 0 || len > RW007_MAX_DATA) return false;
    if (s_tx_len) rw007_poll(0);                      /* flush the previous frame first */
    if (s_tx_len) return false;
    put32(s_tx, len);
    put32(s_tx + 4, RW007_DT_STA_ETH);
    memcpy(s_tx + PKT_HDR, frame, len);
    s_tx_len = PKT_HDR + len;
    return true;
}

int rw007_command(rw007_cmd_t cmd, const void *param, uint32_t param_len, void *resp, uint32_t *resp_len,
                  uint32_t timeout_ms)
{
    if (param_len > RW007_MAX_DATA - 8u) return -2;
    while (s_tx_len) rw007_poll(10);
    put32(s_tx, 8u + param_len);
    put32(s_tx + 4, RW007_DT_CMD);
    put32(s_tx + 8, (uint32_t)cmd);
    put32(s_tx + 12, param_len);
    if (param_len) memcpy(s_tx + 16, param, param_len);
    s_tx_len = PKT_HDR + 8u + param_len;
    s_wait_cmd = (int32_t)cmd;
    s_resp_ready = false;
    uint32_t t0 = bm_time_ms();
    while (!s_resp_ready && (uint32_t)(bm_time_ms() - t0) < timeout_ms) rw007_poll(50);
    s_wait_cmd = -1;
    if (!s_resp_ready) return -1;
    if (resp && resp_len) {
        uint32_t n = s_resp_len < *resp_len ? s_resp_len : *resp_len;
        memcpy(resp, s_resp_val, n);
        *resp_len = n;
    }
    return (int)s_resp_result;
}

bool rw007_init(TaskHandle_t owner, rw007_eth_cb on_eth, rw007_evt_cb on_evt)
{
    s_owner = owner;
    s_on_eth = on_eth;
    s_on_evt = on_evt;
    spi2_init();                      /* SPI2 mode 0 (SCK idles low = BOOT0 strap), both chip selects high */
    spi2_rtos_init();
    GPIO_InitTypeDef g = {0};
    __HAL_RCC_GPIOG_CLK_ENABLE();
    wifi_int_irq_init(false);
    g.Pin = WIFI_INT_PIN;
    g.Mode = GPIO_MODE_INPUT;
    g.Pull = GPIO_PULLDOWN;
    HAL_GPIO_Init(WIFI_INT_PORT, &g);
    g.Pin = WIFI_RST_PIN;
    g.Mode = GPIO_MODE_OUTPUT_PP;
    g.Pull = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_WritePin(WIFI_RST_PORT, WIFI_RST_PIN, GPIO_PIN_RESET);
    HAL_GPIO_Init(WIFI_RST_PORT, &g);
    cs(false);                        /* nCS/BOOT1 high during reset = SPI mode */
    vTaskDelay(pdMS_TO_TICKS(100));
    HAL_GPIO_WritePin(WIFI_RST_PORT, WIFI_RST_PIN, GPIO_PIN_SET);
    uint32_t t0 = bm_time_ms();
    while (HAL_GPIO_ReadPin(WIFI_INT_PORT, WIFI_INT_PIN) == GPIO_PIN_RESET) {
        if ((uint32_t)(bm_time_ms() - t0) > 3000u) return false;
        vTaskDelay(pdMS_TO_TICKS(5));
    }
    vTaskDelay(pdMS_TO_TICKS(200));
    clear_int();
    wifi_int_irq_init(true);          /* pull-up, falling edge */
    return true;
}

int rw007_join_wpa2(const char *ssid, const char *pass, uint32_t timeout_ms)
{
    rtw_ap_value_t v;
    memset(&v, 0, sizeof v);
    size_t sl = strlen(ssid), pl = strlen(pass);
    if (sl == 0 || sl > 32 || pl > 32) return -3;
    v.info.security = SECURITY_WPA2_AES_PSK;
    v.info.band = 1;                  /* RT_802_11_BAND_2_4GHZ */
    v.info.channel = -1;              /* unknown: module scans */
    v.info.ssid_len = (uint8_t)sl;
    memcpy(v.info.ssid, ssid, sl);
    memcpy(v.passwd, pass, pl);
    return rw007_command(RW007_CMD_JOIN, &v, sizeof v, NULL, NULL, timeout_ms);
}

int rw007_get_rssi(void)
{
    int32_t rssi = 0;
    uint32_t n = sizeof rssi;
    if (rw007_command(RW007_CMD_GET_RSSI, NULL, 0, &rssi, &n, 1000) != 0 || n < 4) return 0;
    return rssi < 0 && rssi > -127 ? (int)rssi : 0;
}
