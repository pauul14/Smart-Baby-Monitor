/*
 * bsp.h - board support shared by the board-proof and the main firmware.
 */
#ifndef BSP_H
#define BSP_H

#include <stdbool.h>
#include <stdint.h>
#include "stm32f4xx_hal.h"

typedef struct {
    bool hse_ok;            /* false => PLL built from HSI fallback */
    uint32_t sysclk_hz;
    uint32_t hclk_hz;
    uint32_t pclk1_hz;
    uint32_t pclk2_hz;
} bm_clock_info_t;

extern bm_clock_info_t g_clock;

/* NVIC priorities (group 4). Numeric >= 5 may call FreeRTOS FromISR APIs. */
#define IRQ_PRIO_HAL_TICK      3   /* TIM6: HAL_IncTick only */
#define IRQ_PRIO_AUDIO_DMA     5   /* DMA1 I2S3ext RX: half/full -> task notify */
#define IRQ_PRIO_WIFI_INT      6   /* EXTI15_10 line 11: RW007 INT/BUSY -> task notify */
#define IRQ_PRIO_UART          7   /* USART1 console RX */
#define IRQ_PRIO_KEYS          8   /* EXTI0/1/4/9_5: keys -> queue */

/* clock.c */
void bm_clock_init(void);

/* timebase.c: TIM6 = HAL tick, TIM2 = free-running 1 MHz 32-bit, DWT cycles */
void bm_time_init(void);
static inline uint32_t bm_time_us(void) { return TIM2->CNT; }
static inline uint32_t bm_cycles(void) { return DWT->CYCCNT; }
uint32_t bm_time_ms(void);
void bm_delay_ms(uint32_t ms);                 /* vTaskDelay when the scheduler runs, else HAL_Delay */

/* console.c: USART1 on the ST-LINK virtual COM port, 115200 8N1 */
void bm_console_init(void);
void bm_console_rtos_ready(void);              /* call after the scheduler mutex can be created */
void bm_log(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
void bm_console_write_raw(const char *s, uint32_t len);  /* no lock: fault path only */

/* fault.c */
const char *bm_reset_cause(uint32_t *csr_out);  /* reads and clears RCC->CSR flags once */
void bm_fatal(const char *what) __attribute__((noreturn));

/* LEDs (active low) */
void bm_leds_init(void);
void bm_led_yellow(bool on);   /* PF11, schematic net GPIO_LED_B, observed yellow */
void bm_led_red(bool on);

#endif /* BSP_H */
