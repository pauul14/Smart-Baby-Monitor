/*
 * net_port.c - board glue for lwIP 2.2.1 (NO_SYS) and Mbed TLS 3.6.8:
 *   - lwIP netif over the RW007 (Ethernet frames via rw007_send_eth / rx callback)
 *   - Wi-Fi bring-up state machine: reset -> INIT -> station -> join -> DHCP
 *   - sys_now(), LWIP_RAND (STM32 TRNG), lwIP assert hook
 *   - mbedtls_hardware_poll (STM32 TRNG) and Mbed TLS calloc/free on the FreeRTOS heap
 * Everything except the RW007 INT ISR runs in the network task (single lwIP owner).
 */
#include "net_port.h"
#include "bsp.h"
#include "rw007.h"
#include "mini_printf.h"
#include "FreeRTOS.h"
#include "task.h"
#include "lwip/dhcp.h"
#include "lwip/etharp.h"
#include "lwip/init.h"
#include "lwip/netif.h"
#include "lwip/pbuf.h"
#include "lwip/timeouts.h"
#include "bm_core.h"
#include "netif/ethernet.h"
#include "mbedtls/platform.h"
#include <string.h>

static struct netif s_netif;
static uint8_t s_mac[6];
static volatile uint32_t s_wifi_evt = 0xFFFFFFFFu;
static net_state_t s_state = NET_DOWN;
static volatile bool s_connect_seen;   /* module reported CONNECT since the last link loss / JOIN start */
static uint8_t s_failed_rejoins;       /* consecutive failed JOINs (link lost or radio ready) */
#define REJOIN_RESET_AFTER 2u          /* then hard-reset the RW007 (the cold-start path, HW-03 step J) */
net_stats_t g_net_stats;

/* ---- entropy / random -------------------------------------------------------- */
static uint32_t trng_word(bool *ok)
{
    for (int i = 0; i < 10000; i++) {
        uint32_t sr = RNG->SR;
        if (sr & (RNG_SR_SECS | RNG_SR_CECS)) {          /* seed/clock error: reset the RNG (RM0090 24.3.2) */
            RNG->CR &= ~RNG_CR_RNGEN;
            RNG->SR = 0;
            RNG->CR |= RNG_CR_RNGEN;
            g_net_stats.rng_errors++;
            continue;
        }
        if (sr & RNG_SR_DRDY) { *ok = true; return RNG->DR; }
    }
    *ok = false;
    return 0;
}

int mbedtls_hardware_poll(void *data, unsigned char *out, size_t len, size_t *olen)
{
    (void)data;
    __HAL_RCC_RNG_CLK_ENABLE();
    RNG->CR |= RNG_CR_RNGEN;
    for (size_t i = 0; i < len; i += 4) {
        bool ok;
        uint32_t v = trng_word(&ok);
        if (!ok) { *olen = 0; return -1; }               /* never silently return weak entropy */
        for (size_t k = 0; k < 4 && i + k < len; k++) out[i + k] = (unsigned char)(v >> (8 * k));
    }
    *olen = len;
    return 0;
}

uint32_t bm_net_rand(void)
{
    bool ok;
    uint32_t v = trng_word(&ok);
    return ok ? v : (bm_cycles() * 2654435761u);         /* lwIP uses it for ports/ISNs only */
}

static void *tls_calloc(size_t n, size_t s)
{
    if (s && n > (size_t)-1 / s) return NULL;
    size_t b = n * s;
    void *p = pvPortMalloc(b ? b : 1);
    if (p) memset(p, 0, b);
    else g_net_stats.tls_alloc_failures++;
    return p;
}
static void tls_free(void *p) { if (p) vPortFree(p); }

/* ---- lwIP system hooks ------------------------------------------------------- */
uint32_t sys_now(void) { return bm_time_ms(); }

void bm_lwip_assert(const char *msg, int line, const char *file)
{
    char what[96];
    (void)file;
    sig_snprintf(what, sizeof what, "lwip:%d:%s", line, msg ? msg : "?");
    bm_fatal(what);
}

/* ---- netif ------------------------------------------------------------------- */
static uint8_t s_txbuf[1514];
static err_t linkoutput(struct netif *n, struct pbuf *p)
{
    (void)n;
    if (p->tot_len > sizeof s_txbuf) return ERR_BUF;
    pbuf_copy_partial(p, s_txbuf, p->tot_len, 0);
    if (!rw007_send_eth(s_txbuf, p->tot_len)) { g_net_stats.tx_dropped++; return ERR_MEM; }
    g_net_stats.tx_frames++;
    return ERR_OK;
}

static void on_eth(const uint8_t *frame, uint32_t len)
{
    struct pbuf *p = pbuf_alloc(PBUF_RAW, (u16_t)len, PBUF_POOL);
    if (!p) { g_net_stats.rx_dropped++; return; }
    pbuf_take(p, frame, (u16_t)len);
    if (s_netif.input(p, &s_netif) != ERR_OK) { pbuf_free(p); g_net_stats.rx_dropped++; return; }
    g_net_stats.rx_frames++;
}

static void on_evt(uint32_t e)
{
    s_wifi_evt = e;
    if (e == RW007_EVT_CONNECT) s_connect_seen = true;
    else if (e == RW007_EVT_DISCONNECT || e == RW007_EVT_CONNECT_FAIL) s_connect_seen = false;
}

static err_t netif_init_cb(struct netif *n)
{
    n->name[0] = 'w';
    n->name[1] = 'l';
    n->hwaddr_len = 6;
    memcpy(n->hwaddr, s_mac, 6);
    n->mtu = 1500;
    n->flags = NETIF_FLAG_BROADCAST | NETIF_FLAG_ETHARP | NETIF_FLAG_ETHERNET;
    n->output = etharp_output;
    n->linkoutput = linkoutput;
    netif_set_hostname(n, "rtspark-monitor");
    return ERR_OK;
}

/* ---- bring-up state machine (called from the network task) --------------------- */
net_state_t net_state(void) { return s_state; }
const struct netif *net_netif(void) { return &s_netif; }

void net_service(uint32_t wait_ms)
{
    if (s_state != NET_DOWN && s_state != NET_FAILED) rw007_poll(wait_ms);
    else vTaskDelay(pdMS_TO_TICKS(wait_ms));
    sys_check_timeouts();
    if (s_wifi_evt == RW007_EVT_DISCONNECT && s_state >= NET_JOINED) {
        s_wifi_evt = 0xFFFFFFFFu;
        netif_set_link_down(&s_netif);
        dhcp_release_and_stop(&s_netif);
        s_state = NET_LINK_LOST;
        s_connect_seen = false;
        s_failed_rejoins = 0;
        g_net_stats.disconnects++;
    }
    if (s_state == NET_DHCP && dhcp_supplied_address(&s_netif)) s_state = NET_UP;
}

bool net_bringup(const char *ssid, const char *pass, uint32_t timeout_ms)
{
    uint32_t t0 = bm_time_ms();
    if (s_state == NET_DOWN || s_state == NET_FAILED) {
        static bool lwip_ready;
        mbedtls_platform_set_calloc_free(tls_calloc, tls_free);
        if (!rw007_init(xTaskGetCurrentTaskHandle(), on_eth, on_evt)) { s_state = NET_FAILED; return false; }
        uint32_t mode = 1, ml = 8;
        uint8_t mac[8] = {0};
        if (rw007_command(RW007_CMD_INIT, NULL, 0, NULL, NULL, 3000) != 0 ||
            rw007_command(RW007_CMD_SET_MODE, &mode, sizeof mode, NULL, NULL, 3000) != 0 ||
            rw007_command(RW007_CMD_MAC_GET, NULL, 0, mac, &ml, 3000) != 0 || ml < 6) {
            s_state = NET_FAILED;
            return false;
        }
        memcpy(s_mac, mac, 6);
        if (!lwip_ready) {
            lwip_init();
            netif_add(&s_netif, IP4_ADDR_ANY4, IP4_ADDR_ANY4, IP4_ADDR_ANY4, NULL, netif_init_cb, ethernet_input);
            netif_set_default(&s_netif);
            netif_set_up(&s_netif);
            lwip_ready = true;
        }
        s_state = NET_RADIO_READY;
    }
    if (s_state == NET_LINK_LOST || s_state == NET_RADIO_READY) {
        /* F6 (HW-03 step H): the RW007 can re-associate by itself after the AP returns. The old code cleared
         * that CONNECT event and sent a new JOIN that never completed, forever. Now: a CONNECT already seen
         * brings the link up without a JOIN; REJOIN_RESET_AFTER failed JOINs in a row hard-reset the module. */
        bm_rejoin_action_t a = bm_rejoin_action(s_connect_seen, s_failed_rejoins, REJOIN_RESET_AFTER);
        if (a == BM_RJ_RESET_MODULE) {
            g_net_stats.module_resets++;
            s_failed_rejoins = 0;
            s_state = NET_DOWN;              /* next call: hard reset + INIT + JOIN (cold-start path) */
            return false;
        }
        if (a == BM_RJ_LINK_UP) {
            g_net_stats.rejoin_no_join++;
        } else {
            s_wifi_evt = 0xFFFFFFFFu;
            s_connect_seen = false;
            g_net_stats.join_attempts++;
            (void)rw007_join_wpa2(ssid, pass, 20000);
            while (s_wifi_evt != RW007_EVT_CONNECT && s_wifi_evt != RW007_EVT_CONNECT_FAIL &&
                   (uint32_t)(bm_time_ms() - t0) < timeout_ms)
                net_service(50);
            if (s_wifi_evt != RW007_EVT_CONNECT) {
                if (s_failed_rejoins < 255u) s_failed_rejoins++;
                return false;
            }
        }
        s_wifi_evt = 0xFFFFFFFFu;
        s_connect_seen = false;
        s_failed_rejoins = 0;
        netif_set_link_up(&s_netif);
        dhcp_start(&s_netif);
        s_state = NET_DHCP;
    }
    while (s_state == NET_DHCP && (uint32_t)(bm_time_ms() - t0) < timeout_ms) net_service(50);
    return s_state == NET_UP;
}
