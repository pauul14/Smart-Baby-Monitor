/*
 * task_net.c - telemetry uplink.
 *
 * Without BM_WITH_NET (current build, Wi-Fi transport not yet integrated) the task
 * runs the exact batching logic every report period and logs the JSON body size
 * as "#TEL,..." but has no transport: the device is OFFLINE, records stay in the
 * retention queue (oldest readings dropped first when full) and the UI shows
 * OFFLINE. This is the defined Wi-Fi-loss behaviour, not a simulated success.
 * With BM_WITH_NET the body is POSTed over HTTPS (net_https.c) and confirmed
 * records are removed with bm_evq_confirm().
 */
#include "app.h"
#include "bsp.h"
#include "cry_model.h"
#include <string.h>
#ifdef BM_WITH_NET
#include "net_port.h"
#endif

static char s_body[3072];          /* static: never on the task stack */

int net_post_telemetry(const char *body, int len, char *resp, int resp_cap);   /* net_https.c */
void wifi_diag_run(void);                                                      /* wifi_diag.c */

void task_net(void *arg)
{
    (void)arg;
#ifdef BM_WIFI_DIAG
    wifi_diag_run();             /* never returns unless the module did not come out of reset */
#endif
    uint32_t posts = 0;
    bool cfg_sent = false;
    uint32_t acks_applied[8];
    int n_acks_applied = 0;
    for (;;) {
#ifdef BM_WITH_NET
        /* keep servicing RW007 events, DHCP renewal and TCP timers between reports */
        uint32_t until = bm_time_ms() + CFG_REPORT_PERIOD_MS;
        while ((int32_t)(until - bm_time_ms()) > 0) net_service(50);
#else
        vTaskDelay(pdMS_TO_TICKS(CFG_REPORT_PERIOD_MS));
#endif
        app_state_t st;
        xSemaphoreTake(g_state_mtx, portMAX_DELAY);
        st = g_state;
        xSemaphoreGive(g_state_mtx);
        bm_tel_header_t h = {
            .device_id = "rtspark-01", .boot_id = g_boot_id, .uptime_ms = bm_time_ms(), .state = st.state,
            .fw = FW_VERSION, .wifi_rssi = 0, .heap_free = (uint32_t)xPortGetFreeHeapSize(),
            .heap_min = (uint32_t)xPortGetMinimumEverFreeHeapSize(), .faults = NULL, .include_cfg = !cfg_sent,
            .temp_high_c = CFG_TEMP_HIGH_C, .temp_low_c = CFG_TEMP_LOW_C, .rh_high_pct = CFG_RH_HIGH_PCT,
            .rh_low_pct = CFG_RH_LOW_PCT, .hyst_temp_c = CFG_TEMP_HIGH_C - CFG_TEMP_HIGH_OFF_C,
            .hyst_rh_pct = CFG_RH_HIGH_PCT - CFG_RH_HIGH_OFF_PCT, .cry_threshold = bm_cry_model_threshold(),
            .cry_confirm_windows = CFG_CRY_CONFIRM_K, .cry_suppress_s = CFG_CRY_SUPPRESS_MS / 1000u,
            .report_period_s = CFG_REPORT_PERIOD_MS / 1000u, .acks_applied = acks_applied,
            .n_acks_applied = n_acks_applied};
        uint16_t included = 0;
        uint32_t first_seq = 0, last_seq = 0;
        static uint32_t sent_seqs[24];   /* seq of every record actually written into this body (F1) */
        xSemaphoreTake(g_evq_mtx, portMAX_DELAY);
        h.audio_overruns = 0;
        h.queue_drops = g_evq.dropped_events + g_evq.dropped_readings + g_mon_q_drops;
        int len = bm_json_telemetry_seqs(s_body, sizeof s_body, &h, &g_evq, 24, &included, sent_seqs);
        for (uint16_t i = 0; i < included; i++) {          /* for the #TEL log only */
            if (!first_seq || sent_seqs[i] < first_seq) first_seq = sent_seqs[i];
            if (sent_seqs[i] > last_seq) last_seq = sent_seqs[i];
        }
        xSemaphoreGive(g_evq_mtx);
        posts++;
#ifdef BM_WITH_NET
        static char resp[512];
        int rl = len > 0 ? net_post_telemetry(s_body, len, resp, sizeof resp) : -1;
        bm_tel_response_t r;
        bool ok = rl > 0 && bm_json_parse_response(resp, (size_t)rl, &r);
        if (ok) {
            cfg_sent = true;
            n_acks_applied = 0;
            if (r.has_stored_through) {
                xSemaphoreTake(g_evq_mtx, portMAX_DELAY);
                bm_evq_confirm_list(&g_evq, sent_seqs, included, r.stored_through);   /* only records sent (F1) */
                xSemaphoreGive(g_evq_mtx);
            }
            for (int i = 0; i < r.n_acks; i++) {
                if (r.ack_boot_id[i] != g_boot_id) continue;
                mon_msg_t m = {.kind = MSG_REMOTE_ACK, .t_ms = bm_time_ms()};
                m.u.ack_seq = r.ack_event_seq[i];
                mon_post(&m);
                if (n_acks_applied < 8) acks_applied[n_acks_applied++] = r.ack_alert_id[i];
            }
        }
        if (ok != st.net_up) {
            bm_log("#NET,link=%s,t=%lu,rc=%d", ok ? "up" : "down", (unsigned long)bm_time_ms(), rl);
            mon_msg_t m = {.kind = MSG_NET_STATE, .t_ms = bm_time_ms()};
            m.u.net_up = ok;
            mon_post(&m);
        }
        bm_log("#TEL,post=%lu,len=%d,records=%u,seq=%lu..%lu,ok=%d", (unsigned long)posts, len, included,
               (unsigned long)first_seq, (unsigned long)last_seq, ok ? 1 : 0);
#else
        (void)cfg_sent;
        (void)n_acks_applied;
        bm_log("#TEL,post=%lu,len=%d,records=%u,seq=%lu..%lu,ok=0,transport=none(offline build)",
               (unsigned long)posts, len, included, (unsigned long)first_seq, (unsigned long)last_seq);
#endif
    }
}
