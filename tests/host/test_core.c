/*
 * test_core.c - host unit tests for src/core (SYNTHETIC inputs, offline).
 * Build: tools/run_offline_checks.py (MinGW gcc from PlatformIO). Optional argv[1]:
 * path to write a sample telemetry JSON for the backend-schema contract test.
 */
#include "bm_core.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int g_fail, g_checks;
#define CHECK(c) do { g_checks++; if (!(c)) { g_fail++; printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

static void test_hyst(void)
{
    bm_hyst_t h;
    bm_hyst_init(&h, 32.0f, 31.0f, true, 10000);
    CHECK(bm_hyst_update(&h, 33.0f, true, 0) == 0);          /* pending */
    CHECK(bm_hyst_update(&h, 33.0f, true, 9999) == 0);
    CHECK(bm_hyst_update(&h, 33.0f, true, 10000) == +1);     /* dwell satisfied */
    CHECK(h.active);
    CHECK(bm_hyst_update(&h, 31.5f, true, 11000) == 0);      /* inside band: stays active */
    CHECK(bm_hyst_update(&h, 30.9f, true, 12000) == 0);      /* below off: pending end */
    CHECK(bm_hyst_update(&h, 31.2f, true, 15000) == 0);      /* back in band: cancels pending */
    CHECK(!h.pending);
    CHECK(bm_hyst_update(&h, 30.0f, true, 16000) == 0);
    CHECK(bm_hyst_update(&h, 30.0f, false, 20000) == 0);     /* invalid sample cancels pending */
    CHECK(h.active);
    CHECK(bm_hyst_update(&h, 30.0f, true, 21000) == 0);
    CHECK(bm_hyst_update(&h, 30.0f, true, 31000) == -1);
    CHECK(!h.active);
    CHECK(bm_hyst_update(&h, NAN, true, 40000) == 0);        /* NaN treated as invalid */
    /* low-side */
    bm_hyst_init(&h, 18.0f, 19.0f, false, 0);
    CHECK(bm_hyst_update(&h, 17.9f, true, 0) == +1);
    CHECK(bm_hyst_update(&h, 18.5f, true, 1) == 0);
    CHECK(bm_hyst_update(&h, 19.1f, true, 2) == -1);
    /* wrap-around of the uptime counter */
    bm_hyst_init(&h, 1.0f, 0.5f, true, 100);
    CHECK(bm_hyst_update(&h, 2.0f, true, 0xFFFFFFC0u) == 0);
    CHECK(bm_hyst_update(&h, 2.0f, true, 0x00000030u) == +1);
}

static void test_cry(void)
{
    bm_cry_t c;
    bm_cry_init(&c, 0.7f, 2, 3, 3, 60000);
    bm_cry_result_t r;
    r = bm_cry_update(&c, 0.9f, true, 1000);  CHECK(r.transition == 0);     /* 1 of 3 */
    r = bm_cry_update(&c, 0.2f, true, 2000);  CHECK(r.transition == 0);
    r = bm_cry_update(&c, 0.8f, true, 3000);  CHECK(r.transition == +1);    /* 2 of last 3 */
    r = bm_cry_update(&c, 0.95f, true, 4000); CHECK(r.transition == 0);
    r = bm_cry_update(&c, 0.1f, true, 5000);  CHECK(r.transition == 0);
    r = bm_cry_update(&c, 0.1f, false, 6000); CHECK(r.transition == 0);    /* invalid = negative */
    r = bm_cry_update(&c, 0.1f, true, 7000);  CHECK(r.transition == -1);
    CHECK(fabsf(r.confidence - 0.95f) < 1e-6f);                             /* episode peak */
    /* re-trigger within suppression: blocked and reported */
    bm_cry_update(&c, 0.9f, true, 8000);
    r = bm_cry_update(&c, 0.9f, true, 9000);  CHECK(r.transition == 0 && r.suppressed);
    /* after suppression window: new episode */
    r = bm_cry_update(&c, 0.9f, true, 63001); CHECK(r.transition == +1);
    /* a single isolated positive never starts */
    bm_cry_init(&c, 0.7f, 2, 3, 3, 0);
    r = bm_cry_update(&c, 0.99f, true, 0); CHECK(r.transition == 0);
    r = bm_cry_update(&c, 0.10f, true, 1); CHECK(r.transition == 0);
    r = bm_cry_update(&c, 0.10f, true, 2); CHECK(r.transition == 0);
    r = bm_cry_update(&c, 0.99f, true, 3); CHECK(r.transition == 0);
    /* positives exactly at threshold count; NaN never counts */
    bm_cry_init(&c, 0.5f, 1, 1, 1, 0);
    r = bm_cry_update(&c, NAN, true, 0); CHECK(r.transition == 0);
    r = bm_cry_update(&c, 0.5f, true, 1); CHECK(r.transition == +1);
}

static void test_alarm(void)
{
    bm_alarm_t a;
    bm_alarm_init(&a);
    CHECK(bm_alarm_pattern(&a) == BM_BUZ_OFF);
    bm_alarm_raise(&a, BM_AL_ENV, 10);
    CHECK(bm_alarm_pattern(&a) == BM_BUZ_ENV);
    bm_alarm_raise(&a, BM_AL_CRY, 11);
    CHECK(bm_alarm_pattern(&a) == BM_BUZ_CRY);           /* cry has priority */
    uint32_t seqs[4];
    int n = bm_alarm_ack_all(&a, seqs, 4);
    CHECK(n == 2 && seqs[0] == 11 && seqs[1] == 10);
    CHECK(bm_alarm_pattern(&a) == BM_BUZ_OFF);           /* acked: silent */
    CHECK(bm_alarm_ack_all(&a, seqs, 4) == 0);            /* nothing new to ack */
    bm_alarm_raise(&a, BM_AL_CRY, 20);                    /* new episode re-arms only cry */
    CHECK(bm_alarm_pattern(&a) == BM_BUZ_CRY);
    CHECK(bm_alarm_ack_seq(&a, 20));                      /* remote ack from app */
    CHECK(bm_alarm_pattern(&a) == BM_BUZ_OFF);
    CHECK(!bm_alarm_ack_seq(&a, 999));
    bm_alarm_clear(&a, BM_AL_CRY);
    bm_alarm_clear(&a, BM_AL_CRY);
    bm_alarm_clear(&a, BM_AL_ENV);
    CHECK(a.active_count[BM_AL_CRY] == 0 && a.active_count[BM_AL_ENV] == 0);
    bm_alarm_raise(&a, BM_AL_FAULT, 30);
    CHECK(bm_buzz_level(BM_BUZ_FAULT, 0) && !bm_buzz_level(BM_BUZ_FAULT, 200) && bm_buzz_level(BM_BUZ_FAULT, 350));
    CHECK(bm_buzz_level(BM_BUZ_CRY, 0) && !bm_buzz_level(BM_BUZ_CRY, 300));
    CHECK(!bm_buzz_level(BM_BUZ_OFF, 0));
}

static bm_record_t ev(bm_event_type_t t)
{
    bm_record_t r;
    memset(&r, 0, sizeof r);
    r.kind = BM_REC_EVENT;
    r.u.e.type = (uint8_t)t;
    return r;
}

static bm_record_t rd(float temp)
{
    bm_record_t r;
    memset(&r, 0, sizeof r);
    r.kind = BM_REC_READING;
    r.u.r.temp_c = temp;
    r.u.r.q_temp = BM_Q_OK;
    return r;
}

static void test_evq(void)
{
    static bm_evq_t q;
    bm_evq_init(&q);
    bm_record_t r = ev(BM_EV_BOOT);
    CHECK(bm_evq_push(&q, &r) == 1);
    for (int i = 0; i < BM_EVQ_CAP - 1; i++) {
        r = (i % 2) ? ev(BM_EV_CRY) : rd(20.0f + (float)i);
        bm_evq_push(&q, &r);
    }
    CHECK(bm_evq_count(&q) == BM_EVQ_CAP);
    r = ev(BM_EV_TEMP_HIGH);
    uint32_t s = bm_evq_push(&q, &r);                    /* full: oldest reading dropped */
    CHECK(s == BM_EVQ_CAP + 1);
    CHECK(q.dropped_readings == 1 && q.dropped_events == 0);
    CHECK(bm_evq_at(&q, 0)->kind == BM_REC_EVENT && bm_evq_at(&q, 0)->seq == 1);   /* boot event kept */
    for (uint16_t i = 1; i < bm_evq_count(&q); i++) CHECK(bm_evq_at(&q, i)->seq > bm_evq_at(&q, i - 1)->seq);
    /* confirm a sent batch: seqs 1..10 */
    uint16_t before = bm_evq_count(&q);
    uint16_t removed = bm_evq_confirm(&q, 1, 10);
    CHECK(removed == 9);                                 /* seq 2 (a reading) was dropped earlier */
    CHECK(bm_evq_count(&q) == before - removed);
    CHECK(bm_evq_at(&q, 0)->seq == 11);
    /* records pushed after the batch was built are not confirmed by an older range */
    CHECK(bm_evq_confirm(&q, 1000, 2000) == 0);
    /* event-only queue overflow drops the oldest event and counts it */
    bm_evq_init(&q);
    for (int i = 0; i < BM_EVQ_CAP + 3; i++) { r = ev(BM_EV_CRY); bm_evq_push(&q, &r); }
    CHECK(q.dropped_events == 3 && bm_evq_at(&q, 0)->seq == 4);
}

static void test_motion(void)
{
    bm_motion_t m;
    bm_motion_init(&m, 20.0f, 2000);
    float flat[3] = {0, 0, 1}, tilted[3] = {0, 0.5f, 0.866f}, shake[3] = {0, 0, 2.5f};
    uint32_t t = 0;
    for (; t <= 2500; t += 100) CHECK(!bm_motion_update(&m, flat, true, t));
    CHECK(m.has_ref);
    CHECK(!bm_motion_update(&m, shake, true, t));         /* non-1g sample ignored */
    bool moved = false;
    for (int i = 0; i < 5; i++) { moved |= bm_motion_update(&m, tilted, true, t); t += 100; }
    CHECK(moved);
    CHECK(fabsf(m.last_tilt_deg - 30.0f) < 1.0f);
    int events = 0;
    for (int i = 0; i < 40; i++) { events += bm_motion_update(&m, tilted, true, t); t += 100; }
    CHECK(events == 0);                                   /* once per placement change */
    CHECK(m.last_tilt_deg < 1.0f);                        /* re-referenced after settling */
    CHECK(!bm_motion_update(&m, flat, false, t));         /* invalid data never reports */
}

static void test_json(const char *sample_path)
{
    static bm_evq_t q;
    bm_evq_init(&q);
    bm_record_t r = rd(27.25f);
    r.u.r.rh_pct = 61.0f; r.u.r.q_rh = BM_Q_OK;
    r.u.r.lux = 120.5f; r.u.r.q_light = BM_Q_OK;
    r.u.r.prox = 12; r.u.r.q_prox = BM_Q_OK;
    r.u.r.q_imu = BM_Q_FAULT;                             /* fault -> null value */
    r.uptime_ms = 4000;
    bm_evq_push(&q, &r);
    r = ev(BM_EV_CRY);
    r.u.e.state = BM_ST_START; r.u.e.has_conf = true; r.u.e.confidence = 0.913f; r.uptime_ms = 4500;
    strcpy(r.u.e.detail, "win=3 \"q\"\\x");
    bm_evq_push(&q, &r);
    r = ev(BM_EV_LOCAL_ACK); r.u.e.has_ref = true; r.u.e.ref_seq = 2; r.uptime_ms = 4800;
    bm_evq_push(&q, &r);
    const char *faults[] = {"imu", NULL};
    uint32_t acks[] = {7};
    bm_tel_header_t h = {.device_id = "rtspark-01", .boot_id = 123456, .uptime_ms = 5000, .state = "alert",
                         .fw = "0.2.0", .wifi_rssi = -61, .heap_free = 1000, .heap_min = 900,
                         .faults = faults, .include_cfg = true, .temp_high_c = 32, .temp_low_c = 18,
                         .rh_high_pct = 85, .rh_low_pct = 25, .hyst_temp_c = 1, .hyst_rh_pct = 3,
                         .cry_threshold = 0.7f, .cry_confirm_windows = 2, .cry_suppress_s = 60,
                         .report_period_s = 5, .acks_applied = acks, .n_acks_applied = 1};
    char buf[2048];
    uint16_t n = 0;
    int len = bm_json_telemetry(buf, sizeof buf, &h, &q, 16, &n);
    CHECK(len > 0 && n == 3);
    CHECK(strstr(buf, "\"tilt_deg\":null") != NULL);
    CHECK(strstr(buf, "\"temp_c\":27.25") != NULL);
    CHECK(strstr(buf, "\"confidence\":0.913") != NULL);
    CHECK(strstr(buf, "win=3 \\\"q\\\"\\\\x") != NULL);   /* escaped quote and backslash */
    if (sample_path) {
        FILE *f = fopen(sample_path, "wb");
        if (f) { fwrite(buf, 1, (size_t)len, f); fclose(f); }
    }
    /* small buffer: fewer records but still valid (ends with "]}") */
    char small[700];
    len = bm_json_telemetry(small, sizeof small, &h, &q, 16, &n);
    CHECK(len > 0 && n < 3 && small[len - 1] == '}' && small[len - 2] == ']');
    CHECK(bm_json_telemetry(small, 40, &h, &q, 16, &n) == -1);
    /* max_records bounds the batch */
    len = bm_json_telemetry(buf, sizeof buf, &h, &q, 1, &n);
    CHECK(len > 0 && n == 1);

    /* response parsing */
    bm_tel_response_t o;
    const char *resp = "{\"server_time_ms\": 1800000000123, \"stored_through\": 3, \"duplicates\": 0,"
                       " \"pending_acks\": [{\"alert_id\": 9, \"event_seq\": 2, \"boot_id\": 123456}]}";
    CHECK(bm_json_parse_response(resp, strlen(resp), &o));
    CHECK(o.server_time_ms == 1800000000123ULL && o.has_stored_through && o.stored_through == 3);
    CHECK(o.n_acks == 1 && o.ack_alert_id[0] == 9 && o.ack_event_seq[0] == 2 && o.ack_boot_id[0] == 123456);
    const char *r2 = "{\"pending_acks\":[],\"extra\":{\"a\":[1,2,{\"b\":\"x\\\"y\"}]},\"stored_through\":null,\"server_time_ms\":5}";
    CHECK(bm_json_parse_response(r2, strlen(r2), &o) && !o.has_stored_through && o.n_acks == 0);
    const char *bad[] = {"", "{", "{}", "[1]", "{\"server_time_ms\":}", "{\"server_time_ms\":12",
                         "{\"stored_through\":3}", "{\"server_time_ms\":99999999999999999999}",
                         "{\"server_time_ms\":1,\"pending_acks\":[{\"alert_id\":1}"};
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; i++) CHECK(!bm_json_parse_response(bad[i], strlen(bad[i]), &o));
    /* truncated input must not read past len */
    CHECK(!bm_json_parse_response(resp, 20, &o));
    /* deep nesting is rejected, not recursed without bound */
    char deep[200];
    strcpy(deep, "{\"server_time_ms\":1,\"x\":");
    for (int i = 0; i < 20; i++) strcat(deep, "[");
    CHECK(!bm_json_parse_response(deep, strlen(deep), &o));
}


/* ---- HW-03 regression tests (SYNTHETIC inputs modelled on the logged hardware sequences) ---- */

/* F5: two UP presses within the 10 s test window left ALERT latched until restart. */
static void test_f5_test_alarm_single(void)
{
    bm_alarm_t a;
    bm_alarm_init(&a);
    bm_alarm_raise(&a, BM_AL_TEST, 1);                    /* the OLD path: stacking ... */
    bm_alarm_raise(&a, BM_AL_TEST, 2);
    bm_alarm_clear(&a, BM_AL_TEST);
    CHECK(a.active_count[BM_AL_TEST] == 1);               /* ... one expiry left it active (= F5) */
    bm_alarm_init(&a);
    bm_alarm_raise(&a, BM_AL_ENV, 5);
    bm_alarm_retrigger(&a, BM_AL_TEST, 6);                /* UP */
    bm_alarm_retrigger(&a, BM_AL_TEST, 7);                /* UP again inside the window (or a bounce) */
    CHECK(a.active_count[BM_AL_TEST] == 1 && a.ref_seq[BM_AL_TEST] == 7);
    CHECK(bm_alarm_pattern(&a) == BM_BUZ_CRY);
    CHECK(bm_alarm_ack_seq(&a, 7));                        /* phone ack of the newest test event */
    CHECK(!bm_alarm_sounding(&a, BM_AL_TEST));
    bm_alarm_retrigger(&a, BM_AL_TEST, 8);                 /* a new press re-arms the sound */
    CHECK(bm_alarm_sounding(&a, BM_AL_TEST));
    bm_alarm_clear(&a, BM_AL_TEST);                        /* single expiry ends it */
    CHECK(a.active_count[BM_AL_TEST] == 0 && !bm_alarm_sounding(&a, BM_AL_TEST));
    CHECK(a.active_count[BM_AL_ENV] == 1);                 /* other kinds untouched */
}

/* F3: falling-edge-only 40 ms filter accepted release bounce 135-240 ms after the press as a 2nd press. */
static void test_f3_key_debounce(void)
{
    bm_key_db_t d;
    memset(&d, 0, sizeof d);
    CHECK(bm_key_edge(&d, true, 0, 50000));               /* press */
    CHECK(!bm_key_edge(&d, false, 800, 50000));           /* press bounce */
    CHECK(!bm_key_edge(&d, true, 1600, 50000));
    CHECK(!bm_key_edge(&d, false, 186000, 50000));        /* release (HW-03: 2nd #KEY 186 ms after the 1st) */
    CHECK(!bm_key_edge(&d, true, 186900, 50000));         /* release bounce: NOT a press */
    CHECK(!bm_key_edge(&d, false, 187700, 50000));
    CHECK(bm_key_edge(&d, true, 400000, 50000));          /* the next real press is accepted */
    CHECK(!bm_key_edge(&d, true, 450000, 50000));         /* held: coalesced edges read LOW -> ignored */
    CHECK(!bm_key_edge(&d, false, 600000, 50000));
    CHECK(bm_key_edge(&d, true, 700000, 50000));          /* deliberate double press 100 ms apart: 2 presses */
    CHECK(!bm_key_edge(&d, false, 0xFFFFFF00u, 50000));   /* microsecond counter wrap */
    CHECK(!bm_key_edge(&d, true, 0x00000100u, 50000));    /* 512 us later: bounce */
    CHECK(!bm_key_edge(&d, false, 0x00000200u, 50000));
    CHECK(bm_key_edge(&d, true, 0x0000C600u, 50000));     /* ~50.2 ms after the last release */
}

/* F6: after the AP returned the RW007 re-associated, its CONNECT was discarded and JOIN retried forever. */
static void test_f6_rejoin_policy(void)
{
    CHECK(bm_rejoin_action(true, 0, 2) == BM_RJ_LINK_UP);
    CHECK(bm_rejoin_action(true, 7, 2) == BM_RJ_LINK_UP);
    CHECK(bm_rejoin_action(false, 0, 2) == BM_RJ_JOIN);
    CHECK(bm_rejoin_action(false, 1, 2) == BM_RJ_JOIN);
    CHECK(bm_rejoin_action(false, 2, 2) == BM_RJ_RESET_MODULE);
    CHECK(bm_rejoin_action(false, 13, 2) == BM_RJ_RESET_MODULE);
    CHECK(bm_rejoin_action(false, 13, 0) == BM_RJ_JOIN);  /* 0 = never reset */
}

static bm_tel_header_t f1_header(void)
{
    bm_tel_header_t h = {.device_id = "rtspark-01", .boot_id = 1134211391u, .uptime_ms = 760000, .state = "normal",
                         .fw = "0.2.0", .heap_free = 22312, .heap_min = 18968, .faults = NULL, .include_cfg = false};
    return h;
}

/* F1: post 112 (HW-03 step D) = 4 readings, the test-alarm event 148, 16+ readings; the body filled during the
 * readings pass, event 148 was not written but seq 144..160 was confirmed -> event lost on the board. */
static void test_f1_upload_confirm(void)
{
    static bm_evq_t q;
    bm_evq_init(&q);
    q.next_seq = 144;
    bm_record_t r;
    for (int i = 0; i < 4; i++) { r = rd(31.5f); r.u.r.rh_pct = 83.1f; r.u.r.q_rh = BM_Q_OK; bm_evq_push(&q, &r); }
    r = ev(BM_EV_TEST_ALARM); r.u.e.has_value = true; r.u.e.value = 3; strcpy(r.u.e.detail, "button");
    uint32_t ev_seq = bm_evq_push(&q, &r);
    CHECK(ev_seq == 148);
    for (int i = 0; i < 19; i++) {
        r = rd(31.5f); r.u.r.rh_pct = 83.1f; r.u.r.q_rh = BM_Q_OK; r.u.r.lux = 0.4f; r.u.r.q_light = BM_Q_OK;
        r.u.r.q_prox = BM_Q_OK; r.u.r.q_imu = BM_Q_OK; r.uptime_ms = 700000u + (uint32_t)i * 5000u;
        bm_evq_push(&q, &r);
    }
    bm_tel_header_t h = f1_header();
    static char body[3072];
    uint32_t seqs[24];
    uint16_t n = 0;
    int len = bm_json_telemetry_seqs(body, sizeof body, &h, &q, 24, &n, seqs);
    CHECK(len > 0 && n > 0 && n < 24);                     /* body is full: not every record fits */
    bool has_ev = false;
    for (uint16_t i = 0; i < n; i++) has_ev |= seqs[i] == 148;
    CHECK(has_ev);                                         /* events packed first: the alarm is in the body */
    CHECK(strstr(body, "\"events\":[") < strstr(body, "\"readings\":["));
    uint32_t max_sent = 0;
    for (uint16_t i = 0; i < n; i++) if (seqs[i] > max_sent) max_sent = seqs[i];
    uint16_t before = bm_evq_count(&q);
    CHECK(bm_evq_confirm_list(&q, seqs, n, max_sent) == n);   /* exactly the written records */
    CHECK(bm_evq_count(&q) == before - n);
    for (uint16_t i = 0; i < bm_evq_count(&q); i++) {          /* everything left was NOT sent */
        bool sent = false;
        for (uint16_t k = 0; k < n; k++) sent |= seqs[k] == bm_evq_at(&q, i)->seq;
        CHECK(!sent);
    }
    /* a record inside the sent seq RANGE but not written must survive (the old range confirm removed it) */
    bm_evq_init(&q);
    for (int i = 0; i < 5; i++) { r = rd(20.0f); bm_evq_push(&q, &r); }   /* seqs 1..5 */
    uint32_t partial[] = {1, 2, 4, 5};                                     /* 3 not written */
    CHECK(bm_evq_confirm_list(&q, partial, 4, 5) == 4);
    CHECK(bm_evq_count(&q) == 1 && bm_evq_at(&q, 0)->seq == 3);
    /* stored_through below some sent seqs: those stay queued for the next upload */
    bm_evq_init(&q);
    for (int i = 0; i < 4; i++) { r = rd(20.0f); bm_evq_push(&q, &r); }   /* 1..4 */
    uint32_t all[] = {1, 2, 3, 4};
    CHECK(bm_evq_confirm_list(&q, all, 4, 2) == 2 && bm_evq_at(&q, 0)->seq == 3);
    /* the legacy entry point still works (same body, events first) */
    uint16_t n2 = 0;
    CHECK(bm_json_telemetry(body, sizeof body, &h, &q, 24, &n2) > 0 && n2 == 2);
}

/* F4: the classifier must get exactly the LEFT slot; diagnostics must describe those samples. */
static void fill_stereo(int16_t *st, uint32_t frames, float l_amp, float l_dc, float r_amp, float r_dc, uint32_t t0)
{
    for (uint32_t i = 0; i < frames; i++) {
        float ph = 2.0f * 3.14159265f * 1000.0f * (float)(t0 + i) / 16000.0f;
        float l = l_dc + l_amp * sinf(ph), r = r_dc + r_amp * sinf(ph + 1.0f);
        l = l > 32767.0f ? 32767.0f : l < -32768.0f ? -32768.0f : l;
        r = r > 32767.0f ? 32767.0f : r < -32768.0f ? -32768.0f : r;
        st[2 * i] = (int16_t)lrintf(l);
        st[2 * i + 1] = (int16_t)lrintf(r);
    }
}

static void test_f4_mic_path(void)
{
    static int16_t st[2 * 256];
    int16_t mono[256];
    bm_pcm_acc_t al, ar, ain;
    bm_pcm_stats_t sl, sr, sin_;
    /* 1. tone on the LEFT slot (onboard mic), right slot = small noise floor (unplugged headset input) */
    bm_pcm_acc_reset(&al); bm_pcm_acc_reset(&ar); bm_pcm_acc_reset(&ain);
    for (uint32_t h = 0; h < 64; h++) {                    /* one model window = 64 halves */
        fill_stereo(st, 256, 3000.0f, -40.0f, 2.0f, 5.0f, h * 256u);
        bm_pcm_take_left(st, 256, mono);
        bm_pcm_acc_add(&al, &st[0], 256, 2); bm_pcm_acc_add(&ar, &st[1], 256, 2); bm_pcm_acc_add(&ain, mono, 256, 1);
        for (int i = 0; i < 256; i++) CHECK(mono[i] == st[2 * i]);   /* exact copy: no mix, gain or clip */
    }
    bm_pcm_acc_finish(&al, &sl); bm_pcm_acc_finish(&ar, &sr); bm_pcm_acc_finish(&ain, &sin_);
    CHECK(sin_.n == 16384 && sl.n == 16384 && sr.n == 16384);
    CHECK(fabsf(sin_.ac_rms - 3000.0f / sqrtf(2.0f)) < 5.0f);        /* sine RMS = A / sqrt 2, DC removed */
    CHECK(fabsf(sin_.dc + 40.0f) < 1.0f);
    CHECK(sin_.ac_rms == sl.ac_rms && sin_.dc == sl.dc && sin_.min == sl.min && sin_.max == sl.max);
    CHECK(sr.ac_rms < 2.0f && fabsf(sr.dc - 5.0f) < 1.0f);         /* right slot stays at its floor */
    CHECK(!sin_.stuck && sin_.clip == 0);
    /* 2. tone only on the RIGHT slot (what a swapped slot order would look like): input stays flat, and
     *    the per-slot numbers make the swap visible instead of hiding it in a mix */
    bm_pcm_acc_reset(&al); bm_pcm_acc_reset(&ar); bm_pcm_acc_reset(&ain);
    fill_stereo(st, 256, 1.0f, 0.0f, 3000.0f, 0.0f, 0);
    bm_pcm_take_left(st, 256, mono);
    bm_pcm_acc_add(&al, &st[0], 256, 2); bm_pcm_acc_add(&ar, &st[1], 256, 2); bm_pcm_acc_add(&ain, mono, 256, 1);
    bm_pcm_acc_finish(&al, &sl); bm_pcm_acc_finish(&ar, &sr); bm_pcm_acc_finish(&ain, &sin_);
    CHECK(sin_.ac_rms < 2.0f && sr.ac_rms > 2000.0f);
    /* 3. a large DC offset must not read as signal (RMS-with-DC was the old diagnostic's flaw) */
    bm_pcm_acc_reset(&ain);
    fill_stereo(st, 256, 0.0f, 20000.0f, 0.0f, 0.0f, 0);
    bm_pcm_take_left(st, 256, mono);
    bm_pcm_acc_add(&ain, mono, 256, 1);
    bm_pcm_acc_finish(&ain, &sin_);
    CHECK(sin_.ac_rms < 0.5f && fabsf(sin_.dc - 20000.0f) < 0.5f && sin_.stuck);   /* constant = stuck */
    /* 4. clipping counted at both rails */
    bm_pcm_acc_reset(&ain);
    fill_stereo(st, 256, 60000.0f, 0.0f, 0.0f, 0.0f, 0);
    bm_pcm_take_left(st, 256, mono);
    bm_pcm_acc_add(&ain, mono, 256, 1);
    bm_pcm_acc_finish(&ain, &sin_);
    CHECK(sin_.clip > 100 && sin_.max == 32767 && sin_.min == -32768 && !sin_.stuck);
    /* 5. empty accumulator: zeros, not stuck, no division by zero */
    bm_pcm_acc_reset(&ain);
    bm_pcm_acc_finish(&ain, &sin_);
    CHECK(sin_.n == 0 && !sin_.stuck && sin_.ac_rms == 0.0f);
}

int main(int argc, char **argv)
{
    test_hyst();
    test_cry();
    test_alarm();
    test_evq();
    test_motion();
    test_json(argc > 1 ? argv[1] : NULL);
    test_f1_upload_confirm();
    test_f3_key_debounce();
    test_f5_test_alarm_single();
    test_f6_rejoin_policy();
    test_f4_mic_path();
    printf("host core tests: %d checks, %d failures\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}
