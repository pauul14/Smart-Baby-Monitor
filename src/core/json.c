/*
 * json.c - bounded telemetry JSON writer and response parser.
 *
 * Writer: every append is length-checked; a record is only committed when it
 * fits completely (the buffer is rolled back otherwise), so a too-small buffer
 * yields a valid, shorter batch rather than truncated JSON.
 * Parser: accepts only the documented response shape; unknown keys are skipped;
 * nesting depth and lengths are bounded; never reads past `len`.
 */
#include "bm_core.h"
#include "mini_printf.h"
#include <stdarg.h>
#include <string.h>

typedef struct {
    char *buf;
    size_t cap, len;
    bool overflow;
} jw_t;

static void jw_put(jw_t *w, const char *fmt, ...) __attribute__((format(printf, 2, 3)));
static void jw_put(jw_t *w, const char *fmt, ...)
{
    if (w->overflow) return;
    va_list ap;
    va_start(ap, fmt);
    int n = sig_vsnprintf(w->buf + w->len, w->cap - w->len, fmt, ap);
    va_end(ap);
    if (n < 0 || (size_t)n >= w->cap - w->len) {
        w->overflow = true;
        return;
    }
    w->len += (size_t)n;
}

/* JSON string with escaping of quotes, backslash and control characters. */
static void jw_str(jw_t *w, const char *s)
{
    jw_put(w, "\"");
    for (; s && *s && !w->overflow; s++) {
        unsigned char ch = (unsigned char)*s;
        if (ch == '"' || ch == '\\') jw_put(w, "\\%c", ch);
        else if (ch < 0x20) jw_put(w, "\\u%04x", ch);
        else jw_put(w, "%c", ch);
    }
    jw_put(w, "\"");
}

static void jw_num_or_null(jw_t *w, const char *key, float v, bool ok, int decimals)
{
    if (ok && v == v) {
        if (decimals == 0) jw_put(w, ",\"%s\":%ld", key, (long)(v >= 0 ? v + 0.5f : v - 0.5f));
        else if (decimals == 1) jw_put(w, ",\"%s\":%.1f", key, (double)v);
        else jw_put(w, ",\"%s\":%.2f", key, (double)v);
    } else {
        jw_put(w, ",\"%s\":null", key);
    }
}

static void write_record(jw_t *w, const bm_record_t *r)
{
    if (r->kind == BM_REC_READING) {
        const bm_reading_t *x = &r->u.r;
        jw_put(w, "{\"seq\":%lu,\"uptime_ms\":%lu", (unsigned long)r->seq, (unsigned long)r->uptime_ms);
        jw_num_or_null(w, "temp_c", x->temp_c, x->q_temp == BM_Q_OK, 2);
        jw_num_or_null(w, "rh_pct", x->rh_pct, x->q_rh == BM_Q_OK, 1);
        jw_num_or_null(w, "lux", x->lux, x->q_light == BM_Q_OK, 1);
        jw_num_or_null(w, "prox", (float)x->prox, x->q_prox == BM_Q_OK, 0);
        jw_num_or_null(w, "tilt_deg", x->tilt_deg, x->q_imu == BM_Q_OK, 1);
        jw_put(w, ",\"q_temp\":\"%s\",\"q_rh\":\"%s\",\"q_light\":\"%s\",\"q_prox\":\"%s\",\"q_imu\":\"%s\"}",
               bm_quality_name((bm_quality_t)x->q_temp), bm_quality_name((bm_quality_t)x->q_rh),
               bm_quality_name((bm_quality_t)x->q_light), bm_quality_name((bm_quality_t)x->q_prox),
               bm_quality_name((bm_quality_t)x->q_imu));
    } else {
        const bm_event_t *e = &r->u.e;
        jw_put(w, "{\"seq\":%lu,\"uptime_ms\":%lu,\"type\":\"%s\",\"state\":\"%s\"", (unsigned long)r->seq,
               (unsigned long)r->uptime_ms, bm_event_type_name((bm_event_type_t)e->type),
               bm_event_state_name((bm_event_state_t)e->state));
        if (e->has_value && e->value == e->value) jw_put(w, ",\"value\":%.2f", (double)e->value);
        if (e->has_conf) {
            float c = e->confidence < 0 ? 0 : e->confidence > 1 ? 1 : e->confidence;
            jw_put(w, ",\"confidence\":%.3f", (double)c);
        }
        if (e->has_ref) jw_put(w, ",\"ref_seq\":%lu", (unsigned long)e->ref_seq);
        if (e->detail[0]) {
            char d[sizeof e->detail];
            memcpy(d, e->detail, sizeof d);
            d[sizeof d - 1] = 0;
            jw_put(w, ",\"detail\":");
            jw_str(w, d);
        }
        jw_put(w, "}");
    }
}

int bm_json_telemetry(char *buf, size_t cap, const bm_tel_header_t *h, const bm_evq_t *q,
                      uint16_t max_records, uint16_t *n_included)
{
    return bm_json_telemetry_seqs(buf, cap, h, q, max_records, n_included, NULL);
}

int bm_json_telemetry_seqs(char *buf, size_t cap, const bm_tel_header_t *h, const bm_evq_t *q,
                           uint16_t max_records, uint16_t *n_included, uint32_t *seqs)
{
    jw_t w = {buf, cap, 0, false};
    *n_included = 0;
    if (cap < 2) return -1;
    jw_put(&w, "{\"v\":1,\"device_id\":");
    jw_str(&w, h->device_id);
    jw_put(&w, ",\"boot_id\":%lu,\"uptime_ms\":%lu,\"status\":{\"state\":", (unsigned long)h->boot_id,
           (unsigned long)h->uptime_ms);
    jw_str(&w, h->state);
    jw_put(&w, ",\"fw\":");
    jw_str(&w, h->fw);
    if (h->wifi_rssi < 0 && h->wifi_rssi >= -127) jw_put(&w, ",\"wifi_rssi\":%d", h->wifi_rssi);
    jw_put(&w, ",\"heap_free\":%lu,\"heap_min\":%lu,\"audio_overruns\":%lu,\"queue_drops\":%lu,\"events_pending\":%u",
           (unsigned long)h->heap_free, (unsigned long)h->heap_min, (unsigned long)h->audio_overruns,
           (unsigned long)h->queue_drops, (unsigned)bm_evq_count(q));
    jw_put(&w, ",\"faults\":[");
    for (int i = 0; h->faults && h->faults[i] && i < 16; i++) {
        if (i) jw_put(&w, ",");
        jw_str(&w, h->faults[i]);
    }
    jw_put(&w, "]");
    if (h->include_cfg) {
        jw_put(&w, ",\"cfg\":{\"temp_high_c\":%.1f,\"temp_low_c\":%.1f,\"rh_high_pct\":%.1f,\"rh_low_pct\":%.1f,"
                   "\"hysteresis_temp_c\":%.1f,\"hysteresis_rh_pct\":%.1f,\"cry_threshold\":%.2f,"
                   "\"cry_confirm_windows\":%u,\"cry_suppress_s\":%lu,\"report_period_s\":%lu}",
               (double)h->temp_high_c, (double)h->temp_low_c, (double)h->rh_high_pct, (double)h->rh_low_pct,
               (double)h->hyst_temp_c, (double)h->hyst_rh_pct, (double)h->cry_threshold,
               (unsigned)h->cry_confirm_windows, (unsigned long)h->cry_suppress_s, (unsigned long)h->report_period_s);
    }
    jw_put(&w, "}");
    if (w.overflow) return -1;

    /* events and readings arrays; records are committed only if they fit along
     * with the closing brackets that must still follow ("]...]}" <= 32 bytes).
     * Events go FIRST so an alarm is never the record left out of a full body (F1). */
    const size_t tail_reserve = 64;
    for (int pass = 0; pass < 2; pass++) {
        bm_rec_kind_t want = pass == 0 ? BM_REC_EVENT : BM_REC_READING;
        jw_put(&w, pass == 0 ? ",\"events\":[" : ",\"readings\":[");
        bool first = true;
        uint16_t seen = 0;
        for (uint16_t i = 0; i < bm_evq_count(q) && seen < max_records; i++) {
            const bm_record_t *r = bm_evq_at(q, i);
            seen++;                 /* the batch is the oldest max_records records */
            if (r->kind != want) continue;
            size_t mark = w.len;
            if (!first) jw_put(&w, ",");
            write_record(&w, r);
            if (w.overflow || w.len + tail_reserve > w.cap) {
                w.len = mark;
                w.overflow = false;
                w.buf[w.len] = 0;
                break;
            }
            first = false;
            if (seqs) seqs[*n_included] = r->seq;
            (*n_included)++;
        }
        jw_put(&w, "]");
    }
    jw_put(&w, ",\"acks_applied\":[");
    for (int i = 0; i < h->n_acks_applied && i < 16; i++) jw_put(&w, i ? ",%lu" : "%lu", (unsigned long)h->acks_applied[i]);
    jw_put(&w, "]}");
    if (w.overflow) return -1;
    return (int)w.len;
}

/* ---- response parser ------------------------------------------------------- */
typedef struct {
    const char *p, *end;
} jr_t;

static void ws(jr_t *r) { while (r->p < r->end && (*r->p == ' ' || *r->p == '\n' || *r->p == '\r' || *r->p == '\t')) r->p++; }
static bool lit(jr_t *r, char c) { ws(r); if (r->p < r->end && *r->p == c) { r->p++; return true; } return false; }

static bool key(jr_t *r, char *out, size_t cap)
{
    ws(r);
    if (r->p >= r->end || *r->p != '"') return false;
    r->p++;
    size_t n = 0;
    while (r->p < r->end && *r->p != '"') {
        if (*r->p == '\\') return false;     /* our keys never contain escapes */
        if (n + 1 < cap) out[n++] = *r->p;
        r->p++;
    }
    if (r->p >= r->end) return false;
    r->p++;
    out[n] = 0;
    return lit(r, ':');
}

static bool number_u64(jr_t *r, uint64_t *v, bool *is_null)
{
    ws(r);
    *is_null = false;
    if (r->end - r->p >= 4 && memcmp(r->p, "null", 4) == 0) { r->p += 4; *is_null = true; return true; }
    if (r->p >= r->end || *r->p < '0' || *r->p > '9') return false;
    uint64_t x = 0;
    int digits = 0;
    while (r->p < r->end && *r->p >= '0' && *r->p <= '9') {
        if (++digits > 19) return false;
        x = x * 10u + (uint64_t)(*r->p - '0');
        r->p++;
    }
    *v = x;
    return true;
}

/* Skip any JSON value (bounded depth). */
static bool skip_value(jr_t *r, int depth)
{
    if (depth > 8) return false;
    ws(r);
    if (r->p >= r->end) return false;
    char c = *r->p;
    if (c == '"') {
        r->p++;
        while (r->p < r->end && *r->p != '"') { if (*r->p == '\\') r->p++; r->p++; }
        if (r->p >= r->end) return false;
        r->p++;
        return true;
    }
    if (c == '{' || c == '[') {
        char close = c == '{' ? '}' : ']';
        r->p++;
        if (lit(r, close)) return true;
        for (;;) {
            if (c == '{') { char k[32]; if (!key(r, k, sizeof k)) return false; }
            if (!skip_value(r, depth + 1)) return false;
            if (lit(r, ',')) continue;
            return lit(r, close);
        }
    }
    while (r->p < r->end && *r->p != ',' && *r->p != '}' && *r->p != ']') r->p++;   /* number/true/false/null */
    return true;
}

static bool parse_ack(jr_t *r, bm_tel_response_t *o)
{
    if (!lit(r, '{')) return false;
    uint64_t a = 0, s = 0, b = 0;
    bool ha = false, hs = false, hb = false, nul;
    if (!lit(r, '}')) {
        for (;;) {
            char k[32];
            if (!key(r, k, sizeof k)) return false;
            if (!strcmp(k, "alert_id")) { if (!number_u64(r, &a, &nul) || nul) return false; ha = true; }
            else if (!strcmp(k, "event_seq")) { if (!number_u64(r, &s, &nul) || nul) return false; hs = true; }
            else if (!strcmp(k, "boot_id")) { if (!number_u64(r, &b, &nul) || nul) return false; hb = true; }
            else if (!skip_value(r, 2)) return false;
            if (lit(r, ',')) continue;
            if (!lit(r, '}')) return false;
            break;
        }
    }
    if (ha && hs && hb && o->n_acks < 8 && a <= 0xFFFFFFFFu && s <= 0xFFFFFFFFu && b <= 0xFFFFFFFFu) {
        o->ack_alert_id[o->n_acks] = (uint32_t)a;
        o->ack_event_seq[o->n_acks] = (uint32_t)s;
        o->ack_boot_id[o->n_acks] = (uint32_t)b;
        o->n_acks++;
    }
    return true;
}

bool bm_json_parse_response(const char *body, size_t len, bm_tel_response_t *o)
{
    memset(o, 0, sizeof *o);
    jr_t r = {body, body + len};
    bool have_time = false;
    if (!lit(&r, '{')) return false;
    if (lit(&r, '}')) return false;
    for (;;) {
        char k[32];
        if (!key(&r, k, sizeof k)) return false;
        bool nul;
        uint64_t v;
        if (!strcmp(k, "server_time_ms")) {
            if (!number_u64(&r, &v, &nul) || nul) return false;
            o->server_time_ms = v;
            have_time = true;
        } else if (!strcmp(k, "stored_through")) {
            if (!number_u64(&r, &v, &nul)) return false;
            if (!nul) {
                if (v > 0xFFFFFFFFu) return false;
                o->has_stored_through = true;
                o->stored_through = (uint32_t)v;
            }
        } else if (!strcmp(k, "pending_acks")) {
            if (!lit(&r, '[')) return false;
            if (!lit(&r, ']')) {
                for (;;) {
                    if (!parse_ack(&r, o)) return false;
                    if (lit(&r, ',')) continue;
                    if (!lit(&r, ']')) return false;
                    break;
                }
            }
        } else if (!skip_value(&r, 1)) {
            return false;
        }
        if (lit(&r, ',')) continue;
        if (!lit(&r, '}')) return false;
        break;
    }
    o->ok = have_time;
    return o->ok;
}
