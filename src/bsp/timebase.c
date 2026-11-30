/*
 * timebase.c
 *  - HAL timebase on TIM6 (overrides the weak HAL_InitTick/Suspend/Resume):
 *    SysTick belongs to the FreeRTOS port.
 *  - TIM2: free-running 32-bit 1 MHz counter for timestamps, period/latency
 *    measurement and FreeRTOS run-time statistics.
 *  - DWT CYCCNT for sub-microsecond execution timing.
 * Approach follows pauul14/RT-Spark-Smart-Item-Guardian (commit dd82fd1, timebase.c).
 */
#include "bsp.h"
#include "FreeRTOS.h"
#include "task.h"

/* APB1 timer clock = 2 x PCLK1 when the APB1 prescaler is not 1 (RM0090 6.2). */
static uint32_t apb1_timer_clock(void)
{
    uint32_t pclk1 = HAL_RCC_GetPCLK1Freq();
    return ((RCC->CFGR & RCC_CFGR_PPRE1) == RCC_CFGR_PPRE1_DIV1) ? pclk1 : 2u * pclk1;
}

HAL_StatusTypeDef HAL_InitTick(uint32_t TickPriority)
{
    if (TickPriority >= (1UL << __NVIC_PRIO_BITS)) {
        return HAL_ERROR;
    }
    __HAL_RCC_TIM6_CLK_ENABLE();
    TIM6->CR1 = 0;
    TIM6->PSC = (uint16_t)(apb1_timer_clock() / 1000000u - 1u);   /* 1 MHz */
    TIM6->ARR = 1000u * (uint32_t)uwTickFreq - 1u;                 /* uwTickFreq = period in ms */
    TIM6->EGR = TIM_EGR_UG;
    TIM6->SR = 0;
    TIM6->DIER = TIM_DIER_UIE;
    HAL_NVIC_SetPriority(TIM6_DAC_IRQn, TickPriority, 0);
    HAL_NVIC_EnableIRQ(TIM6_DAC_IRQn);
    uwTickPrio = TickPriority;
    TIM6->CR1 = TIM_CR1_CEN;
    return HAL_OK;
}

void HAL_SuspendTick(void) { TIM6->DIER &= ~TIM_DIER_UIE; }
void HAL_ResumeTick(void)  { TIM6->DIER |= TIM_DIER_UIE; }

void TIM6_DAC_IRQHandler(void)
{
    if (TIM6->SR & TIM_SR_UIF) {
        TIM6->SR = ~TIM_SR_UIF;
        HAL_IncTick();
    }
}

void bm_time_init(void)
{
    __HAL_RCC_TIM2_CLK_ENABLE();
    if (!(TIM2->CR1 & TIM_CR1_CEN)) {
        TIM2->PSC = (uint16_t)(apb1_timer_clock() / 1000000u - 1u);
        TIM2->ARR = 0xFFFFFFFFu;
        TIM2->EGR = TIM_EGR_UG;
        TIM2->CR1 = TIM_CR1_CEN;
    }
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
}

/* FreeRTOS run-time stats clock (configGENERATE_RUN_TIME_STATS). */
void bm_runtime_counter_init(void) { bm_time_init(); }
uint32_t bm_runtime_counter_get(void) { return TIM2->CNT; }

uint32_t bm_time_ms(void)
{
    if (xTaskGetSchedulerState() != taskSCHEDULER_NOT_STARTED) {
        return (uint32_t)xTaskGetTickCount();
    }
    return HAL_GetTick();
}

void bm_delay_ms(uint32_t ms)
{
    if (xTaskGetSchedulerState() == taskSCHEDULER_RUNNING) {
        vTaskDelay(pdMS_TO_TICKS(ms));
    } else {
        HAL_Delay(ms);
    }
}
