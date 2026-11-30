/*
 * c9_net.h - REVIEW-ONLY C port of the C9 candidate. Not part of any firmware build.
 *
 * Audio : 16 kHz int16. One C9 window = the first 15600 of every 16384 samples.
 * Front : 96 frames (400 samples, hop 160, Hann, 512-point FFT magnitude, 64 mel bands). The label-blind gain needs
 *         the whole window's peak, so each frame keeps ln(mel) as uint16 (1/2048 steps) and the gain is applied at the end.
 * Net   : google.tflite up to tensor 77 (int8), computed row by row with three-row buffers.
 * Pool  : per-channel sum and maximum of the 6 x 4 x 512 output.
 * Head  : linear score on two consecutive windows plus the mean of their BMFEAT1 vectors.
 */
#ifndef C9_NET_H
#define C9_NET_H

#include <stdint.h>

#define C9_SPAN    15600
#define C9_FRAMES  96
#define C9_MEL     64
#define C9_CH      512
#define C9_IN      (2 * C9_CH + 72)

typedef struct {
    int32_t sum[C9_CH];
    int8_t max[C9_CH];
} c9_pool_t;

void c9_init(void);
/* frame400: samples scaled to [-1, 1); i: frame index 0..95 */
void c9_frame(const float *frame400, int i);
/* peak: maximum |sample| of the 15600-sample window ([-1, 1) scale) */
void c9_quantise(float peak, int8_t logmel[C9_FRAMES * C9_MEL]);
/* logmel rows are read in time order; cut (6*4*512) may be NULL */
void c9_net(const int8_t *logmel, c9_pool_t *pool, int8_t *cut);
/* w: coef/scale, b: intercept - sum(coef*mean/scale) */
float c9_pair_logit(const c9_pool_t *a, const c9_pool_t *z, const float *bm_a, const float *bm_z,
                    const float w[C9_IN], float b);

#endif
