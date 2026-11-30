/*
 * console.c - USART1 (ST-LINK virtual COM port) log output, 115200 8N1.
 *
 * Output is polled (HAL_UART_Transmit). Before the scheduler runs, lines are
 * written directly; afterwards a mutex serialises whole lines so concurrent
 * tasks never interleave characters. Lines longer than the buffer are cut and
 * marked with "~". Each line is prefixed with the 1 kHz tick in milliseconds.
 * The fault path uses bm_console_write_raw() without the mutex.
 */
#include "bsp.h"
#include "board_pins.h"
#include "mini_printf.h"
#include "FreeRTOS.h"
#include "semphr.h"
#include "task.h"
#include <stdarg.h>
#include <string.h>

static UART_HandleTypeDef s_uart;
static SemaphoreHandle_t s_lock;
static bool s_ready;

void bm_console_init(void)
{
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_USART1_CLK_ENABLE();

    GPIO_InitTypeDef g = {0};
    g.Pin = CONSOLE_TX_PIN | CONSOLE_RX_PIN;
    g.Mode = GPIO_MODE_AF_PP;
    g.Pull = GPIO_PULLUP;
    g.Speed = GPIO_SPEED_FREQ_HIGH;
    g.Alternate = GPIO_AF7_USART1;
    HAL_GPIO_Init(CONSOLE_TX_PORT, &g);

    s_uart.Instance = CONSOLE_UART;
    s_uart.Init.BaudRate = 115200;
    s_uart.Init.WordLength = UART_WORDLENGTH_8B;
    s_uart.Init.StopBits = UART_STOPBITS_1;
    s_uart.Init.Parity = UART_PARITY_NONE;
    s_uart.Init.Mode = UART_MODE_TX_RX;
    s_uart.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    s_uart.Init.OverSampling = UART_OVERSAMPLING_16;
    if (HAL_UART_Init(&s_uart) == HAL_OK) {
        s_ready = true;
    }
}

void bm_console_rtos_ready(void)
{
    if (s_lock == NULL) {
        s_lock = xSemaphoreCreateMutex();
    }
}

void bm_console_write_raw(const char *s, uint32_t len)
{
    if (s_ready && len) {
        (void)HAL_UART_Transmit(&s_uart, (uint8_t *)(uintptr_t)s, (uint16_t)len, 100u + len);
    }
}

void bm_log(const char *fmt, ...)
{
    /* 384 B: the longest evidence lines (#PROOF ~245, #HEALTH ~330 chars) must fit.
     * HW-01 rev 3 truncated #PROOF at the former 200 B limit. Callers need >= 512-word stacks. */
    char line[384];
    int n = sig_snprintf(line, sizeof line, "[%8lu] ", (unsigned long)bm_time_ms());
    va_list ap;
    va_start(ap, fmt);
    int m = sig_vsnprintf(line + n, sizeof line - (size_t)n - 2u, fmt, ap);
    va_end(ap);
    size_t len = strlen(line);
    if (m < 0 || (size_t)(n + m) >= sizeof line - 2u) {
        line[len - 1] = '~';
    }
    line[len++] = '\r';
    line[len++] = '\n';

    bool locked = false;
    if (s_lock != NULL && xTaskGetSchedulerState() == taskSCHEDULER_RUNNING) {
        locked = xSemaphoreTake(s_lock, pdMS_TO_TICKS(200)) == pdTRUE;
        if (!locked) {
            return;   /* never block a task indefinitely on logging */
        }
    }
    bm_console_write_raw(line, (uint32_t)len);
    if (locked) {
        xSemaphoreGive(s_lock);
    }
}
