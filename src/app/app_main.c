/*
 * app_main.c - boot, shared objects, task creation, key ISR hook.
 */
#include "app.h"
#include "board_io.h"
#include "board_pins.h"
#include "bsp.h"
#include "i2c_buses.h"
#include <string.h>

app_state_t g_state;
SemaphoreHandle_t g_state_mtx, g_evq_mtx;
bm_evq_t g_evq;
QueueHandle_t g_mon_q;
uint32_t g_boot_id;
volatile uint32_t g_mon_q_drops;
app_tasks_t g_tasks;
task_timing_t g_t_sensor, g_t_audio, g_t_ui;
#ifdef BM_FEATURE_DUMP
QueueHandle_t g_feat_q;
volatile uint32_t g_feat_dump_drops;
#endif

bool mon_post(const mon_msg_t *m)
{
    if (xQueueSend(g_mon_q, m, 0) == pdTRUE) return true;
    g_mon_q_drops++;
    return false;
}

/* Key ISR (board_io EXTI vectors, BOTH edges): one message per physical press. bm_key_edge() accepts a press
 * only after the key was seen released for >= 50 ms, so press AND release bounce are ignored (finding F3). */
void app_key_isr(key_id_t k, uint32_t t_us)
{
    static bm_key_db_t db[KEY_COUNT];
    if (!bm_key_edge(&db[k], key_is_down(k), t_us, 50000u)) return;
    mon_msg_t m = {.kind = MSG_KEY, .t_ms = xTaskGetTickCountFromISR()};
    m.u.key = (uint8_t)k;
    BaseType_t woken = pdFALSE;
    if (xQueueSendFromISR(g_mon_q, &m, &woken) != pdTRUE) g_mon_q_drops++;
    portYIELD_FROM_ISR(woken);
}

static uint32_t boot_id_from_rng(void)
{
    __HAL_RCC_RNG_CLK_ENABLE();
    RNG->CR |= RNG_CR_RNGEN;
    uint32_t v = 0;
    for (int i = 0; i < 100000 && !(RNG->SR & RNG_SR_DRDY); i++) { }
    if (RNG->SR & RNG_SR_DRDY) v = RNG->DR;
    if (v == 0) v = DWT->CYCCNT ^ 0xB0A7u;     /* RNG failure fallback, reported in #BOOT */
    return v;
}

int main(void)
{
    HAL_Init();
    bm_clock_init();
    bm_time_init();
    board_io_init();          /* LEDs off, buzzer off, keys with EXTI, RS485 receive */
    bm_console_init();
    uint32_t csr = 0;
    const char *cause = bm_reset_cause(&csr);
    g_boot_id = boot_id_from_rng();
    bm_log("#BOOT,fw=%s,ver=%s,build=%s %s,reset=%s,csr=%08lx,boot_id=%lu", FW_NAME, FW_VERSION, __DATE__, __TIME__,
           cause, (unsigned long)csr, (unsigned long)g_boot_id);
    bm_log("#CLOCK,hse_ok=%d,sysclk=%lu", g_clock.hse_ok ? 1 : 0, (unsigned long)g_clock.sysclk_hz);
    bool i2c_ok = i2c2_init();
    sw_i2c_init();
    bm_log("#INIT,i2c2=%d", i2c_ok ? 1 : 0);

    g_state_mtx = xSemaphoreCreateMutex();
    g_evq_mtx = xSemaphoreCreateMutex();
    g_mon_q = xQueueCreate(32, sizeof(mon_msg_t));
    configASSERT(g_state_mtx && g_evq_mtx && g_mon_q);
    vQueueAddToRegistry(g_mon_q, "mon_q");
#ifdef BM_FEATURE_DUMP
    g_feat_q = xQueueCreate(4, sizeof(feat_dump_t));
    configASSERT(g_feat_q);
#endif
    i2c2_rtos_init();
    bm_evq_init(&g_evq);
    g_state.state = "normal";
    g_state.audio_ok = false;

    BaseType_t ok = pdPASS;
    ok &= xTaskCreate(task_audio, "audio", 512, NULL, 6, &g_tasks.audio);
    ok &= xTaskCreate(task_sensor, "sensor", 512, NULL, 5, &g_tasks.sensor);
    ok &= xTaskCreate(task_monitor, "monitor", 640, NULL, 4, &g_tasks.monitor);
    ok &= xTaskCreate(task_ui, "ui", 512, NULL, 3, &g_tasks.ui);
    ok &= xTaskCreate(task_net, "net", 768, NULL, 2, &g_tasks.net);
    ok &= xTaskCreate(task_health, "health", 512, NULL, 1, &g_tasks.health);
    if (ok != pdPASS) bm_fatal("task create");
    bm_console_rtos_ready();
    vTaskStartScheduler();
    bm_fatal("scheduler returned");
}
