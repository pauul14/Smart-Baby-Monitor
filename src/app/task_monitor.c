/*
 * task_monitor.c - single owner of the monitoring logic (no other task touches it):
 * thresholds with hysteresis/dwell, cry confirmation/suppression, local alarm
 * manager, key handling, event creation into the retention queue, state snapshot.
 * All logic functions are the host-tested ones from src/core.
 *
 * Every event is also logged as "#EVT,..." and every cry window as "#WIN,..."
 * (evidence lines for the test runners).
 */
#include "app.h"
#include "audio_in.h"
#include "board_io.h"
#include "bsp.h"
#include "cry_model.h"
#include <string.h>

/* Candidate images (env:netmute_c2) may use a validation-selected confirmation rule; baseline images use app.h. */
#ifdef BM_CRY_CONFIRM_K_OVERRIDE
#define CRY_CONFIRM_K ((uint8_t)BM_CRY_CONFIRM_K_OVERRIDE)
#define CRY_CONFIRM_N ((uint8_t)BM_CRY_CONFIRM_N_OVERRIDE)
#else
#define CRY_CONFIRM_K CFG_CRY_CONFIRM_K
#define CRY_CONFIRM_N CFG_CRY_CONFIRM_N
#endif

typedef struct {
    bm_hyst_t t_hi, t_lo, rh_hi, rh_lo, prox, light;
    bm_cry_t cry;
    bm_alarm_t alarm;
    bool fault_temp, fault_light, fault_imu, fault_audio;
    uint32_t audio_bad_windows, audio_windows;
    uint32_t test_no, test_until_ms;
    bool test_active;
    uint32_t last_report_ms;
    env_msg_t env;
    uint32_t env_t_ms;
    float cry_prob;
    bool net_up;
} mon_t;

static mon_t s;

static uint32_t emit(bm_event_type_t type, bm_event_state_t st, uint32_t t_ms, bool has_v, float v, bool has_c,
                     float c, bool has_ref, uint32_t ref, const char *detail)
{
    bm_record_t r;
    memset(&r, 0, sizeof r);
    r.kind = BM_REC_EVENT;
    r.uptime_ms = t_ms;
    r.u.e.type = (uint8_t)type;
    r.u.e.state = (uint8_t)st;
    r.u.e.has_value = has_v; r.u.e.value = v;
    r.u.e.has_conf = has_c; r.u.e.confidence = c;
    r.u.e.has_ref = has_ref; r.u.e.ref_seq = ref;
    if (detail) strncpy(r.u.e.detail, detail, sizeof r.u.e.detail - 1);
    xSemaphoreTake(g_evq_mtx, portMAX_DELAY);
    uint32_t drops_before = g_evq.dropped_events + g_evq.dropped_readings;
    uint32_t seq = bm_evq_push(&g_evq, &r);
    bool dropped = g_evq.dropped_events + g_evq.dropped_readings != drops_before;
    xSemaphoreGive(g_evq_mtx);
    bm_log("#EVT,seq=%lu,t=%lu,type=%s,state=%s,value=%.2f,conf=%.3f,ref=%lu%s", (unsigned long)seq,
           (unsigned long)t_ms, bm_event_type_name(type), bm_event_state_name(st), has_v ? (double)v : 0.0,
           has_c ? (double)c : 0.0, has_ref ? (unsigned long)ref : 0ul, dropped ? ",retention_drop=1" : "");
    xSemaphoreTake(g_state_mtx, portMAX_DELAY);
    g_state.events_total++;
    g_state.last_event_seq = seq;
    strncpy(g_state.last_event, bm_event_type_name(type), sizeof g_state.last_event - 1);
    xSemaphoreGive(g_state_mtx);
    return seq;
}

static void env_transition(bm_hyst_t *h, bm_event_type_t type, float v, bool valid, uint32_t t)
{
    int tr = bm_hyst_update(h, v, valid, t);
    if (tr > 0) {
        uint32_t seq = emit(type, BM_ST_START, t, true, v, false, 0, false, 0, NULL);
        bm_alarm_raise(&s.alarm, type == BM_EV_OBSTRUCTION ? BM_AL_PLACEMENT : BM_AL_ENV, seq);
    } else if (tr < 0) {
        emit(type, BM_ST_END, t, true, v, false, 0, false, 0, NULL);
        bm_alarm_clear(&s.alarm, type == BM_EV_OBSTRUCTION ? BM_AL_PLACEMENT : BM_AL_ENV);
    }
}

static void fault_track(bool *flag, bool now_fault, const char *what, uint32_t t)
{
    if (now_fault == *flag) return;
    *flag = now_fault;
    uint32_t seq = emit(BM_EV_SENSOR_FAULT, now_fault ? BM_ST_START : BM_ST_END, t, false, 0, false, 0, false, 0, what);
    if (now_fault) bm_alarm_raise(&s.alarm, BM_AL_FAULT, seq);
    else bm_alarm_clear(&s.alarm, BM_AL_FAULT);
}

static void on_env(const env_msg_t *e, uint32_t t)
{
    s.env = *e;
    s.env_t_ms = t;
    bool tok = e->q_temp == BM_Q_OK, rok = e->q_rh == BM_Q_OK, lok = e->q_light == BM_Q_OK;
    env_transition(&s.t_hi, BM_EV_TEMP_HIGH, e->temp_c, tok, t);
    env_transition(&s.t_lo, BM_EV_TEMP_LOW, e->temp_c, tok, t);
    env_transition(&s.rh_hi, BM_EV_RH_HIGH, e->rh_pct, rok, t);
    env_transition(&s.rh_lo, BM_EV_RH_LOW, e->rh_pct, rok, t);
    env_transition(&s.prox, BM_EV_OBSTRUCTION, (float)e->prox, e->q_prox == BM_Q_OK, t);
    int l = bm_hyst_update(&s.light, e->lux, lok, t);       /* informational: no alarm */
    if (l) emit(BM_EV_LIGHT_CHANGE, BM_ST_POINT, t, true, e->lux, false, 0, false, 0, l > 0 ? "bright" : "dark");
    fault_track(&s.fault_temp, e->q_temp == BM_Q_FAULT, "aht21", t);
    fault_track(&s.fault_light, e->q_light == BM_Q_FAULT, "ap3216c", t);
    fault_track(&s.fault_imu, e->q_imu == BM_Q_FAULT, "icm20608", t);
}

static void on_cry(const cry_msg_t *c, uint32_t t)
{
    s.audio_windows++;
    if (!c->valid) s.audio_bad_windows++;
    s.cry_prob = c->valid ? c->prob : 0.0f;
    bm_log("#WIN,t=%lu,prob=%.3f,level=%.2f,valid=%d,us=%lu", (unsigned long)t, (double)c->prob, (double)c->level,
           c->valid ? 1 : 0, (unsigned long)c->proc_us);
    /* F4 diagnosis, same window: in = exact classifier input (= left slot), l / r = raw I2S slots
     * (l = onboard mic LINPUT1, r = headset RINPUT2). Raw 16-bit units: dc = mean, ac = RMS without the mean. */
    if (c->valid) {
        const bm_pcm_stats_t *i = &g_audio_stats.win_in, *l = &g_audio_stats.win_l, *r = &g_audio_stats.win_r;
        bm_log("#AUDLVL,t=%lu,n=%lu,in_dc=%.1f,in_ac=%.2f,in_min=%d,in_max=%d,in_clip=%lu,"
               "l_dc=%.1f,l_ac=%.2f,l_min=%d,l_max=%d,l_clip=%lu,r_dc=%.1f,r_ac=%.2f,r_min=%d,r_max=%d,r_clip=%lu",
               (unsigned long)t, (unsigned long)i->n, (double)i->dc, (double)i->ac_rms, i->min, i->max,
               (unsigned long)i->clip, (double)l->dc, (double)l->ac_rms, l->min, l->max, (unsigned long)l->clip,
               (double)r->dc, (double)r->ac_rms, r->min, r->max, (unsigned long)r->clip);
    }
    /* audio fault: > 20 % invalid windows over the last ~60 windows */
    if (s.audio_windows >= 60) {
        bool bad = s.audio_bad_windows * 5u > s.audio_windows;
        if (bad != s.fault_audio) {
            s.fault_audio = bad;
            uint32_t seq = emit(BM_EV_AUDIO_FAULT, bad ? BM_ST_START : BM_ST_END, t, true, (float)s.audio_bad_windows,
                                false, 0, false, 0, NULL);
            if (bad) bm_alarm_raise(&s.alarm, BM_AL_FAULT, seq);
            else bm_alarm_clear(&s.alarm, BM_AL_FAULT);
        }
        s.audio_windows = s.audio_bad_windows = 0;
    }
    bm_cry_result_t r = bm_cry_update(&s.cry, c->prob, c->valid, t);
    if (r.transition > 0) {
        uint32_t seq = emit(BM_EV_CRY, BM_ST_START, t, false, 0, true, r.confidence, false, 0, NULL);
        bm_alarm_raise(&s.alarm, BM_AL_CRY, seq);
    } else if (r.transition < 0) {
        emit(BM_EV_CRY, BM_ST_END, t, false, 0, true, r.confidence, false, 0, NULL);
        bm_alarm_clear(&s.alarm, BM_AL_CRY);
    }
}

static void on_key(uint8_t k, uint32_t t)
{
    bm_log("#KEY,%s,t=%lu", key_name((key_id_t)k), (unsigned long)t);
#ifdef BM_BUZZER_MUTE_DEFAULT
    if (k == KEY_DOWN && key_is_down(KEY_LEFT)) {   /* test image: hold LEFT + DOWN toggles the buzzer mute */
        g_buzzer_muted = !g_buzzer_muted;
        bm_log("#BUZMUTE,muted=%d,by=keys,t=%lu", g_buzzer_muted ? 1 : 0, (unsigned long)t);
        return;
    }
#endif
    if (k == KEY_DOWN) {                         /* acknowledge / mute */
        uint32_t seqs[BM_AL__COUNT];
        int n = bm_alarm_ack_all(&s.alarm, seqs, BM_AL__COUNT);
        for (int i = 0; i < n; i++) emit(BM_EV_LOCAL_ACK, BM_ST_POINT, t, false, 0, false, 0, true, seqs[i], "button");
    } else if (k == KEY_UP) {                    /* test alarm (end-to-end trials) */
        s.test_no++;
        uint32_t seq = emit(BM_EV_TEST_ALARM, BM_ST_POINT, t, true, (float)s.test_no, false, 0, false, 0, "button");
        bm_alarm_retrigger(&s.alarm, BM_AL_TEST, seq);   /* one condition, never stacked (F5) */
        s.test_active = true;
        s.test_until_ms = t + CFG_TEST_ALARM_MS;
    } else if (key_is_down(k == KEY_LEFT ? KEY_RIGHT : KEY_LEFT)) {
        g_led_test_req = true;                   /* LEFT+RIGHT together: repeat LED identification */
        bm_log("#LEDTEST,request=keys,t=%lu", (unsigned long)t);
    } else {
        xSemaphoreTake(g_state_mtx, portMAX_DELAY);
        g_state.page = (uint8_t)((g_state.page + (k == KEY_RIGHT ? 1u : 2u)) % 3u);
        xSemaphoreGive(g_state_mtx);
    }
}

static void push_reading(uint32_t t)
{
    bm_record_t r;
    memset(&r, 0, sizeof r);
    r.kind = BM_REC_READING;
    r.uptime_ms = t;
    r.u.r.temp_c = s.env.temp_c; r.u.r.rh_pct = s.env.rh_pct; r.u.r.lux = s.env.lux;
    r.u.r.prox = s.env.prox; r.u.r.tilt_deg = s.env.tilt_deg;
    r.u.r.q_temp = s.env.q_temp; r.u.r.q_rh = s.env.q_rh; r.u.r.q_light = s.env.q_light;
    r.u.r.q_prox = s.env.q_prox; r.u.r.q_imu = s.env.q_imu;
    xSemaphoreTake(g_evq_mtx, portMAX_DELAY);
    bm_evq_push(&g_evq, &r);
    xSemaphoreGive(g_evq_mtx);
    bm_log("#READ,t=%lu,temp=%.2f,q=%s,rh=%.1f,lux=%.1f,ql=%s,prox=%u,qp=%s,tilt=%.1f,qi=%s", (unsigned long)t,
           (double)s.env.temp_c, bm_quality_name((bm_quality_t)s.env.q_temp), (double)s.env.rh_pct,
           (double)s.env.lux, bm_quality_name((bm_quality_t)s.env.q_light), (unsigned)s.env.prox,
           bm_quality_name((bm_quality_t)s.env.q_prox), (double)s.env.tilt_deg,
           bm_quality_name((bm_quality_t)s.env.q_imu));
}

void task_monitor(void *arg)
{
    (void)arg;
    bm_hyst_init(&s.t_hi, CFG_TEMP_HIGH_C, CFG_TEMP_HIGH_OFF_C, true, CFG_ENV_DWELL_MS);
    bm_hyst_init(&s.t_lo, CFG_TEMP_LOW_C, CFG_TEMP_LOW_OFF_C, false, CFG_ENV_DWELL_MS);
    bm_hyst_init(&s.rh_hi, CFG_RH_HIGH_PCT, CFG_RH_HIGH_OFF_PCT, true, CFG_ENV_DWELL_MS);
    bm_hyst_init(&s.rh_lo, CFG_RH_LOW_PCT, CFG_RH_LOW_OFF_PCT, false, CFG_ENV_DWELL_MS);
    bm_hyst_init(&s.prox, CFG_PROX_ON, CFG_PROX_OFF, true, CFG_PROX_DWELL_MS);
    bm_hyst_init(&s.light, CFG_LIGHT_BRIGHT_LUX, CFG_LIGHT_DARK_LUX, true, CFG_LIGHT_DWELL_MS);
    bm_cry_init(&s.cry, bm_cry_model_threshold(), CRY_CONFIRM_K, CRY_CONFIRM_N, CFG_CRY_RELEASE_N,
                CFG_CRY_SUPPRESS_MS);
    bm_alarm_init(&s.alarm);
    uint32_t csr = 0;
    emit(BM_EV_BOOT, BM_ST_POINT, bm_time_ms(), false, 0, false, 0, false, 0, bm_reset_cause(&csr));
    s.last_report_ms = bm_time_ms();
    for (;;) {
        mon_msg_t m;
        if (xQueueReceive(g_mon_q, &m, pdMS_TO_TICKS(100)) == pdTRUE) {
            switch (m.kind) {
            case MSG_ENV: on_env(&m.u.env, m.t_ms); break;
            case MSG_MOTION:
                emit(BM_EV_DEVICE_MOVED, BM_ST_POINT, m.t_ms, true, m.u.env.tilt_deg, false, 0, false, 0, NULL);
                bm_alarm_raise(&s.alarm, BM_AL_PLACEMENT, g_state.last_event_seq);
                bm_alarm_clear(&s.alarm, BM_AL_PLACEMENT);      /* point event: notify, no latched alarm */
                break;
            case MSG_CRY_WIN: on_cry(&m.u.cry, m.t_ms); break;
            case MSG_KEY: on_key(m.u.key, m.t_ms); break;
            case MSG_REMOTE_ACK:
                if (bm_alarm_ack_seq(&s.alarm, m.u.ack_seq)) bm_log("#ACK,remote,seq=%lu", (unsigned long)m.u.ack_seq);
                break;
            case MSG_NET_STATE:
                if (m.u.net_up && !s.net_up) emit(BM_EV_WIFI_RESTORED, BM_ST_POINT, m.t_ms, false, 0, false, 0, false, 0, NULL);
                s.net_up = m.u.net_up;
                break;
            default: break;
            }
        }
        uint32_t now = bm_time_ms();
        if (s.test_active && (int32_t)(now - s.test_until_ms) >= 0) {
            s.test_active = false;
            bm_alarm_clear(&s.alarm, BM_AL_TEST);
        }
        if ((uint32_t)(now - s.last_report_ms) >= CFG_REPORT_PERIOD_MS) {
            s.last_report_ms = now;
            push_reading(now);
        }
        bool any_fault = s.fault_temp || s.fault_light || s.fault_imu || s.fault_audio;
        bool any_alarm = s.alarm.active_count[BM_AL_CRY] || s.alarm.active_count[BM_AL_ENV] ||
                         s.alarm.active_count[BM_AL_TEST] || s.alarm.active_count[BM_AL_PLACEMENT];
        xSemaphoreTake(g_state_mtx, portMAX_DELAY);
        g_state.env = s.env;
        g_state.env_t_ms = s.env_t_ms;
        g_state.cry_prob = s.cry_prob;
        g_state.cry_active = s.cry.active;
        g_state.audio_ok = !s.fault_audio && s.audio_windows + s.audio_bad_windows > 0;
        g_state.state = any_fault ? "fault" : any_alarm ? "alert" : "normal";
        g_state.pattern = bm_alarm_pattern(&s.alarm);
        g_state.any_sounding = g_state.pattern != BM_BUZ_OFF;
        g_state.net_up = s.net_up;
        xSemaphoreGive(g_state_mtx);
#ifdef BM_ALARM_TRACE
        /* F5 diagnostic visibility: log the active condition counts whenever one changes, so the TEST condition can
         * be followed independently of room alarms (e.g. rh_high). Logging only; alarms/thresholds unchanged. */
        {
            static uint8_t last[5] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
            uint8_t now5[5] = {s.alarm.active_count[BM_AL_TEST], s.alarm.active_count[BM_AL_ENV],
                               s.alarm.active_count[BM_AL_PLACEMENT], s.alarm.active_count[BM_AL_CRY],
                               s.alarm.active_count[BM_AL_FAULT]};
            if (memcmp(now5, last, sizeof now5) != 0) {
                memcpy(last, now5, sizeof last);
                bm_log("#ALM,t=%lu,test=%u,env=%u,place=%u,cry=%u,fault=%u,state=%s", (unsigned long)now, now5[0],
                       now5[1], now5[2], now5[3], now5[4], (any_fault ? "fault" : any_alarm ? "alert" : "normal"));
            }
        }
#endif
    }
}
