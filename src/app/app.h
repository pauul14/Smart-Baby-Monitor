/*
 * app.h - Smart Baby Monitor application: configuration, shared state, messages.
 *
 * Task map (priority: higher = more urgent; docs/firmware_design.md):
 *   audio   6  DMA-notified, 16 ms halves -> features -> 1.024 s window -> cry prob
 *   sensor  5  100 ms tick: IMU (device tilt), AP3216C 500 ms, AHT21 2 s
 *   monitor 4  owns thresholds, cry confirmation, alarms, event creation, retention queue
 *   ui      3  20 ms: buzzer pattern, LEDs; 500 ms: LCD
 *   net     2  telemetry/backend (RW007 + lwIP + TLS when BM_WITH_NET), never blocks others
 *   health  1  10 s: heap, stack high-water marks, timing statistics
 */
#ifndef BM_APP_H
#define BM_APP_H

#include <stdbool.h>
#include <stdint.h>
#include "FreeRTOS.h"
#include "queue.h"
#include "semphr.h"
#include "task.h"
#include "bm_core.h"

#define FW_NAME     "bm-main"
#define FW_VERSION  "0.2.0"

/* ---- alert configuration (docs/alert_rules.md) --------------------------- */
#define CFG_TEMP_HIGH_C       32.0f
#define CFG_TEMP_HIGH_OFF_C   31.0f
#define CFG_TEMP_LOW_C        18.0f
#define CFG_TEMP_LOW_OFF_C    19.0f
#define CFG_RH_HIGH_PCT       85.0f
#define CFG_RH_HIGH_OFF_PCT   82.0f
#define CFG_RH_LOW_PCT        25.0f
#define CFG_RH_LOW_OFF_PCT    28.0f
#define CFG_ENV_DWELL_MS      60000u
#define CFG_LIGHT_DARK_LUX    10.0f
#define CFG_LIGHT_BRIGHT_LUX  50.0f
#define CFG_LIGHT_DWELL_MS    10000u
#define CFG_PROX_ON           600.0f
#define CFG_PROX_OFF          300.0f
#define CFG_PROX_DWELL_MS     5000u
#define CFG_MOVED_DEG         20.0f
#define CFG_SETTLE_MS         5000u
#define CFG_CRY_CONFIRM_K     2u
#define CFG_CRY_CONFIRM_N     3u
#define CFG_CRY_RELEASE_N     5u
#define CFG_CRY_SUPPRESS_MS   60000u
#define CFG_REPORT_PERIOD_MS  5000u
#define CFG_SENSOR_FAIL_N     3u
#define CFG_TEST_ALARM_MS     10000u

/* ---- messages to the monitor task (one queue) ---------------------------- */
typedef enum { MSG_ENV = 1, MSG_MOTION, MSG_CRY_WIN, MSG_KEY, MSG_REMOTE_ACK, MSG_NET_STATE } msg_kind_t;

typedef struct {
    float temp_c, rh_pct, lux, tilt_deg;
    uint16_t prox;
    uint8_t q_temp, q_rh, q_light, q_prox, q_imu;     /* bm_quality_t */
} env_msg_t;

typedef struct {
    float prob;          /* model output 0..1 */
    float level;         /* feature[64]: mean frame log-energy */
    bool valid;          /* false: audio fault / lost half inside the window */
    uint32_t proc_us;    /* feature finalisation + inference time */
} cry_msg_t;

typedef struct {
    uint8_t kind;        /* msg_kind_t */
    uint32_t t_ms;
    union {
        env_msg_t env;
        cry_msg_t cry;
        uint8_t key;         /* key_id_t */
        uint32_t ack_seq;    /* MSG_REMOTE_ACK: event seq acknowledged in the app */
        uint8_t net_up;
    } u;
} mon_msg_t;

/* ---- shared state snapshot (written by monitor, read by ui/net/health) ---- */
typedef struct {
    env_msg_t env;
    uint32_t env_t_ms;
    float cry_prob;
    bool cry_active;
    bool audio_ok;
    const char *state;           /* "normal" | "alert" | "fault" */
    bm_buzz_pattern_t pattern;
    bool any_sounding;
    bool net_up;
    uint32_t last_ok_post_ms;
    uint32_t events_total;
    uint32_t last_event_seq;
    char last_event[24];
    uint8_t page;
} app_state_t;

extern app_state_t g_state;
extern SemaphoreHandle_t g_state_mtx;    /* protects g_state */
extern SemaphoreHandle_t g_evq_mtx;      /* protects g_evq */
extern bm_evq_t g_evq;
extern QueueHandle_t g_mon_q;
extern uint32_t g_boot_id;
extern volatile uint32_t g_mon_q_drops;

typedef struct {
    TaskHandle_t audio, sensor, monitor, ui, net, health;
} app_tasks_t;
extern app_tasks_t g_tasks;

/* per-task timing (written by the task itself, read by health) */
typedef struct {
    uint32_t loops;
    uint32_t period_max_us;
    uint32_t late_max_us;
    uint32_t work_max_us;
} task_timing_t;
extern task_timing_t g_t_sensor, g_t_audio, g_t_ui;
extern volatile bool g_led_test_req;      /* set by monitor (LEFT+RIGHT), served by ui */
/* Test-image buzzer mute (BM_BUZZER_MUTE_DEFAULT builds only, e.g. env:netfeat for unattended HW-03):
 * the alarm logic is unchanged and the would-be buzzer state is logged (#BUZ); only the output is gated.
 * Toggle: hold LEFT + press DOWN. Product images (env:net/main) have no mute at all. */
extern volatile bool g_buzzer_muted;

#ifdef BM_FEATURE_DUMP
typedef struct { uint32_t win_no; float v[72]; } feat_dump_t;
extern QueueHandle_t g_feat_q;
extern volatile uint32_t g_feat_dump_drops;
#endif

bool mon_post(const mon_msg_t *m);       /* from tasks; counts drops on a full queue */

void task_audio(void *arg);
void task_sensor(void *arg);
void task_monitor(void *arg);
void task_ui(void *arg);
void task_net(void *arg);
void task_health(void *arg);

#endif
