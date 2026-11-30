/*
 * wifi_diag.c - RW007 bring-up check for hardware batch HW-03 (env:wifidiag only).
 * Steps: reset into SPI mode, INIT, SET_MODE station, GET_VSR (firmware version),
 * MAC_GET, WPA2 join with the provisioned SSID, then RSSI every 10 s. Ethernet frames
 * received are only counted (no IP stack yet). Credentials: include/bm_secrets.h
 * (git-ignored, from tools/provision.py); never printed.
 */
#include "app.h"
#include "bsp.h"
#include "rw007.h"
#include <string.h>

#if defined(__has_include)
#if __has_include("bm_secrets.h")
#include "bm_secrets.h"
#define HAVE_SECRETS 1
#endif
#endif

static volatile uint32_t s_last_evt = 0xFFFFFFFFu;
static void on_evt(uint32_t e) { s_last_evt = e; bm_log("#WIFI,event=%lu", (unsigned long)e); }
static void on_eth(const uint8_t *f, uint32_t n) { (void)f; (void)n; }

void wifi_diag_run(void)
{
    bool up = rw007_init(xTaskGetCurrentTaskHandle(), on_eth, on_evt);
    bm_log("#WIFI,reset_ready=%d", up ? 1 : 0);
    if (!up) return;
    uint32_t mode = 1;
    int r_init = rw007_command(RW007_CMD_INIT, NULL, 0, NULL, NULL, 3000);
    int r_mode = rw007_command(RW007_CMD_SET_MODE, &mode, sizeof mode, NULL, NULL, 3000);
    char ver[17] = {0};
    uint32_t vl = 16;
    int r_ver = rw007_command(RW007_CMD_GET_VSR, NULL, 0, ver, &vl, 3000);
    uint8_t mac[8] = {0};
    uint32_t ml = sizeof mac;
    int r_mac = rw007_command(RW007_CMD_MAC_GET, NULL, 0, mac, &ml, 3000);
    bm_log("#WIFI,init=%d,mode=%d,ver_rc=%d,ver=%s,mac_rc=%d,mac=%02x:%02x:%02x:%02x:%02x:%02x", r_init, r_mode, r_ver,
           ver, r_mac, mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
#ifdef HAVE_SECRETS
    uint32_t t0 = bm_time_ms();
    int r_join = rw007_join_wpa2(BM_WIFI_SSID, BM_WIFI_PASS, 20000);
    uint32_t t1 = bm_time_ms();
    while (s_last_evt != RW007_EVT_CONNECT && s_last_evt != RW007_EVT_CONNECT_FAIL && bm_time_ms() - t1 < 15000u)
        rw007_poll(100);
    bm_log("#WIFI,join_rc=%d,event=%ld,join_ms=%lu", r_join, (long)s_last_evt, (unsigned long)(bm_time_ms() - t0));
#else
    bm_log("#WIFI,join=skipped(not provisioned: run tools/provision.py)");
#endif
    for (;;) {
        uint32_t t = bm_time_ms();
        while (bm_time_ms() - t < 10000u) rw007_poll(100);
        bm_log("#WIFI,rssi=%d,ex=%lu,s1_err=%lu,s2_err=%lu,int_to=%lu,rx_frames=%lu,events=%lu", rw007_get_rssi(),
               (unsigned long)g_rw007_stats.exchanges, (unsigned long)g_rw007_stats.stage1_err,
               (unsigned long)g_rw007_stats.stage2_err, (unsigned long)g_rw007_stats.int_timeouts,
               (unsigned long)g_rw007_stats.rx_frames, (unsigned long)g_rw007_stats.rx_events);
    }
}
