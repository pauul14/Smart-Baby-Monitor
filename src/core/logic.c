/*
 * logic.c - names, hysteresis detector, cry confirmation, alarm manager,
 * retention queue and device-motion detector. Portable C11, no HAL/RTOS.
 */
#include "bm_core.h"
#include <math.h>
#include <string.h>

/* ---- names (must match backend/app/schemas.py) ----------------------------- */
static const char *const EV_NAMES[BM_EV__COUNT] = {
    "boot", "cry", "temp_high", "temp_low", "rh_high", "rh_low", "light_change",
    "obstruction", "device_moved", "sensor_fault", "audio_fault", "wifi_restored",
    "queue_overflow", "local_ack", "test_alarm",
};

const char *bm_event_type_name(bm_event_type_t t) { return (unsigned)t < BM_EV__COUNT ? EV_NAMES[t] : "boot"; }

const char *bm_event_state_name(bm_event_state_t s)
{
    return s == BM_ST_START ? "start" : s == BM_ST_END ? "end" : "point";
}

const char *bm_quality_name(bm_quality_t q)
{
    switch (q) {
    case BM_Q_OK: return "ok";
    case BM_Q_STALE: return "stale";
    case BM_Q_FAULT: return "fault";
    default: return "unknown";
    }
}

/* ---- hysteresis ------------------------------------------------------------ */
void bm_hyst_init(bm_hyst_t *h, float on, float off, bool high_side, uint32_t dwell_ms)
{
    memset(h, 0, sizeof *h);
    h->on_level = on;
    h->off_level = off;
    h->high_side = high_side;
    h->dwell_ms = dwell_ms;
}

int bm_hyst_update(bm_hyst_t *h, float value, bool valid, uint32_t now_ms)
{
    if (!valid || value != value) {        /* invalid or NaN: hold state */
        h->pending = false;
        return 0;
    }
    bool want;
    if (!h->active) {
        want = h->high_side ? value >= h->on_level : value <= h->on_level;
    } else {
        bool cleared = h->high_side ? value < h->off_level : value > h->off_level;
        want = !cleared;
    }
    if (want == h->active) {
        h->pending = false;
        return 0;
    }
    if (!h->pending) {
        h->pending = true;
        h->pending_since = now_ms;
    }
    if ((uint32_t)(now_ms - h->pending_since) >= h->dwell_ms) {
        h->active = want;
        h->pending = false;
        return want ? +1 : -1;
    }
    return 0;
}

/* ---- cry confirmation ------------------------------------------------------ */
void bm_cry_init(bm_cry_t *c, float threshold, uint8_t k, uint8_t n, uint8_t release_n, uint32_t suppress_ms)
{
    memset(c, 0, sizeof *c);
    c->threshold = threshold;
    c->confirm_n = n > 16 ? 16 : (n ? n : 1);
    c->confirm_k = k > c->confirm_n ? c->confirm_n : (k ? k : 1);
    c->release_n = release_n ? release_n : 1;
    c->suppress_ms = suppress_ms;
}

static uint8_t popcount16(uint16_t v)
{
    uint8_t n = 0;
    while (v) { n += v & 1u; v >>= 1; }
    return n;
}

bm_cry_result_t bm_cry_update(bm_cry_t *c, float prob, bool valid, uint32_t now_ms)
{
    bm_cry_result_t r = {0, false, 0.0f};
    bool pos = valid && prob == prob && prob >= c->threshold;
    uint16_t mask = (uint16_t)((1u << c->confirm_n) - 1u);
    c->history = (uint16_t)(((c->history << 1) | (pos ? 1u : 0u)) & mask);
    if (c->filled < c->confirm_n) c->filled++;

    if (c->active) {
        if (pos) {
            c->negatives = 0;
            if (prob > c->episode_peak) c->episode_peak = prob;
        } else if (++c->negatives >= c->release_n) {
            c->active = false;
            c->negatives = 0;
            r.transition = -1;
            r.confidence = c->episode_peak;
        }
        return r;
    }
    if (pos && popcount16(c->history) >= c->confirm_k) {
        if (c->ever_started && (uint32_t)(now_ms - c->last_start_ms) < c->suppress_ms) {
            r.suppressed = true;     /* too soon after the previous episode started */
            return r;
        }
        c->active = true;
        c->ever_started = true;
        c->last_start_ms = now_ms;
        c->negatives = 0;
        c->episode_peak = prob;
        r.transition = +1;
        r.confidence = prob;         /* caller may replace with a windowed mean */
    }
    return r;
}

/* ---- alarm manager --------------------------------------------------------- */
void bm_alarm_init(bm_alarm_t *a) { memset(a, 0, sizeof *a); }

void bm_alarm_raise(bm_alarm_t *a, bm_alarm_kind_t kind, uint32_t seq)
{
    if ((unsigned)kind >= BM_AL__COUNT) return;
    if (a->active_count[kind] < 255) a->active_count[kind]++;
    a->acked[kind] = false;
    a->ref_seq[kind] = seq;
    a->has_ref[kind] = true;
}

void bm_alarm_clear(bm_alarm_t *a, bm_alarm_kind_t kind)
{
    if ((unsigned)kind >= BM_AL__COUNT) return;
    if (a->active_count[kind]) a->active_count[kind]--;
    if (!a->active_count[kind]) {
        a->acked[kind] = false;
        a->has_ref[kind] = false;
    }
}

bool bm_alarm_sounding(const bm_alarm_t *a, bm_alarm_kind_t kind)
{
    return a->active_count[kind] > 0 && !a->acked[kind];
}

int bm_alarm_ack_all(bm_alarm_t *a, uint32_t *out_seqs, int max)
{
    int n = 0;
    for (int k = 0; k < BM_AL__COUNT; k++) {
        if (bm_alarm_sounding(a, (bm_alarm_kind_t)k)) {
            a->acked[k] = true;
            if (a->has_ref[k] && n < max) out_seqs[n++] = a->ref_seq[k];
        }
    }
    return n;
}

bool bm_alarm_ack_seq(bm_alarm_t *a, uint32_t seq)
{
    for (int k = 0; k < BM_AL__COUNT; k++) {
        if (a->active_count[k] && a->has_ref[k] && a->ref_seq[k] == seq) {
            a->acked[k] = true;
            return true;
        }
    }
    return false;
}

bm_buzz_pattern_t bm_alarm_pattern(const bm_alarm_t *a)
{
    if (bm_alarm_sounding(a, BM_AL_CRY) || bm_alarm_sounding(a, BM_AL_TEST)) return BM_BUZ_CRY;
    if (bm_alarm_sounding(a, BM_AL_FAULT)) return BM_BUZ_FAULT;
    if (bm_alarm_sounding(a, BM_AL_ENV)) return BM_BUZ_ENV;
    if (bm_alarm_sounding(a, BM_AL_PLACEMENT)) return BM_BUZ_PLACEMENT;
    return BM_BUZ_OFF;
}

bool bm_buzz_level(bm_buzz_pattern_t p, uint32_t t)
{
    switch (p) {
    case BM_BUZ_CRY: return (t % 600u) < 300u;                          /* 300 ms on / 300 off */
    case BM_BUZ_FAULT: { uint32_t x = t % 3000u; return x < 150u || (x >= 300u && x < 450u); }
    case BM_BUZ_ENV: return (t % 5000u) < 200u;                         /* short beep every 5 s */
    case BM_BUZ_PLACEMENT: return (t % 10000u) < 100u;                  /* tick every 10 s */
    default: return false;
    }
}

/* ---- retention queue ------------------------------------------------------- */
void bm_evq_init(bm_evq_t *q)
{
    memset(q, 0, sizeof *q);
    q->next_seq = 1;
}

uint16_t bm_evq_count(const bm_evq_t *q) { return q->count; }

const bm_record_t *bm_evq_at(const bm_evq_t *q, uint16_t i)
{
    if (i >= q->count) return NULL;
    return &q->rec[(q->head + i) % BM_EVQ_CAP];
}

static void evq_remove_at(bm_evq_t *q, uint16_t i)
{
    /* shift newer records down by one (queue order is seq order) */
    for (uint16_t j = i; j + 1u < q->count; j++) {
        q->rec[(q->head + j) % BM_EVQ_CAP] = q->rec[(q->head + j + 1u) % BM_EVQ_CAP];
    }
    q->count--;
}

uint32_t bm_evq_push(bm_evq_t *q, bm_record_t *r)
{
    if (q->count == BM_EVQ_CAP) {
        uint16_t victim = 0;
        bool found = false;
        for (uint16_t i = 0; i < q->count; i++) {
            if (bm_evq_at(q, i)->kind == BM_REC_READING) { victim = i; found = true; break; }
        }
        if (found) q->dropped_readings++;
        else q->dropped_events++;
        evq_remove_at(q, victim);
    }
    r->seq = q->next_seq++;
    q->rec[(q->head + q->count) % BM_EVQ_CAP] = *r;
    q->count++;
    return r->seq;
}

uint16_t bm_evq_confirm(bm_evq_t *q, uint32_t first_sent, uint32_t through)
{
    uint16_t removed = 0;
    uint16_t i = 0;
    while (i < q->count) {
        const bm_record_t *r = bm_evq_at(q, i);
        if (r->seq >= first_sent && r->seq <= through) {
            if (i == 0) {
                q->head = (uint16_t)((q->head + 1u) % BM_EVQ_CAP);
                q->count--;
            } else {
                evq_remove_at(q, i);
            }
            removed++;
        } else {
            i++;
        }
    }
    return removed;
}

/* ---- motion ---------------------------------------------------------------- */
static bool unit(const float v[3], float out[3])
{
    float n = sqrtf(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
    if (!(n > 0.5f && n < 1.5f)) return false;      /* not ~1 g: in motion or bad data */
    out[0] = v[0] / n; out[1] = v[1] / n; out[2] = v[2] / n;
    return true;
}

static float angle_deg(const float a[3], const float b[3])
{
    float d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    if (d > 1.0f) d = 1.0f;
    if (d < -1.0f) d = -1.0f;
    return acosf(d) * 57.29578f;
}

void bm_motion_init(bm_motion_t *m, float moved_deg, uint32_t settle_ms)
{
    memset(m, 0, sizeof *m);
    m->moved_deg = moved_deg;
    m->settle_ms = settle_ms;
}

bool bm_motion_update(bm_motion_t *m, const float acc_g[3], bool valid, uint32_t now_ms)
{
    float u[3];
    if (!valid || !unit(acc_g, u)) {
        m->stable_since = now_ms;            /* restart the settle timer */
        return false;
    }
    /* stability: direction within 3 degrees of the running stable direction */
    if (angle_deg(u, m->stable_dir) > 3.0f) {
        memcpy(m->stable_dir, u, sizeof u);
        m->stable_since = now_ms;
    }
    bool stable = (uint32_t)(now_ms - m->stable_since) >= m->settle_ms;
    if (!m->has_ref) {
        if (stable) {
            memcpy(m->ref, m->stable_dir, sizeof m->ref);
            m->has_ref = true;
        }
        m->last_tilt_deg = 0.0f;
        return false;
    }
    m->last_tilt_deg = angle_deg(u, m->ref);
    bool event = false;
    if (!m->moved_reported && m->last_tilt_deg >= m->moved_deg) {
        m->moved_reported = true;
        event = true;
    }
    if (m->moved_reported && stable) {      /* new placement settled: re-reference */
        memcpy(m->ref, m->stable_dir, sizeof m->ref);
        m->moved_reported = false;
        m->last_tilt_deg = 0.0f;
    }
    return event;
}
