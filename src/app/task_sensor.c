/*
 * task_sensor.c - periodic sensing with vTaskDelayUntil (100 ms tick).
 *   IMU (ICM-20608) every 100 ms -> device tilt / moved detection (bm_motion)
 *   AP3216C every 500 ms (ALS lux, PS counts; PS invalid under IR overflow)
 *   AHT21 every 2 s (trigger, fetch 100 ms later; CRC-checked)
 *   MSG_ENV to the monitor every 1 s with per-signal quality:
 *     ok      = a valid read within the last 3 periods of that sensor
 *     fault   = >= CFG_SENSOR_FAIL_N consecutive failed reads (re-init attempted every 10 s)
 *     stale   = otherwise (no recent valid read)
 * The bus mutex in i2c_buses.c serialises I2C2 with the audio codec configuration.
 */
#include "app.h"
#include "bsp.h"
#include "sensors.h"

typedef struct {
    uint32_t last_ok_ms;
    uint32_t fails;
    bool ever_ok;
} sq_t;

static uint8_t quality(const sq_t *s, uint32_t now, uint32_t period_ms)
{
    if (s->fails >= CFG_SENSOR_FAIL_N) return BM_Q_FAULT;
    if (s->ever_ok && (uint32_t)(now - s->last_ok_ms) <= 3u * period_ms) return BM_Q_OK;
    return s->ever_ok ? BM_Q_STALE : BM_Q_UNKNOWN;
}

static void mark(sq_t *s, bool ok, uint32_t now)
{
    if (ok) { s->fails = 0; s->last_ok_ms = now; s->ever_ok = true; }
    else if (s->fails < 1000u) s->fails++;
}

void task_sensor(void *arg)
{
    (void)arg;
    imu_info_t imu;
    bool imu_up = icm_init(&imu);
    bool als_up = ap3216c_init();
    uint8_t aht_st = 0;
    bool aht_up = aht21_init(&aht_st) == AHT_OK;
    bm_log("#SENS,imu=%d,whoami=0x%02x,cfg_ok=%d,als=%d,aht=%d,aht_status=0x%02x", imu_up ? 1 : 0, imu.whoami,
           imu.config_verified ? 1 : 0, als_up ? 1 : 0, aht_up ? 1 : 0, aht_st);
    bm_motion_t motion;
    bm_motion_init(&motion, CFG_MOVED_DEG, CFG_SETTLE_MS);
    sq_t q_imu = {0}, q_als = {0}, q_aht = {0};
    env_msg_t env = {0};
    TickType_t wake = xTaskGetTickCount();
    uint32_t tick = 0, prev_us = bm_time_us(), ideal_us = prev_us;
    for (;;) {
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(100));
        uint32_t t_us = bm_time_us(), now = bm_time_ms();
        ideal_us += 100000u;
        uint32_t period = t_us - prev_us, late = (int32_t)(t_us - ideal_us) > 0 ? t_us - ideal_us : 0u;
        prev_us = t_us;
        if (tick > 2) {
            if (period > g_t_sensor.period_max_us) g_t_sensor.period_max_us = period;
            if (late > g_t_sensor.late_max_us) g_t_sensor.late_max_us = late;
        }
        tick++;

        /* IMU: 100 ms */
        bm_raw_imu_t raw;
        bool imu_ok = imu_up && icm_read(&raw, NULL) == IMU_OK;
        mark(&q_imu, imu_ok, now);
        if (imu_ok) {
            float acc[3] = {raw.ax / 4096.0f, raw.ay / 4096.0f, raw.az / 4096.0f};    /* +/-8 g range */
            if (bm_motion_update(&motion, acc, true, now)) {
                mon_msg_t m = {.kind = MSG_MOTION, .t_ms = now};
                m.u.env.tilt_deg = motion.last_tilt_deg;
                mon_post(&m);
            }
            env.tilt_deg = motion.last_tilt_deg;
        }
        /* AP3216C: 500 ms */
        if (tick % 5u == 0u) {
            als_reading_t a;
            bool ok = als_up && ap3216c_read(&a);
            mark(&q_als, ok, now);
            if (ok) {
                env.lux = ap3216c_lux(a.als);
                env.prox = a.ps;
                env.q_prox = a.ps_valid ? BM_Q_OK : BM_Q_STALE;   /* IR overflow: PS unusable this read */
            }
        }
        /* AHT21: trigger at phase 0, fetch at phase 1 (100 ms later), every 2 s */
        if (tick % 20u == 0u) {
            if (!aht_up || aht21_trigger() != AHT_OK) mark(&q_aht, false, now);
        } else if (tick % 20u == 1u) {
            float t = 0, rh = 0;
            bool ok = aht_up && aht21_fetch(&t, &rh) == AHT_OK;
            mark(&q_aht, ok, now);
            if (ok) { env.temp_c = t; env.rh_pct = rh; }
        }
        /* re-initialise faulted sensors every 10 s */
        if (tick % 100u == 50u) {
            if (q_imu.fails >= CFG_SENSOR_FAIL_N) imu_up = icm_init(&imu);
            if (q_als.fails >= CFG_SENSOR_FAIL_N) als_up = ap3216c_init();
            if (q_aht.fails >= CFG_SENSOR_FAIL_N) aht_up = aht21_init(&aht_st) == AHT_OK;
        }
        /* report every 1 s */
        if (tick % 10u == 0u) {
            env.q_imu = quality(&q_imu, now, 100);
            env.q_light = quality(&q_als, now, 500);
            if (env.q_light != BM_Q_OK) env.q_prox = env.q_light;
            env.q_temp = env.q_rh = quality(&q_aht, now, 2000);
            mon_msg_t m = {.kind = MSG_ENV, .t_ms = now};
            m.u.env = env;
            mon_post(&m);
        }
        uint32_t work = bm_time_us() - t_us;
        if (work > g_t_sensor.work_max_us) g_t_sensor.work_max_us = work;
        g_t_sensor.loops++;
    }
}
