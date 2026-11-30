/*
 * task_audio.c - highest-priority task: DMA half (16 ms, 256 samples) -> feature
 * extractor -> per 1.024 s window: cry model -> MSG_CRY_WIN to the monitor.
 *
 * Timing: woken by a task notification from the DMA ISR. ulTaskNotifyTake returns
 * the number of halves signalled since the last wake; > 1 means halves were lost
 * (also counted as overruns by the driver) and the current window is marked invalid.
 * No raw audio is stored or transmitted: each half is overwritten by the next one.
 */
#include "app.h"
#include "audio_in.h"
#include "bsp.h"
#include "cry_model.h"
#include "features.h"
#include <string.h>

static bm_feat_t s_feat;          /* ~4 KB working state: static (not on the task stack) */
static bm_pcm_acc_t s_in_acc;     /* F4: statistics of the exact samples given to the feature extractor */

void task_audio(void *arg)
{
    (void)arg;
    bm_feat_init();
    bm_feat_reset(&s_feat);
    audio_info_t info;
    uint8_t r00 = 0;
    bool present = audio_codec_probe(&r00);
    bool ok = present && audio_in_start(xTaskGetCurrentTaskHandle(), &info);
    bm_log("#AUDIO,codec_ack=%d,codec_cfg=%d,i2s=%d,bad_reg=0x%02x,model=%s,thr=%.2f,hidden=%d", present ? 1 : 0,
           ok ? 1 : (int)info.codec_ok, ok ? 1 : (int)info.i2s_ok, ok ? 0xFF : info.first_bad_reg,
           bm_cry_model_id(), (double)bm_cry_model_threshold(), bm_cry_model_hidden());
    int16_t mono[AUDIO_HALF_FRAMES];
    float feat[BM_FEAT_DIM];
    bool window_valid = true;
    bm_pcm_acc_reset(&s_in_acc);
    uint32_t prev_wake = bm_time_us();
    for (;;) {
        uint32_t n = ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(200));
        uint32_t now = bm_time_us();
        if (n == 0) {
            /* no DMA activity for 200 ms: report an invalid window so the monitor raises audio_fault */
            mon_msg_t m = {.kind = MSG_CRY_WIN, .t_ms = bm_time_ms()};
            m.u.cry.valid = false;
            mon_post(&m);
            window_valid = false;
            continue;
        }
        if (n > 1) window_valid = false;            /* a half was lost */
        uint32_t period = now - prev_wake;
        prev_wake = now;
        if (period > g_t_audio.period_max_us && g_t_audio.loops > 4) g_t_audio.period_max_us = period;
        if (!audio_in_take(mono)) continue;
        bm_pcm_acc_add(&s_in_acc, mono, AUDIO_HALF_FRAMES, 1u);   /* the same buffer bm_feat_push() reads */
        uint32_t c0 = bm_cycles();
        bool done = bm_feat_push(&s_feat, mono, AUDIO_HALF_FRAMES, feat);
        float prob = 0.0f;
        if (done) prob = bm_cry_prob(feat);
        uint32_t us = (bm_cycles() - c0) / (SystemCoreClock / 1000000u);
        g_t_audio.loops++;
        if (us > g_t_audio.work_max_us) g_t_audio.work_max_us = us;
        if (done) {
            mon_msg_t m = {.kind = MSG_CRY_WIN, .t_ms = bm_time_ms()};
            m.u.cry.prob = prob;
            m.u.cry.level = feat[64];
            m.u.cry.valid = window_valid;
            m.u.cry.proc_us = us;
            audio_in_latch_slot_levels();           /* F4 diagnosis: raw slots of this window's halves */
            bm_pcm_acc_finish(&s_in_acc, &g_audio_stats.win_in);
            bm_pcm_acc_reset(&s_in_acc);
            mon_post(&m);
            window_valid = true;
#ifdef BM_FEATURE_DUMP
            /* opt-in build (env:featdump): queue the vector; the low-priority health task prints it.
             * Features only - never audio. A full queue drops the vector (counted). */
            static feat_dump_t d;
            d.win_no++;
            memcpy(d.v, feat, sizeof d.v);
            if (xQueueSend(g_feat_q, &d, 0) != pdTRUE) g_feat_dump_drops++;
#endif
        }
    }
}
