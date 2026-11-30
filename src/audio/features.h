/*
 * features.h - audio feature extractor, contract "BMFEAT1" (frozen with the model).
 *
 * Input   : 16 kHz mono PCM, int16 (device: ES8388 ADC left channel; training:
 *           dataset audio resampled to 16 kHz by ml/audio_io.py).
 * Framing : 512-sample frames (32 ms), hop 256 (16 ms), Hann window, 512-point
 *           real FFT, power spectrum.
 * Mel     : 32 triangular HTK-mel filters, 125-7500 Hz, natural log of
 *           (mel energy + 1e-7) on samples scaled to [-1, 1).
 * Pitch   : normalised autocorrelation on the windowed frame, lags 22..64
 *           (F0 727..250 Hz) and 65..160 (F0 246..100 Hz).
 * Window  : 64 frames = 16,384 samples = 1.024 s, non-overlapping; one feature
 *           vector per window (BM_FEAT_DIM floats):
 *   [0..31]  mean over frames of log-mel band b, minus the window's mean log-mel
 *            level (spectral shape, independent of gain)
 *   [32..63] standard deviation over frames of log-mel band b
 *   [64]     mean frame log-energy (level; gain-dependent)
 *   [65]     std of frame log-energy (burstiness)
 *   [66]     fraction of frames voiced with F0 in 250-727 Hz (high-pitch harmonic, cry-like)
 *   [67]     fraction of frames voiced with F0 in 100-246 Hz (adult speech-like)
 *   [68]     mean normalised autocorrelation peak (harmonicity) over all frames
 *   [69]     mean frame-to-frame spectral flux of log-mel (onsets/modulation)
 *   [70]     spectral centroid mean (Hz / 8000)
 *   [71]     fraction of frames above (window max energy - 20 dB) (activity)
 * Portable C11 (compiled for the STM32 and for host tools/tests).
 */
#ifndef BM_FEATURES_H
#define BM_FEATURES_H

#include <stdbool.h>
#include <stdint.h>

#define BM_FS_HZ          16000
#define BM_FRAME          512
#define BM_HOP            256
#define BM_NFFT           512
#define BM_NBINS          (BM_NFFT / 2 + 1)
#define BM_NMEL           32
#define BM_WIN_FRAMES     64
#define BM_WIN_SAMPLES    (BM_WIN_FRAMES * BM_HOP)      /* 16384 */
#define BM_FEAT_DIM       72
#define BM_FEAT_VERSION   "BMFEAT1"

typedef struct {
    /* streaming input: last BM_FRAME samples (overlap-save) */
    float ring[BM_FRAME];
    uint32_t have;                  /* samples written since reset (saturating at BM_FRAME) */
    uint32_t since_hop;
    /* per-window accumulators */
    uint32_t frames;
    float sum_mel[BM_NMEL], sum2_mel[BM_NMEL];
    float sum_e, sum2_e, max_e;
    float e_hist[BM_WIN_FRAMES];
    float prev_mel[BM_NMEL];
    float sum_flux;
    float sum_centroid;
    float sum_harm;
    uint32_t n_hi_voiced, n_lo_voiced;
    /* scratch (kept in the struct so no large stack frames are needed) */
    float frame[BM_NFFT];
    float re[BM_NFFT / 2], im[BM_NFFT / 2];
    float power[BM_NBINS];
    float mel[BM_NMEL];
} bm_feat_t;

void bm_feat_init(void);                       /* builds window/twiddle/mel tables once */
void bm_feat_reset(bm_feat_t *f);              /* clears stream + window state */
/* Push n samples; whenever a 64-frame window completes, writes BM_FEAT_DIM floats
 * to out and returns true (at most one window per call: call with <= BM_HOP samples). */
bool bm_feat_push(bm_feat_t *f, const int16_t *pcm, uint32_t n, float out[BM_FEAT_DIM]);

/* Exposed for tests: log-mel of one 512-sample frame (float, [-1,1) scale). */
void bm_feat_frame_logmel(bm_feat_t *f, const float *frame512, float logmel_out[BM_NMEL],
                          float *log_energy, float *harm, float *f0_hz, float *centroid_hz);

#endif /* BM_FEATURES_H */
