/*
 * main_proof.c - mandatory board proof (BCA182 Project 1, PDF page 2):
 *   clean PlatformIO build, flashing, serial logging, onboard LED blink,
 *   and correctly scheduled FreeRTOS tasks.
 *
 * Tasks (priority: higher number = more urgent):
 *   blink  (3) periodic 500 ms via vTaskDelayUntil; toggles the blue LED;
 *              measures its own release period and lateness with TIM2 (1 us).
 *   report (2) periodic 5 s; prints a #PROOF line with period statistics,
 *              stack high-water marks and heap figures.
 *   load   (1) CPU bursts (~20 ms busy, then 30 ms sleep) so the log shows that
 *              the higher-priority blink task is not delayed by background work.
 * Shared statistics are copied under a short critical section.
 *
 * Side effects: none persistent. No flash/backup-register/RTC/option-byte
 * writes, no watchdog, no peripheral other than GPIO LEDs, USART1, TIM2, TIM6.
 */
#include "bsp.h"
#include "board_pins.h"
#include "FreeRTOS.h"
#include "task.h"
#include <string.h>

#define FW_NAME        "bm-proof"
#define FW_VERSION     "0.1.0"
#define BLINK_PERIOD_MS 500u
#define REPORT_PERIOD_MS 5000u

typedef struct {
    uint32_t releases;
    uint32_t period_min_us;
    uint32_t period_max_us;
    uint64_t period_sum_us;
    uint32_t late_max_us;      /* wake time minus ideal release (TIM2) */
    uint32_t load_bursts;
} proof_stats_t;

static proof_stats_t s_stats = {.period_min_us = UINT32_MAX};
static TaskHandle_t s_blink, s_report, s_load;

static void blink_task(void *arg)
{
    (void)arg;
    TickType_t wake = xTaskGetTickCount();
    uint32_t ideal_us = bm_time_us();
    uint32_t prev_us = ideal_us;
    bool on = false;
    for (;;) {
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(BLINK_PERIOD_MS));
        uint32_t now = bm_time_us();
        on = !on;
        bm_led_yellow(on);
        ideal_us += BLINK_PERIOD_MS * 1000u;
        uint32_t period = now - prev_us;
        uint32_t late = (int32_t)(now - ideal_us) > 0 ? now - ideal_us : 0u;
        prev_us = now;

        taskENTER_CRITICAL();
        s_stats.releases++;
        if (s_stats.releases > 1u) {   /* first release has no previous one */
            if (period < s_stats.period_min_us) s_stats.period_min_us = period;
            if (period > s_stats.period_max_us) s_stats.period_max_us = period;
            s_stats.period_sum_us += period;
        }
        if (late > s_stats.late_max_us) s_stats.late_max_us = late;
        taskEXIT_CRITICAL();
    }
}

static void load_task(void *arg)
{
    (void)arg;
    volatile uint32_t acc = 0;
    for (;;) {
        uint32_t t0 = bm_time_us();
        while (bm_time_us() - t0 < 20000u) {     /* ~20 ms of pure CPU work */
            acc = acc * 1664525u + 1013904223u;
        }
        taskENTER_CRITICAL();
        s_stats.load_bursts++;
        taskEXIT_CRITICAL();
        vTaskDelay(pdMS_TO_TICKS(30));
    }
}

static void report_task(void *arg)
{
    (void)arg;
    TickType_t wake = xTaskGetTickCount();
    for (;;) {
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(REPORT_PERIOD_MS));
        proof_stats_t s;
        taskENTER_CRITICAL();
        s = s_stats;
        taskEXIT_CRITICAL();
        uint32_t n = s.releases > 1u ? s.releases - 1u : 0u;
        uint32_t avg = n ? (uint32_t)(s.period_sum_us / n) : 0u;
        bm_log("#PROOF,uptime_ms=%lu,blinks=%lu,period_us_min=%lu,period_us_avg=%lu,period_us_max=%lu,late_us_max=%lu,"
               "load_bursts=%lu,hwm_blink=%lu,hwm_report=%lu,hwm_load=%lu,heap_free=%lu,heap_min=%lu",
               (unsigned long)bm_time_ms(), (unsigned long)s.releases,
               (unsigned long)(n ? s.period_min_us : 0u), (unsigned long)avg,
               (unsigned long)s.period_max_us, (unsigned long)s.late_max_us,
               (unsigned long)s.load_bursts,
               (unsigned long)uxTaskGetStackHighWaterMark(s_blink),
               (unsigned long)uxTaskGetStackHighWaterMark(s_report),
               (unsigned long)uxTaskGetStackHighWaterMark(s_load),
               (unsigned long)xPortGetFreeHeapSize(),
               (unsigned long)xPortGetMinimumEverFreeHeapSize());
    }
}

int main(void)
{
    HAL_Init();               /* NVIC priority group 4, HAL tick on TIM6 */
    bm_clock_init();
    bm_time_init();
    bm_leds_init();
    bm_console_init();

    uint32_t csr = 0;
    const char *cause = bm_reset_cause(&csr);
    const uint32_t *uid = (const uint32_t *)UID_BASE;
    bm_log("#BOOT,fw=%s,ver=%s,build=%s %s,reset=%s,csr=%08lx", FW_NAME, FW_VERSION, __DATE__, __TIME__,
           cause, (unsigned long)csr);
    bm_log("#CLOCK,hse_ok=%d,sysclk=%lu,hclk=%lu,pclk1=%lu,pclk2=%lu", g_clock.hse_ok ? 1 : 0,
           (unsigned long)g_clock.sysclk_hz, (unsigned long)g_clock.hclk_hz,
           (unsigned long)g_clock.pclk1_hz, (unsigned long)g_clock.pclk2_hz);
    bm_log("#MCU,devid=0x%03lx,rev=0x%04lx,flash_kb=%u,uid=%08lx%08lx%08lx",
           (unsigned long)(DBGMCU->IDCODE & 0xFFFu), (unsigned long)(DBGMCU->IDCODE >> 16),
           (unsigned)(*(const uint16_t *)FLASHSIZE_BASE), (unsigned long)uid[2],
           (unsigned long)uid[1], (unsigned long)uid[0]);

    BaseType_t ok = pdPASS;
    ok &= xTaskCreate(blink_task, "blink", 256, NULL, 3, &s_blink);
    ok &= xTaskCreate(report_task, "report", 512, NULL, 2, &s_report);
    ok &= xTaskCreate(load_task, "load", 256, NULL, 1, &s_load);
    if (ok != pdPASS) {
        bm_fatal("task create");
    }
    bm_console_rtos_ready();
    bm_log("#RTOS,tasks=blink(3,500ms) report(2,5s) load(1,20ms busy/30ms sleep),heap_total=%lu",
           (unsigned long)configTOTAL_HEAP_SIZE);
    vTaskStartScheduler();
    bm_fatal("scheduler returned");
}
