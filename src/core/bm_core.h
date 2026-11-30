/*
 * bm_core.h - portable monitoring logic (no HAL, no RTOS): compiled for the
 * STM32 firmware and for host unit tests (tests/host/).
 *
 * Time is always a uint32_t millisecond uptime; all comparisons use unsigned
 * differences so the 49.7-day wrap is harmless.
 */
#ifndef BM_CORE_H
#define BM_CORE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* ---- shared types -------------------------------------------------------- */
typedef enum { BM_Q_UNKNOWN = 0, BM_Q_OK, BM_Q_STALE, BM_Q_FAULT } bm_quality_t;

typedef enum {
    BM_EV_BOOT = 0, BM_EV_CRY, BM_EV_TEMP_HIGH, BM_EV_TEMP_LOW, BM_EV_RH_HIGH, BM_EV_RH_LOW,
    BM_EV_LIGHT_CHANGE, BM_EV_OBSTRUCTION, BM_EV_DEVICE_MOVED, BM_EV_SENSOR_FAULT,
    BM_EV_AUDIO_FAULT, BM_EV_WIFI_RESTORED, BM_EV_QUEUE_OVERFLOW, BM_EV_LOCAL_ACK,
    BM_EV_TEST_ALARM, BM_EV__COUNT
} bm_event_type_t;

typedef enum { BM_ST_POINT = 0, BM_ST_START, BM_ST_END } bm_event_state_t;

const char *bm_event_type_name(bm_event_type_t t);     /* backend wire names */
const char *bm_event_state_name(bm_event_state_t s);
const char *bm_quality_name(bm_quality_t q);

/* ---- hysteresis threshold with dwell time ---------------------------------- */
typedef struct {
    float on_level;         /* crossing this (in the alarm direction) starts the condition */
    float off_level;        /* returning past this ends it (hysteresis band in between) */
    bool high_side;         /* true: alarm when value >= on_level; false: value <= on_level */
    uint32_t dwell_ms;      /* condition must hold this long before a start/end is reported */
    /* state */
    bool active;
    bool pending;
    uint32_t pending_since;
} bm_hyst_t;

void bm_hyst_init(bm_hyst_t *h, float on, float off, bool high_side, uint32_t dwell_ms);
/* Returns +1 on start, -1 on end, 0 otherwise. Invalid samples hold the state
 * and cancel a pending transition (unknown data never starts or clears an alarm). */
int bm_hyst_update(bm_hyst_t *h, float value, bool valid, uint32_t now_ms);

/* ---- cry confirmation ---------------------------------------------------- */
typedef struct {
    float threshold;        /* window probability >= threshold counts as positive */
    uint8_t confirm_k;      /* start when >= k of the last n windows are positive ... */
    uint8_t confirm_n;      /* ... (n <= 16) */
    uint8_t release_n;      /* end after this many consecutive negative windows */
    uint32_t suppress_ms;   /* a new episode cannot start within this time after the last start */
    /* state */
    uint16_t history;       /* bit i = window i ago positive */
    uint8_t filled;
    uint8_t negatives;
    bool active;
    bool ever_started;
    uint32_t last_start_ms;
    float episode_peak;
} bm_cry_t;

typedef struct {
    int transition;         /* +1 start, -1 end, 0 none */
    bool suppressed;        /* a start was blocked by suppression */
    float confidence;       /* mean probability of the positive windows in the confirm span */
} bm_cry_result_t;

void bm_cry_init(bm_cry_t *c, float threshold, uint8_t k, uint8_t n, uint8_t release_n, uint32_t suppress_ms);
/* valid=false (audio fault/overrun window) counts as a negative and is never positive. */
bm_cry_result_t bm_cry_update(bm_cry_t *c, float prob, bool valid, uint32_t now_ms);

/* ---- local alarm manager ------------------------------------------------- */
typedef enum { BM_AL_CRY = 0, BM_AL_ENV, BM_AL_FAULT, BM_AL_PLACEMENT, BM_AL_TEST, BM_AL__COUNT } bm_alarm_kind_t;
typedef enum { BM_BUZ_OFF = 0, BM_BUZ_CRY, BM_BUZ_FAULT, BM_BUZ_ENV, BM_BUZ_PLACEMENT } bm_buzz_pattern_t;

typedef struct {
    uint8_t active_count[BM_AL__COUNT];   /* number of active conditions per kind */
    bool acked[BM_AL__COUNT];
    uint32_t ref_seq[BM_AL__COUNT];       /* event seq that (re)raised the kind, for ack events */
    bool has_ref[BM_AL__COUNT];
} bm_alarm_t;

void bm_alarm_init(bm_alarm_t *a);
/* A condition of `kind` started (event seq = seq): un-acks the kind. */
void bm_alarm_raise(bm_alarm_t *a, bm_alarm_kind_t kind, uint32_t seq);
void bm_alarm_clear(bm_alarm_t *a, bm_alarm_kind_t kind);
/* Single-condition kinds (the button TEST alarm): (re)starting it while active refreshes the reference and
 * un-acks it but never stacks a second condition, so ONE bm_alarm_clear() ends it (HW-03 finding F5). */
void bm_alarm_retrigger(bm_alarm_t *a, bm_alarm_kind_t kind, uint32_t seq);
/* Acknowledge all sounding kinds; writes up to max acked event seqs into out; returns count. */
int bm_alarm_ack_all(bm_alarm_t *a, uint32_t *out_seqs, int max);
/* Acknowledge the kind whose current ref_seq equals seq (remote ack from the app). */
bool bm_alarm_ack_seq(bm_alarm_t *a, uint32_t seq);
bool bm_alarm_sounding(const bm_alarm_t *a, bm_alarm_kind_t kind);
bm_buzz_pattern_t bm_alarm_pattern(const bm_alarm_t *a);
/* Buzzer on/off for pattern at time t (pure function of time). */
bool bm_buzz_level(bm_buzz_pattern_t p, uint32_t now_ms);

/* ---- retention queue (records awaiting backend confirmation) --------------- */
typedef enum { BM_REC_READING = 0, BM_REC_EVENT } bm_rec_kind_t;

typedef struct {
    float temp_c, rh_pct, lux, tilt_deg;
    uint16_t prox;
    uint8_t q_temp, q_rh, q_light, q_prox, q_imu;     /* bm_quality_t */
} bm_reading_t;

typedef struct {
    uint8_t type;           /* bm_event_type_t */
    uint8_t state;          /* bm_event_state_t */
    bool has_value, has_conf, has_ref;
    float value;
    float confidence;
    uint32_t ref_seq;
    char detail[32];
} bm_event_t;

typedef struct {
    uint32_t seq;
    uint32_t uptime_ms;
    uint8_t kind;           /* bm_rec_kind_t */
    union {
        bm_reading_t r;
        bm_event_t e;
    } u;
} bm_record_t;

#define BM_EVQ_CAP 64

typedef struct {
    bm_record_t rec[BM_EVQ_CAP];
    uint16_t head, count;
    uint32_t next_seq;
    uint32_t dropped_readings, dropped_events;
} bm_evq_t;

void bm_evq_init(bm_evq_t *q);
/* Assigns seq. When full, the oldest READING is dropped first; only if the queue
 * holds no reading is the oldest event dropped. Returns the assigned seq. */
uint32_t bm_evq_push(bm_evq_t *q, bm_record_t *r);
uint16_t bm_evq_count(const bm_evq_t *q);
const bm_record_t *bm_evq_at(const bm_evq_t *q, uint16_t i);   /* 0 = oldest */
/* Remove every record whose seq <= through and that was part of the sent batch
 * (seq >= first_sent). Returns the number removed. */
uint16_t bm_evq_confirm(bm_evq_t *q, uint32_t first_sent, uint32_t through);
/* Remove exactly the records whose seq is listed in sent[0..n) and is <= through (records that were
 * NOT written into the upload stay queued even if their seq lies inside the sent range: finding F1). */
uint16_t bm_evq_confirm_list(bm_evq_t *q, const uint32_t *sent, uint16_t n, uint32_t through);

/* ---- key debouncing (both-edge EXTI) ----------------------------------------- */
typedef struct {
    bool pressed;           /* a press was accepted and no release seen since */
    bool released_seen;
    uint32_t t_release_us;  /* time of the latest HIGH (released) observation */
} bm_key_db_t;
/* Call on EVERY edge with the pin level read in the ISR (low = pressed). Returns true exactly once per
 * physical press: a LOW is accepted only if the key was not already pressed and the last HIGH was at least
 * min_release_us ago, so contact bounce on press AND on release is ignored (HW-03 finding F3: release
 * bounce 135-240 ms after a press was accepted as a second press by the falling-edge-only 40 ms filter). */
bool bm_key_edge(bm_key_db_t *d, bool low, uint32_t t_us, uint32_t min_release_us);

/* ---- PCM statistics for the microphone diagnostics (HW-03 finding F4) ---------- */
typedef struct {
    int64_t sum;            /* sum of samples */
    uint64_t sum2;          /* sum of squares */
    uint32_t n, clip;       /* samples; samples at full scale (+32767 or -32768) */
    int16_t min, max;
} bm_pcm_acc_t;
typedef struct {
    float dc;               /* mean (DC offset), raw 16-bit units */
    float ac_rms;           /* RMS after removing the mean, raw units (silence ~ a few LSB) */
    int16_t min, max;
    uint32_t n, clip;
    bool stuck;             /* n > 0 and max == min: every sample identical */
} bm_pcm_stats_t;
void bm_pcm_acc_reset(bm_pcm_acc_t *a);
/* Add n samples read with the given stride (2 = one slot of interleaved stereo, 1 = mono). */
void bm_pcm_acc_add(bm_pcm_acc_t *a, const int16_t *x, uint32_t n, uint32_t stride);
void bm_pcm_acc_finish(const bm_pcm_acc_t *a, bm_pcm_stats_t *out);
/* Model input from one interleaved stereo I2S half: mono[i] = stereo[2i] (LEFT slot = onboard mic, per the
 * frozen feature contract), copied unchanged: no mixing, gain, offset or clipping. */
void bm_pcm_take_left(const int16_t *stereo, uint32_t frames, int16_t *mono);

/* ---- Wi-Fi rejoin policy (HW-03 finding F6) ------------------------------------ */
typedef enum { BM_RJ_JOIN = 0, BM_RJ_LINK_UP, BM_RJ_RESET_MODULE } bm_rejoin_action_t;
/* After a link loss: if the module already reported CONNECT (it re-associated by itself), bring the link up
 * without a new JOIN; after reset_after consecutive failed joins, hard-reset the module (cold join path). */
bm_rejoin_action_t bm_rejoin_action(bool connect_seen, uint8_t failed_joins, uint8_t reset_after);

/* ---- motion / tilt of the DEVICE ------------------------------------------- */
typedef struct {
    float ref[3];           /* reference gravity direction (unit vector) */
    bool has_ref;
    float moved_deg;        /* angle from reference that counts as "moved" */
    uint32_t settle_ms;     /* orientation must be stable this long to become the new reference */
    float stable_dir[3];
    uint32_t stable_since;
    bool moved_reported;
    float last_tilt_deg;
} bm_motion_t;

void bm_motion_init(bm_motion_t *m, float moved_deg, uint32_t settle_ms);
/* accel in g; returns true exactly once per placement change (device moved event). */
bool bm_motion_update(bm_motion_t *m, const float acc_g[3], bool valid, uint32_t now_ms);

/* ---- telemetry JSON (device -> backend) ------------------------------------ */
typedef struct {
    const char *device_id;
    uint32_t boot_id;
    uint32_t uptime_ms;
    const char *state;          /* "normal" | "alert" | "fault" */
    const char *fw;
    int wifi_rssi;              /* 0 = unknown */
    uint32_t heap_free, heap_min, audio_overruns, queue_drops;
    const char *const *faults;  /* NULL-terminated or NULL */
    bool include_cfg;
    float temp_high_c, temp_low_c, rh_high_pct, rh_low_pct, hyst_temp_c, hyst_rh_pct, cry_threshold;
    uint8_t cry_confirm_windows;
    uint32_t cry_suppress_s, report_period_s;
    const uint32_t *acks_applied;
    int n_acks_applied;
} bm_tel_header_t;

/* Writes the JSON body into buf. Includes as many queued records (oldest first)
 * as fit, never more than max_records. Returns body length, or -1 if even the
 * header does not fit. *n_included = records included. */
int bm_json_telemetry(char *buf, size_t cap, const bm_tel_header_t *h, const bm_evq_t *q,
                      uint16_t max_records, uint16_t *n_included);
/* Same, events packed BEFORE readings (an alarm is never the record left out of a full upload) and the
 * seq of every record actually written is stored in seqs[0..*n_included) (cap >= max_records). */
int bm_json_telemetry_seqs(char *buf, size_t cap, const bm_tel_header_t *h, const bm_evq_t *q,
                           uint16_t max_records, uint16_t *n_included, uint32_t *seqs);

typedef struct {
    bool ok;
    uint64_t server_time_ms;
    bool has_stored_through;
    uint32_t stored_through;
    int n_acks;
    uint32_t ack_alert_id[8];
    uint32_t ack_event_seq[8];
    uint32_t ack_boot_id[8];
} bm_tel_response_t;

/* Parses the backend response (bounded, tolerant of key order and whitespace). */
bool bm_json_parse_response(const char *body, size_t len, bm_tel_response_t *out);

#endif /* BM_CORE_H */
