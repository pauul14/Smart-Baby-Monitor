/*
 * audio_in.c - ES8388 + I2S3 full-duplex DMA capture (see audio_in.h).
 */
#include "audio_in.h"
#include "board_pins.h"
#include "bsp.h"
#include "i2c_buses.h"
#include <string.h>

/* ES8388 registers (datasheet section 9) */
#define R_CONTROL1     0x00
#define R_CONTROL2     0x01
#define R_CHIPPOWER    0x02
#define R_ADCPOWER     0x03
#define R_DACPOWER     0x04
#define R_MASTERMODE   0x08
#define R_ADCCONTROL1  0x09
#define R_ADCCONTROL2  0x0A
#define R_ADCCONTROL3  0x0B
#define R_ADCCONTROL4  0x0C
#define R_ADCCONTROL5  0x0D
#define R_ADCCONTROL8  0x10
#define R_ADCCONTROL9  0x11
#define R_DACCONTROL21 0x2B

/* ADC-only configuration, codec as I2S slave (MCLK = 256 x Fs from the MCU).
 * Values follow the vendor BSP sequence, except: DAC stays powered down (no
 * playback), ADC format = I2S Philips (0x0C) to match the MCU's Philips framing
 * (vendor uses 0x0D = left-justified), PGA +24 dB (0x88, vendor test value). */
static const uint8_t s_codec_cfg[][2] = {
    {R_CONTROL2, 0x50},      /* LPVrefBuf / reference settings (vendor) */
    {R_CHIPPOWER, 0x00},     /* power up state machines */
    {R_MASTERMODE, 0x00},    /* slave */
    {R_DACPOWER, 0xC0},      /* DAC and outputs powered down */
    {R_CONTROL1, 0x12},      /* play & record mode, Vmid 50 k divider */
    {R_DACCONTROL21, 0x80},  /* ADC and DAC share LRCK */
    {R_ADCPOWER, 0xFF},      /* ADC powered down while configuring */
    {R_ADCCONTROL1, 0x88},   /* MIC PGA left/right +24 dB */
    {R_ADCCONTROL2, 0x10},   /* left = LINPUT1 (onboard MIC_P), right = RINPUT2 (headset); vendor "onboard mic" */
    {R_ADCCONTROL3, 0x02},
    {R_ADCCONTROL4, 0x0C},   /* 16-bit, I2S (Philips) format */
    {R_ADCCONTROL5, 0x02},   /* single speed, MCLK/LRCK = 256 */
    {R_ADCCONTROL8, 0x00},   /* left ADC digital volume 0 dB */
    {R_ADCCONTROL9, 0x00},   /* right ADC digital volume 0 dB */
    {R_ADCPOWER, 0x00},      /* power up ADC, analog inputs and mic bias */
};

audio_stats_t g_audio_stats;

#define DMA_HALFWORDS (2u * AUDIO_HALF_FRAMES * 2u)   /* 2 halves x 256 frames x 2 channels */
static int16_t s_rx[DMA_HALFWORDS] __attribute__((aligned(4)));   /* .bss in SRAM */
static int16_t s_tx[DMA_HALFWORDS] __attribute__((aligned(4)));   /* zeros: DAC unused */
static I2S_HandleTypeDef s_i2s;
static DMA_HandleTypeDef s_dma_rx, s_dma_tx;
static TaskHandle_t s_consumer;
static volatile int8_t s_ready_half = -1;   /* 0/1 = half ready for the consumer, -1 none */

bool audio_codec_probe(uint8_t *reg00)
{
    if (!i2c2_probe(ES8388_I2C_ADDR)) return false;
    return i2c2_mem_read(ES8388_I2C_ADDR, R_CONTROL1, reg00, 1) == I2C_OK;
}

static bool codec_config(audio_info_t *info)
{
    info->first_bad_reg = 0xFF;
    for (unsigned i = 0; i < sizeof s_codec_cfg / sizeof s_codec_cfg[0]; i++) {
        uint8_t r = s_codec_cfg[i][0], v = s_codec_cfg[i][1], back = 0;
        if (i2c2_write_reg(ES8388_I2C_ADDR, r, v) != I2C_OK ||
            i2c2_mem_read(ES8388_I2C_ADDR, r, &back, 1) != I2C_OK || back != v) {
            if (info->first_bad_reg == 0xFF) info->first_bad_reg = r;
        }
    }
    return info->first_bad_reg == 0xFF;
}

static void pins(void)
{
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    GPIO_InitTypeDef g = {0};
    g.Mode = GPIO_MODE_AF_PP;
    g.Pull = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_HIGH;
    g.Alternate = GPIO_AF6_SPI3;
    g.Pin = I2S3_MCK_PIN;  HAL_GPIO_Init(I2S3_MCK_PORT, &g);
    g.Pin = I2S3_CK_PIN | I2S3_SD_PIN; HAL_GPIO_Init(GPIOB, &g);      /* PB3 CK, PB5 SD */
    g.Pin = I2S3_WS_PIN;   HAL_GPIO_Init(I2S3_WS_PORT, &g);           /* PA15 WS */
    g.Alternate = GPIO_AF7_I2S3ext;                                    /* PB4 I2S3ext_SD = AF7 (DS8626 table 9) */
    g.Pin = I2S3_EXT_SD_PIN; HAL_GPIO_Init(I2S3_EXT_SD_PORT, &g);     /* PB4 */
}

static bool i2s_dma_init(void)
{
    /* PLLI2S: 2 MHz input (HSE/PLLM) x 213 / 4 = 106.5 MHz -> Fs = 106.5e6 / (256 x 26) = 16000.6 Hz */
    RCC_PeriphCLKInitTypeDef pc = {0};
    pc.PeriphClockSelection = RCC_PERIPHCLK_I2S;
    pc.PLLI2S.PLLI2SN = 213;
    pc.PLLI2S.PLLI2SR = 4;
    if (HAL_RCCEx_PeriphCLKConfig(&pc) != HAL_OK) return false;
    __HAL_RCC_SPI3_CLK_ENABLE();
    __HAL_RCC_DMA1_CLK_ENABLE();

    s_i2s.Instance = SPI3;
    s_i2s.Init.Mode = I2S_MODE_MASTER_TX;
    s_i2s.Init.Standard = I2S_STANDARD_PHILIPS;
    s_i2s.Init.DataFormat = I2S_DATAFORMAT_16B;
    s_i2s.Init.MCLKOutput = I2S_MCLKOUTPUT_ENABLE;
    s_i2s.Init.AudioFreq = I2S_AUDIOFREQ_16K;
    s_i2s.Init.CPOL = I2S_CPOL_LOW;
    s_i2s.Init.ClockSource = I2S_CLOCK_PLL;
    s_i2s.Init.FullDuplexMode = I2S_FULLDUPLEXMODE_ENABLE;

    s_dma_rx.Instance = DMA1_Stream2;                 /* I2S3_EXT_RX: stream 2, channel 2 (RM0090 table 42) */
    s_dma_rx.Init.Channel = DMA_CHANNEL_2;
    s_dma_rx.Init.Direction = DMA_PERIPH_TO_MEMORY;
    s_dma_rx.Init.PeriphInc = DMA_PINC_DISABLE;
    s_dma_rx.Init.MemInc = DMA_MINC_ENABLE;
    s_dma_rx.Init.PeriphDataAlignment = DMA_PDATAALIGN_HALFWORD;
    s_dma_rx.Init.MemDataAlignment = DMA_MDATAALIGN_HALFWORD;
    s_dma_rx.Init.Mode = DMA_CIRCULAR;
    s_dma_rx.Init.Priority = DMA_PRIORITY_HIGH;
    s_dma_rx.Init.FIFOMode = DMA_FIFOMODE_DISABLE;
    s_dma_tx = s_dma_rx;
    s_dma_tx.Instance = DMA1_Stream7;                 /* SPI3_TX: stream 7, channel 0 */
    s_dma_tx.Init.Channel = DMA_CHANNEL_0;
    s_dma_tx.Init.Direction = DMA_MEMORY_TO_PERIPH;
    s_dma_tx.Init.Priority = DMA_PRIORITY_MEDIUM;
    if (HAL_DMA_Init(&s_dma_rx) != HAL_OK || HAL_DMA_Init(&s_dma_tx) != HAL_OK) return false;
    __HAL_LINKDMA(&s_i2s, hdmarx, s_dma_rx);
    __HAL_LINKDMA(&s_i2s, hdmatx, s_dma_tx);
    HAL_NVIC_SetPriority(DMA1_Stream2_IRQn, IRQ_PRIO_AUDIO_DMA, 0);
    HAL_NVIC_EnableIRQ(DMA1_Stream2_IRQn);
    HAL_NVIC_SetPriority(DMA1_Stream7_IRQn, IRQ_PRIO_AUDIO_DMA, 0);
    HAL_NVIC_EnableIRQ(DMA1_Stream7_IRQn);
    return HAL_I2S_Init(&s_i2s) == HAL_OK;
}

bool audio_in_start(TaskHandle_t consumer, audio_info_t *info)
{
    memset(info, 0, sizeof *info);
    s_consumer = consumer;
    bm_pcm_acc_reset(&g_audio_stats.acc_l);
    bm_pcm_acc_reset(&g_audio_stats.acc_r);
    pins();
    info->i2s_ok = i2s_dma_init();           /* MCLK must run before the codec state machine starts */
    if (info->i2s_ok) {
        memset(s_tx, 0, sizeof s_tx);
        info->i2s_ok = HAL_I2SEx_TransmitReceive_DMA(&s_i2s, (uint16_t *)s_tx, (uint16_t *)s_rx,
                                                     (uint16_t)DMA_HALFWORDS) == HAL_OK;
    }
    bm_delay_ms(5);
    info->codec_ok = codec_config(info);
    return info->codec_ok && info->i2s_ok;
}

void audio_in_stop(void)
{
    (void)HAL_I2S_DMAStop(&s_i2s);
    (void)i2c2_write_reg(ES8388_I2C_ADDR, R_ADCPOWER, 0xFF);
}

static void half_done(int8_t half)
{
    g_audio_stats.halves++;
    if (s_ready_half >= 0) g_audio_stats.overruns++;   /* consumer missed the previous half */
    s_ready_half = half;
    BaseType_t woken = pdFALSE;
    if (s_consumer) vTaskNotifyGiveFromISR(s_consumer, &woken);
    portYIELD_FROM_ISR(woken);
}

void HAL_I2SEx_TxRxHalfCpltCallback(I2S_HandleTypeDef *h) { (void)h; half_done(0); }
void HAL_I2SEx_TxRxCpltCallback(I2S_HandleTypeDef *h) { (void)h; half_done(1); }
void HAL_I2S_ErrorCallback(I2S_HandleTypeDef *h) { (void)h; g_audio_stats.dma_errors++; }

void DMA1_Stream2_IRQHandler(void) { HAL_DMA_IRQHandler(&s_dma_rx); }
void DMA1_Stream7_IRQHandler(void) { HAL_DMA_IRQHandler(&s_dma_tx); }

bool audio_in_take(int16_t mono[AUDIO_HALF_FRAMES])
{
    taskENTER_CRITICAL();
    int8_t half = s_ready_half;
    s_ready_half = -1;
    taskEXIT_CRITICAL();
    if (half < 0) return false;
    const int16_t *src = &s_rx[(uint32_t)half * AUDIO_HALF_FRAMES * 2u];
    /* Copy within one half period (16 ms): DMA is writing the other half meanwhile. */
    bm_pcm_take_left(src, AUDIO_HALF_FRAMES, mono);                            /* LEFT = onboard mic (LINPUT1) */
    bm_pcm_acc_add(&g_audio_stats.acc_l, &src[0], AUDIO_HALF_FRAMES, 2u);      /* raw slots, diagnostics only */
    bm_pcm_acc_add(&g_audio_stats.acc_r, &src[1], AUDIO_HALF_FRAMES, 2u);
    return true;
}

void audio_in_latch_slot_levels(void)
{
    bm_pcm_acc_finish(&g_audio_stats.acc_l, &g_audio_stats.win_l);
    bm_pcm_acc_finish(&g_audio_stats.acc_r, &g_audio_stats.win_r);
    bm_pcm_acc_reset(&g_audio_stats.acc_l);
    bm_pcm_acc_reset(&g_audio_stats.acc_r);
}
