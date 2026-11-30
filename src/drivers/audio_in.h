/*
 * audio_in.h - ES8388 microphone capture over I2S3 (full duplex: SPI3 master TX
 * provides MCLK/BCLK/LRCK, I2S3ext receives ADCDAT), 16 kHz, 16-bit, stereo frames.
 *
 * Evidence: schematic HW1.1 sheet 9; vendor BSP bsp/stm32/stm32f407-rt-spark
 * board/ports/audio (Apache-2.0): ES8388 slave mode, I2S Philips 16-bit,
 * I2S3ext RX on DMA1 Stream2 Channel 2, and ADCCONTROL2 = 0x10 commented
 * "use onboard microphone" (left ADC = LINPUT1, right ADC = RINPUT2).
 * Schematic sheet 9 wiring (traced from the PDF drawing, 2026-11-19): capsule M1 MIC_P -> LINPUT1 (24),
 * MIC_N -> RINPUT1 (23); headset VMIC_P -> LINPUT2 (22) AND RINPUT2 (21). So with 0x10 the onboard mic is
 * the LEFT slot and the right slot is the (normally unplugged) headset input. HW-01..HW-03 read the right
 * slot only -> flat input (finding F4). Register values are re-derived from the ES8388 datasheet; code is new.
 *
 * Model input = the LEFT slot only, exactly as the frozen feature contract states (features.h "BMFEAT1":
 * "device: ES8388 ADC left channel"). Slot order: HAL_I2SEx_TransmitReceive_DMA enables I2S3ext before the
 * master, so the receiver is in step from the first frame and Philips framing delivers left (WS low) first;
 * ES8388 ADCCONTROL4 DATSEL=00, ADCLRP=0 (left data = left ADC). Not hardware-verified: #AUDLVL reports both
 * slots and the exact classifier input separately so HW-04 step E shows which slot carries the sound.
 *
 * Buffers: one circular DMA buffer of 2 x 256 stereo frames (2 KB) in SRAM
 * (never CCM: DMA cannot reach CCM). Each half (16 ms) is announced to the
 * consumer task by a direct-to-task notification from the DMA ISR.
 */
#ifndef BM_AUDIO_IN_H
#define BM_AUDIO_IN_H

#include <stdbool.h>
#include <stdint.h>
#include "FreeRTOS.h"
#include "task.h"
#include "bm_core.h"

#define AUDIO_FS_HZ        16000u
#define AUDIO_HALF_FRAMES  256u                 /* = BM_HOP of the feature extractor */

typedef struct {
    bool codec_ok;          /* every register write was read back correctly */
    bool i2s_ok;
    uint8_t first_bad_reg;  /* 0xFF if none */
} audio_info_t;

typedef struct {
    volatile uint32_t halves;      /* DMA half-buffer events */
    /* F4 diagnostics, consumer task only: raw left / right slot samples of the halves taken since the last latch */
    bm_pcm_acc_t acc_l, acc_r;
    /* latched once per model window (audio task) and printed by the monitor as #AUDLVL:
     * win_l / win_r = raw I2S slots, win_in = the exact int16 buffer passed to the feature extractor */
    bm_pcm_stats_t win_l, win_r, win_in;
    volatile uint32_t overruns;    /* a half completed while the previous one was not yet consumed */
    volatile uint32_t dma_errors;
} audio_stats_t;

extern audio_stats_t g_audio_stats;

/* Configure codec + I2S + DMA and start capture; `consumer` is notified per half. */
bool audio_in_start(TaskHandle_t consumer, audio_info_t *info);
void audio_in_stop(void);
/* Called by the consumer after a notification: copies the newest half's LEFT slot (onboard mic, the model
 * input) into mono[256] unchanged and adds both raw slots to the diagnostics; false if no fresh half. */
bool audio_in_take(int16_t mono[AUDIO_HALF_FRAMES]);
/* Latch the slot statistics since the previous call into g_audio_stats.win_l / win_r and reset them
 * (consumer task, once per model window, before posting the window). */
void audio_in_latch_slot_levels(void);
/* Read-only codec presence check (I2C ACK + register 0x00 read). */
bool audio_codec_probe(uint8_t *reg00);

#endif
