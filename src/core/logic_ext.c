/*
 * logic_ext.c - host-tested logic added after hardware batch HW-03 (findings F1, F3, F5, F6).
 *
 * Kept OUT of logic.c on purpose: logic.c holds the cry confirmation logic and is hashed by
 * ml/freeze.py, so the frozen cry pipeline stays byte-identical ("FROZEN OK"). Nothing here
 * touches cry detection. Declarations: bm_core.h. Tests: tests/host/test_core.c (test_f*).
 */
#include "bm_core.h"
#include <math.h>
#include <string.h>

/* ---- alarm: single-condition kinds (F5) ---------------------------------------- */
void bm_alarm_retrigger(bm_alarm_t *a, bm_alarm_kind_t kind, uint32_t seq)
{
    if ((unsigned)kind >= BM_AL__COUNT) return;
    a->active_count[kind] = 1;          /* never stacked: one bm_alarm_clear() ends it */
    a->acked[kind] = false;
    a->ref_seq[kind] = seq;
    a->has_ref[kind] = true;
}

/* ---- retention queue: confirm exactly the records that were sent (F1) -------------- */
uint16_t bm_evq_confirm_list(bm_evq_t *q, const uint32_t *sent, uint16_t n, uint32_t through)
{
    /* Compact in place, keeping queue (= seq) order: survivors are copied down to the front. */
    uint16_t keep = 0, removed = 0;
    for (uint16_t i = 0; i < q->count; i++) {
        const bm_record_t *r = &q->rec[(q->head + i) % BM_EVQ_CAP];
        bool listed = false;
        for (uint16_t k = 0; k < n && !listed; k++) listed = sent[k] == r->seq;
        if (listed && r->seq <= through) {
            removed++;
            continue;
        }
        if (keep != i) q->rec[(q->head + keep) % BM_EVQ_CAP] = *r;
        keep++;
    }
    q->count = keep;
    return removed;
}

/* ---- keys: both-edge debouncer (F3) ------------------------------------------------ */
bool bm_key_edge(bm_key_db_t *d, bool low, uint32_t t_us, uint32_t min_release_us)
{
    if (!low) {                         /* released (or a bounce reading HIGH): restart the release timer */
        d->pressed = false;
        d->released_seen = true;
        d->t_release_us = t_us;
        return false;
    }
    if (d->pressed) return false;       /* still the same press */
    if (d->released_seen && (uint32_t)(t_us - d->t_release_us) < min_release_us) return false;   /* bounce */
    d->pressed = true;
    return true;
}

/* ---- PCM statistics (F4 microphone diagnostics) ------------------------------------- */
void bm_pcm_acc_reset(bm_pcm_acc_t *a)
{
    memset(a, 0, sizeof *a);
    a->min = 32767;
    a->max = -32768;
}

void bm_pcm_acc_add(bm_pcm_acc_t *a, const int16_t *x, uint32_t n, uint32_t stride)
{
    for (uint32_t i = 0; i < n; i++) {
        int32_t v = x[i * stride];
        a->sum += v;
        a->sum2 += (uint64_t)((int64_t)v * v);
        if (v < a->min) a->min = (int16_t)v;
        if (v > a->max) a->max = (int16_t)v;
        if (v == 32767 || v == -32768) a->clip++;
    }
    a->n += n;
}

void bm_pcm_acc_finish(const bm_pcm_acc_t *a, bm_pcm_stats_t *out)
{
    memset(out, 0, sizeof *out);
    out->n = a->n;
    out->clip = a->clip;
    if (!a->n) return;
    /* double: E[x^2] - mean^2 loses all precision in float when a DC offset dominates (once per window) */
    double mean = (double)a->sum / (double)a->n;
    double var = (double)a->sum2 / (double)a->n - mean * mean;
    out->dc = (float)mean;
    out->ac_rms = (float)(var > 0.0 ? sqrt(var) : 0.0);
    out->min = a->min;
    out->max = a->max;
    out->stuck = a->max == a->min;
}

void bm_pcm_take_left(const int16_t *stereo, uint32_t frames, int16_t *mono)
{
    for (uint32_t i = 0; i < frames; i++) mono[i] = stereo[2u * i];
}

/* ---- Wi-Fi rejoin policy (F6) ------------------------------------------------------ */
bm_rejoin_action_t bm_rejoin_action(bool connect_seen, uint8_t failed_joins, uint8_t reset_after)
{
    if (connect_seen) return BM_RJ_LINK_UP;
    if (reset_after && failed_joins >= reset_after) return BM_RJ_RESET_MODULE;
    return BM_RJ_JOIN;
}
