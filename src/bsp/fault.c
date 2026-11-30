/*
 * fault.c - reset cause, LEDs, fatal path, CPU fault handlers, FreeRTOS hooks.
 *
 * On any fatal condition the firmware disables interrupts, lights the red LED,
 * prints one "#FATAL" line (polled UART, no locks) and stops in a loop. It does
 * NOT reset itself in the board-proof build, so no extra reset happens outside
 * an approved action; the main firmware adds a watchdog-based recovery policy.
 */
#include "bsp.h"
#include "board_pins.h"
#include "mini_printf.h"
#include "FreeRTOS.h"
#include "task.h"
#include <string.h>

/* ---- LEDs (active low) --------------------------------------------------- */
void bm_leds_init(void)
{
    __HAL_RCC_GPIOF_CLK_ENABLE();
    HAL_GPIO_WritePin(LED_B_PORT, LED_B_PIN, GPIO_PIN_SET);   /* off */
    HAL_GPIO_WritePin(LED_R_PORT, LED_R_PIN, GPIO_PIN_SET);   /* off */
    GPIO_InitTypeDef g = {0};
    g.Pin = LED_B_PIN | LED_R_PIN;
    g.Mode = GPIO_MODE_OUTPUT_PP;
    g.Pull = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(LED_B_PORT, &g);
}

void bm_led_yellow(bool on) { HAL_GPIO_WritePin(LED_B_PORT, LED_B_PIN, on ? GPIO_PIN_RESET : GPIO_PIN_SET); }
void bm_led_red(bool on)  { HAL_GPIO_WritePin(LED_R_PORT, LED_R_PIN, on ? GPIO_PIN_RESET : GPIO_PIN_SET); }

/* ---- Reset cause --------------------------------------------------------- */
const char *bm_reset_cause(uint32_t *csr_out)
{
    static uint32_t csr;
    static bool read;
    if (!read) {
        csr = RCC->CSR;
        RCC->CSR |= RCC_CSR_RMVF;   /* clear flags so the next boot reports its own cause */
        read = true;
    }
    if (csr_out) *csr_out = csr;
    if (csr & RCC_CSR_IWDGRSTF) return "watchdog";
    if (csr & RCC_CSR_WWDGRSTF) return "window-watchdog";
    if (csr & RCC_CSR_SFTRSTF)  return "software";
    if (csr & RCC_CSR_PORRSTF)  return "power-on";
    if (csr & RCC_CSR_BORRSTF)  return "brown-out";
    if (csr & RCC_CSR_LPWRRSTF) return "low-power";
    if (csr & RCC_CSR_PINRSTF)  return "reset-pin";
    return "unknown";
}

/* ---- Fatal path ---------------------------------------------------------- */
static void fatal_print(const char *what, const uint32_t *frame)
{
    char line[200];
    int n;
    if (frame) {
        n = sig_snprintf(line, sizeof line,
                         "\r\n#FATAL,%s,pc=%08lx,lr=%08lx,psr=%08lx,cfsr=%08lx,hfsr=%08lx,bfar=%08lx\r\n",
                         what, (unsigned long)frame[6], (unsigned long)frame[5], (unsigned long)frame[7],
                         (unsigned long)SCB->CFSR, (unsigned long)SCB->HFSR, (unsigned long)SCB->BFAR);
    } else {
        n = sig_snprintf(line, sizeof line, "\r\n#FATAL,%s\r\n", what);
    }
    if (n > 0) bm_console_write_raw(line, (uint32_t)strlen(line));
}

static void halt_forever(void) __attribute__((noreturn));
static void halt_forever(void)
{
    bm_led_yellow(false);
    bm_led_red(true);
    for (;;) {
        __NOP();
    }
}

void bm_fatal(const char *what)
{
    __disable_irq();
    fatal_print(what, NULL);
    halt_forever();
}

void bm_fault_c(const uint32_t *frame, const char *what) __attribute__((noreturn, used));
void bm_fault_c(const uint32_t *frame, const char *what)
{
    __disable_irq();
    fatal_print(what, frame);
    halt_forever();
}

/* Select MSP or PSP as the exception frame, then report. */
#define FAULT_HANDLER(name, label)                                   \
    static const char name##_label[] = label;                         \
    __attribute__((naked)) void name(void)                            \
    {                                                                 \
        __asm volatile("tst lr, #4      \n"                           \
                       "ite eq          \n"                           \
                       "mrseq r0, msp   \n"                           \
                       "mrsne r0, psp   \n"                           \
                       "ldr r1, =%0     \n"                           \
                       "b bm_fault_c    \n" ::"i"(name##_label));     \
    }

FAULT_HANDLER(HardFault_Handler, "hardfault")
FAULT_HANDLER(MemManage_Handler, "memmanage")
FAULT_HANDLER(BusFault_Handler, "busfault")
FAULT_HANDLER(UsageFault_Handler, "usagefault")

void NMI_Handler(void) { bm_fatal("nmi"); }
void DebugMon_Handler(void) {}

/* ---- FreeRTOS hooks and heap --------------------------------------------- */
/* heap_4 arena in CCM RAM (64 KB, CPU-only): never used for DMA buffers. */
uint8_t ucHeap[configTOTAL_HEAP_SIZE] __attribute__((section(".ccmram"), aligned(8)));

void vApplicationStackOverflowHook(TaskHandle_t task, char *name)
{
    (void)task;
    char what[48];
    sig_snprintf(what, sizeof what, "stack-overflow:%s", name ? name : "?");
    bm_fatal(what);
}

void vApplicationMallocFailedHook(void) { bm_fatal("malloc-failed"); }

void bm_rtos_assert_failed(const char *file, int line)
{
    char what[96];
    const char *base = strrchr(file, '/');
    if (!base) base = strrchr(file, '\\');
    sig_snprintf(what, sizeof what, "assert:%s:%d", base ? base + 1 : file, line);
    bm_fatal(what);
}

/* newlib allocation is not used; fail loudly if something pulls it in. */
void *_sbrk(int incr)
{
    (void)incr;
    bm_fatal("_sbrk called");
}
