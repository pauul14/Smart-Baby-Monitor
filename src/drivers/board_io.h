/* Ported from pauul14/RT-Spark-Smart-Item-Guardian commit dd82fd1 (src/drivers/board_io.h),
 * hardware-verified on this board in Lab 4; adapted for BCA182 Project 1 (namespace, hooks). */
/*
 * board_io.h - LEDs, buzzer, arrow keys, and the EXTI dispatch.
 */
#ifndef SIG_BOARD_IO_H
#define SIG_BOARD_IO_H

#include <stdbool.h>
#include <stdint.h>

typedef enum { LED_RED = 0, LED_YELLOW = 1 } led_id_t;   /* PF12 red, PF11 (net GPIO_LED_B) yellow: HW-03 step E */
typedef enum { KEY_UP = 0, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_COUNT } key_id_t;

void board_io_init(void);
void led_set(led_id_t led, bool on);
void buzzer_set(bool on);
bool buzzer_is_on(void);
bool key_is_down(key_id_t k);
void key_irq_enable(key_id_t k, bool enable);
const char *key_name(key_id_t k);

/* Hooks called from interrupt context (weak defaults do nothing). */
void app_key_isr(key_id_t k, uint32_t t_us);

void app_wifi_int_isr(void);          /* RW007 INT/BUSY falling edge (EXTI11) */
void wifi_int_irq_init(bool enable);

#endif
