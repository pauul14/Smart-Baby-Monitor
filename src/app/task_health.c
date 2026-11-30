/*
 * task_health.c - lowest priority: every 10 s logs heap, per-task stack high-water
 * marks (words), task timing maxima, queue drops and audio statistics:
 *   #HEALTH,...  and  #TASK,<name>,hwm=<words>,cpu_pct=<x>
 * In the opt-in feature-dump build it also prints queued feature vectors.
 */
#include "app.h"
#include "audio_in.h"
#include "bsp.h"
#include "i2c_buses.h"
#include "cry_model.h"
#include "features.h"
#ifdef BM_WITH_NET
#include "net_port.h"
#endif

#ifdef BM_FEATURE_DUMP
#define ID_DUMP 1
#else
#define ID_DUMP 0
#endif
#ifdef BM_WITH_NET
#define ID_NET 1
#else
#define ID_NET 0
#endif

/* Positive identification for session runners (no reliance on the boot banner):
 * firmware, build stamp, boot id, cry model id/threshold, feature contract, build options. */
static void identify(void)
{
    bm_log("#ID,fw=%s,ver=%s,build=%s %s,boot_id=%lu,model=%s,thr=%.2f,feat=%s,dump=%d,net=%d,buz=%s", FW_NAME,
           FW_VERSION, __DATE__, __TIME__, (unsigned long)g_boot_id, bm_cry_model_id(),
           (double)bm_cry_model_threshold(), BM_FEAT_VERSION, ID_DUMP, ID_NET,
#ifdef BM_BUZZER_MUTE_DEFAULT
           g_buzzer_muted ? "muted" : "on");
#else
           "fixed");
#endif
#ifdef BM_FEAT_C3
    /* #ID's feat= field is the frozen header constant (BMFEAT1); this line states the extractor actually running. */
    bm_log("#FEATCFG,extractor=BMFEAT2,change=relative_voicing_gate,model=%s,thr=%.2f", bm_cry_model_id(),
           (double)bm_cry_model_threshold());
#endif
#ifdef BM_CRY_CONFIRM_K_OVERRIDE
    bm_log("#CRYCFG,model=%s,thr=%.2f,k=%u,n=%u,pipeline=C2", bm_cry_model_id(), (double)bm_cry_model_threshold(),
           (unsigned)BM_CRY_CONFIRM_K_OVERRIDE, (unsigned)BM_CRY_CONFIRM_N_OVERRIDE);
#endif
#ifdef BM_WITH_NET
    bm_log("#NETSTAT,state=%d,join_attempts=%lu,disconnects=%lu,tx=%lu,rx=%lu,https_ok=%lu,handshakes=%lu,"
           "hs_fail=%lu,http_err=%lu,last_err=%ld,last_hs_ms=%lu,last_post_ms=%lu,mod_resets=%lu,rejoin_nojoin=%lu",
           (int)net_state(),
           (unsigned long)g_net_stats.join_attempts, (unsigned long)g_net_stats.disconnects,
           (unsigned long)g_net_stats.tx_frames, (unsigned long)g_net_stats.rx_frames, (unsigned long)g_https_stats.ok,
           (unsigned long)g_https_stats.handshakes, (unsigned long)g_https_stats.handshake_failures,
           (unsigned long)g_https_stats.http_errors, (long)g_https_stats.last_error,
           (unsigned long)g_https_stats.last_handshake_ms, (unsigned long)g_https_stats.last_post_ms,
           (unsigned long)g_net_stats.module_resets, (unsigned long)g_net_stats.rejoin_no_join);
#endif
}

static void report(void)
{
    identify();
    static TaskStatus_t ts[12];
    static uint32_t prev_rt[12];
    static uint32_t prev_total;
    uint32_t total = 0;
    UBaseType_t n = uxTaskGetSystemState(ts, 12, &total);
    uint32_t dt = total - prev_total;
    prev_total = total;
    for (UBaseType_t i = 0; i < n; i++) {
        uint32_t id = ts[i].xTaskNumber % 12u;
        uint32_t d = ts[i].ulRunTimeCounter - prev_rt[id];
        prev_rt[id] = ts[i].ulRunTimeCounter;
        bm_log("#TASK,%s,prio=%lu,hwm=%u,cpu_pct=%lu", ts[i].pcTaskName, (unsigned long)ts[i].uxCurrentPriority,
               (unsigned)ts[i].usStackHighWaterMark, dt ? (unsigned long)((uint64_t)d * 100u / dt) : 0ul);
    }
    bm_log("#HEALTH,uptime_ms=%lu,heap_free=%lu,heap_min=%lu,monq_drops=%lu,evq=%u,evq_drop_r=%lu,evq_drop_e=%lu,"
           "audio_halves=%lu,audio_overruns=%lu,audio_dma_err=%lu,audio_us_max=%lu,audio_period_us_max=%lu,"
           "sensor_period_us_max=%lu,sensor_late_us_max=%lu,sensor_work_us_max=%lu,ui_period_us_max=%lu,"
           "ui_work_us_max=%lu,i2c_err=%lu,i2c_recov=%lu,swi2c_err=%lu",
           (unsigned long)bm_time_ms(), (unsigned long)xPortGetFreeHeapSize(),
           (unsigned long)xPortGetMinimumEverFreeHeapSize(), (unsigned long)g_mon_q_drops, (unsigned)g_evq.count,
           (unsigned long)g_evq.dropped_readings, (unsigned long)g_evq.dropped_events,
           (unsigned long)g_audio_stats.halves, (unsigned long)g_audio_stats.overruns,
           (unsigned long)g_audio_stats.dma_errors, (unsigned long)g_t_audio.work_max_us,
           (unsigned long)g_t_audio.period_max_us, (unsigned long)g_t_sensor.period_max_us,
           (unsigned long)g_t_sensor.late_max_us, (unsigned long)g_t_sensor.work_max_us,
           (unsigned long)g_t_ui.period_max_us, (unsigned long)g_t_ui.work_max_us, (unsigned long)g_i2c2_errors,
           (unsigned long)g_i2c2_recoveries, (unsigned long)g_swi2c_errors);
}

void task_health(void *arg)
{
    (void)arg;
    TickType_t last = xTaskGetTickCount();
    for (;;) {
#ifdef BM_FEATURE_DUMP
        feat_dump_t d;
        if (xQueueReceive(g_feat_q, &d, pdMS_TO_TICKS(100)) == pdTRUE) {
            for (int part = 0; part < 6; part++) {
                const float *v = &d.v[part * 12];
                bm_log("#FEAT,%lu,%d,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f",
                       (unsigned long)d.win_no, part, (double)v[0], (double)v[1], (double)v[2], (double)v[3],
                       (double)v[4], (double)v[5], (double)v[6], (double)v[7], (double)v[8], (double)v[9],
                       (double)v[10], (double)v[11]);
            }
        }
#else
        vTaskDelay(pdMS_TO_TICKS(500));
#endif
        if ((TickType_t)(xTaskGetTickCount() - last) >= pdMS_TO_TICKS(10000)) {
            last = xTaskGetTickCount();
            report();
        }
    }
}
