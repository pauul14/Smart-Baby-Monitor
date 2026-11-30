/*
 * clock.c - RT-Spark clock tree.
 *
 * Evidence: schematic sheet 5 (X2 8 MHz HSE crystal) and the vendor CubeMX
 * configuration (PLLM 4, PLLN 168, PLLP 2, PLLQ 7; AHB /1, APB1 /4, APB2 /2).
 * SYSCLK = HCLK = 168 MHz, PCLK1 = 42 MHz (APB1 timers 84 MHz), PCLK2 = 84 MHz
 * (APB2 timers 168 MHz), PLL48CLK = 48 MHz (RNG). Flash 5 wait states at 3.3 V
 * (RM0090 table 10), regulator scale 1. This clock tree was verified on this
 * board (SYSCLK 168 MHz from HSE) in pauul14/RT-Spark-Smart-Item-Guardian.
 *
 * If HSE does not start, the same frequencies are built from HSI (16/8*168/2),
 * and g_clock.hse_ok reports it instead of hanging.
 */
#include "bsp.h"

bm_clock_info_t g_clock;

static bool config_pll(uint32_t source)
{
    RCC_OscInitTypeDef osc = {0};
    __HAL_RCC_PWR_CLK_ENABLE();
    __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);

    if (source == RCC_PLLSOURCE_HSE) {
        osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
        osc.HSEState = RCC_HSE_ON;
        osc.PLL.PLLM = 4;
    } else {
        osc.OscillatorType = RCC_OSCILLATORTYPE_HSI;
        osc.HSIState = RCC_HSI_ON;
        osc.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
        osc.PLL.PLLM = 8;
    }
    osc.PLL.PLLState = RCC_PLL_ON;
    osc.PLL.PLLSource = source;
    osc.PLL.PLLN = 168;
    osc.PLL.PLLP = RCC_PLLP_DIV2;
    osc.PLL.PLLQ = 7;
    if (HAL_RCC_OscConfig(&osc) != HAL_OK) {
        return false;
    }

    RCC_ClkInitTypeDef clk = {0};
    clk.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
    clk.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    clk.AHBCLKDivider = RCC_SYSCLK_DIV1;
    clk.APB1CLKDivider = RCC_HCLK_DIV4;
    clk.APB2CLKDivider = RCC_HCLK_DIV2;
    return HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_5) == HAL_OK;
}

void bm_clock_init(void)
{
    g_clock.hse_ok = config_pll(RCC_PLLSOURCE_HSE);
    if (!g_clock.hse_ok) {
        HAL_RCC_DeInit();
        if (!config_pll(RCC_PLLSOURCE_HSI)) {
            bm_fatal("clock: PLL failed on HSE and HSI");
        }
    }
    SystemCoreClockUpdate();
    g_clock.sysclk_hz = HAL_RCC_GetSysClockFreq();
    g_clock.hclk_hz = HAL_RCC_GetHCLKFreq();
    g_clock.pclk1_hz = HAL_RCC_GetPCLK1Freq();
    g_clock.pclk2_hz = HAL_RCC_GetPCLK2Freq();
}
