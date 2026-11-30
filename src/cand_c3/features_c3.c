/* CANDIDATE C3 COPY of src/audio/features.c (frozen baseline, unchanged). Only difference: the voicing gate is
 * relative to a tracked noise floor (feature version BMFEAT2). Compiled only by env:netmute_c3 / ml/c2 tools. */
/*
 * features.c - BMFEAT1 audio feature extractor (see features.h for the contract).
 *
 * Own radix-2 FFT (no CMSIS-DSP) so the identical C code runs on the STM32 and in
 * the host training tools; tables are generated in double precision at init.
 * Build with -ffp-contract=off on both targets (no fused multiply-add) and SSE
 * single precision on the host so float arithmetic matches the Cortex-M4 FPU.
 */
#include "features.h"
#include <math.h>
#include <string.h>

#define HALF (BM_NFFT / 2)        /* 256-point complex FFT */
#define LAG_MIN 22                /* 727 Hz */
#define LAG_SPLIT 64              /* <= 64 -> F0 >= 250 Hz */
#define LAG_MAX 160               /* 100 Hz */
#define MEL_MAX_W 640

static float s_hann[BM_FRAME];
static float s_tw_re[HALF / 2], s_tw_im[HALF / 2];     /* FFT256 twiddles */
static float s_post_re[HALF + 1], s_post_im[HALF + 1]; /* real-FFT split twiddles */
static uint8_t s_bitrev[HALF];
static uint16_t s_mel_start[BM_NMEL], s_mel_len[BM_NMEL], s_mel_off[BM_NMEL];
static float s_mel_w[MEL_MAX_W];
static bool s_init;

static double hz_to_mel(double f) { return 2595.0 * log10(1.0 + f / 700.0); }
static double mel_to_hz(double m) { return 700.0 * (pow(10.0, m / 2595.0) - 1.0); }

void bm_feat_init(void)
{
    if (s_init) return;
    const double PI = 3.14159265358979323846;
    for (int n = 0; n < BM_FRAME; n++) s_hann[n] = (float)(0.5 - 0.5 * cos(2.0 * PI * n / BM_FRAME));
    for (int k = 0; k < HALF / 2; k++) {
        s_tw_re[k] = (float)cos(-2.0 * PI * k / HALF);
        s_tw_im[k] = (float)sin(-2.0 * PI * k / HALF);
    }
    for (int k = 0; k <= HALF; k++) {
        s_post_re[k] = (float)cos(-2.0 * PI * k / BM_NFFT);
        s_post_im[k] = (float)sin(-2.0 * PI * k / BM_NFFT);
    }
    for (int i = 0; i < HALF; i++) {
        int r = 0;
        for (int b = 0; b < 8; b++) r |= ((i >> b) & 1) << (7 - b);
        s_bitrev[i] = (uint8_t)r;
    }
    /* mel filterbank (HTK), 32 bands 125..7500 Hz, triangular, unnormalised */
    double lo = hz_to_mel(125.0), hi = hz_to_mel(7500.0);
    double edges[BM_NMEL + 2];
    for (int i = 0; i < BM_NMEL + 2; i++) edges[i] = mel_to_hz(lo + (hi - lo) * i / (BM_NMEL + 1));
    uint16_t off = 0;
    for (int b = 0; b < BM_NMEL; b++) {
        double l = edges[b], c = edges[b + 1], r = edges[b + 2];
        int first = -1, len = 0;
        for (int k = 0; k < BM_NBINS; k++) {
            double f = (double)k * BM_FS_HZ / BM_NFFT;
            double w = 0.0;
            if (f > l && f <= c) w = (f - l) / (c - l);
            else if (f > c && f < r) w = (r - f) / (r - c);
            if (w > 0.0) {
                if (first < 0) first = k;
                if (off + len < MEL_MAX_W) s_mel_w[off + len] = (float)w;
                len++;
            }
        }
        s_mel_start[b] = (uint16_t)(first < 0 ? 0 : first);
        s_mel_len[b] = (uint16_t)len;
        s_mel_off[b] = off;
        off = (uint16_t)(off + len);
    }
    s_init = true;
}

/* C3 noise-floor tracker state (one extractor instance per image/process: task_audio's s_feat, or the host tool). */
static float s_floor;
static bool s_floor_ok;
#define C3_FLOOR_RISE 0.004f
#define C3_VOICE_ABOVE_FLOOR 1.0f

void bm_feat_reset(bm_feat_t *f)
{
    memset(f, 0, sizeof *f);
    s_floor = 0.0f;
    s_floor_ok = false;
}

static void fft256(float *re, float *im)
{
    for (int i = 0; i < HALF; i++) {
        int j = s_bitrev[i];
        if (j > i) {
            float t = re[i]; re[i] = re[j]; re[j] = t;
            t = im[i]; im[i] = im[j]; im[j] = t;
        }
    }
    for (int size = 2; size <= HALF; size <<= 1) {
        int half = size >> 1, step = HALF / size;
        for (int start = 0; start < HALF; start += size) {
            for (int k = 0; k < half; k++) {
                float wr = s_tw_re[k * step], wi = s_tw_im[k * step];
                int a = start + k, b = a + half;
                float tr = re[b] * wr - im[b] * wi;
                float ti = re[b] * wi + im[b] * wr;
                re[b] = re[a] - tr;
                im[b] = im[a] - ti;
                re[a] = re[a] + tr;
                im[a] = im[a] + ti;
            }
        }
    }
}

/* Power spectrum of a real 512-sample frame via one 256-point complex FFT. */
static void real_power(bm_feat_t *f, const float *x)
{
    for (int n = 0; n < HALF; n++) {
        f->re[n] = x[2 * n];
        f->im[n] = x[2 * n + 1];
    }
    fft256(f->re, f->im);
    for (int k = 0; k <= HALF; k++) {
        int k1 = k % HALF, k2 = (HALF - k) % HALF;
        float zr = f->re[k1], zi = f->im[k1];
        float cr = f->re[k2], ci = -f->im[k2];           /* conj(Z[N/2-k]) */
        float er = 0.5f * (zr + cr), ei = 0.5f * (zi + ci);   /* even part */
        float dr = 0.5f * (zr - cr), di = 0.5f * (zi - ci);
        float orr = di, oi = -dr;                          /* odd part = (Z - conj)/(2i) */
        float xr = er + (s_post_re[k] * orr - s_post_im[k] * oi);
        float xi = ei + (s_post_re[k] * oi + s_post_im[k] * orr);
        f->power[k] = xr * xr + xi * xi;
    }
}

void bm_feat_frame_logmel(bm_feat_t *f, const float *in, float logmel[BM_NMEL], float *log_energy, float *harm,
                          float *f0_hz, float *centroid_hz)
{
    float mean = 0.0f;
    for (int n = 0; n < BM_FRAME; n++) mean += in[n];
    mean /= (float)BM_FRAME;
    float e = 0.0f;
    for (int n = 0; n < BM_FRAME; n++) {
        float v = (in[n] - mean) * s_hann[n];
        f->frame[n] = v;
        e += v * v;
    }
    *log_energy = logf(e / (float)BM_FRAME + 1e-10f);

    /* normalised autocorrelation, lags 22..160 */
    float best = 0.0f;
    int best_lag = 0;
    {
        /* prefix energy sums reuse f->power[] as scratch (257 floats is too short for
         * 513 sums), so compute the two partial energies incrementally instead. */
        float e_head = e, e_tail = e;   /* sum x^2 over [0, N-L) and [L, N) */
        for (int L = 1; L < LAG_MIN; L++) {
            e_head -= f->frame[BM_FRAME - L] * f->frame[BM_FRAME - L];
            e_tail -= f->frame[L - 1] * f->frame[L - 1];
        }
        static float nr[LAG_MAX + 1];
        for (int L = LAG_MIN; L <= LAG_MAX; L++) {
            e_head -= f->frame[BM_FRAME - L] * f->frame[BM_FRAME - L];
            e_tail -= f->frame[L - 1] * f->frame[L - 1];
            float r = 0.0f;
            for (int n = 0; n < BM_FRAME - L; n++) r += f->frame[n] * f->frame[n + L];
            float d = e_head * e_tail;
            nr[L] = d > 1e-20f ? r / sqrtf(d) : 0.0f;
            if (nr[L] > best) best = nr[L];
        }
        /* prefer the shortest lag within 90 % of the best peak (avoids sub-octave picks) */
        for (int L = LAG_MIN; L <= LAG_MAX && best > 0.0f; L++) {
            if (nr[L] >= 0.9f * best && (L == LAG_MAX || nr[L] >= nr[L + 1]) && (L == LAG_MIN || nr[L] >= nr[L - 1])) {
                best_lag = L;
                break;
            }
        }
    }
    *harm = best > 0.0f ? best : 0.0f;
    *f0_hz = best_lag ? (float)BM_FS_HZ / (float)best_lag : 0.0f;

    real_power(f, f->frame);
    float num = 0.0f, den = 0.0f;
    for (int k = 0; k < BM_NBINS; k++) {
        num += (float)k * ((float)BM_FS_HZ / (float)BM_NFFT) * f->power[k];
        den += f->power[k];
    }
    *centroid_hz = den > 1e-20f ? num / den : 0.0f;
    for (int b = 0; b < BM_NMEL; b++) {
        float s = 0.0f;
        const float *w = &s_mel_w[s_mel_off[b]];
        const float *p = &f->power[s_mel_start[b]];
        for (int i = 0; i < s_mel_len[b]; i++) s += w[i] * p[i];
        logmel[b] = logf(s + 1e-7f);
    }
}

static void finalize(bm_feat_t *f, float out[BM_FEAT_DIM])
{
    const float n = (float)BM_WIN_FRAMES;
    float level = 0.0f;
    for (int b = 0; b < BM_NMEL; b++) {
        float m = f->sum_mel[b] / n;
        float v = f->sum2_mel[b] / n - m * m;
        out[b] = m;
        out[BM_NMEL + b] = sqrtf(v > 0.0f ? v : 0.0f);
        level += m;
    }
    level /= (float)BM_NMEL;
    for (int b = 0; b < BM_NMEL; b++) out[b] -= level;
    float me = f->sum_e / n, ve = f->sum2_e / n - me * me;
    out[64] = me;
    out[65] = sqrtf(ve > 0.0f ? ve : 0.0f);
    out[66] = (float)f->n_hi_voiced / n;
    out[67] = (float)f->n_lo_voiced / n;
    out[68] = f->sum_harm / n;
    out[69] = f->sum_flux / (n - 1.0f);
    out[70] = (f->sum_centroid / n) / 8000.0f;
    uint32_t active = 0;
    for (int i = 0; i < BM_WIN_FRAMES; i++) active += f->e_hist[i] >= f->max_e - 4.6051702f;   /* 20 dB */
    out[71] = (float)active / n;
}

bool bm_feat_push(bm_feat_t *f, const int16_t *pcm, uint32_t count, float out[BM_FEAT_DIM])
{
    bool emitted = false;
    if (count > BM_HOP) count = BM_HOP;
    memmove(f->ring, f->ring + count, (BM_FRAME - count) * sizeof(float));
    for (uint32_t i = 0; i < count; i++) f->ring[BM_FRAME - count + i] = (float)pcm[i] * (1.0f / 32768.0f);
    f->have = f->have + count > BM_FRAME ? BM_FRAME : f->have + count;
    f->since_hop += count;
    if (f->have < BM_FRAME || f->since_hop < BM_HOP) return false;
    f->since_hop -= BM_HOP;

    float le, harm, f0, cen;
    bm_feat_frame_logmel(f, f->ring, f->mel, &le, &harm, &f0, &cen);
    uint32_t i = f->frames;
    for (int b = 0; b < BM_NMEL; b++) {
        f->sum_mel[b] += f->mel[b];
        f->sum2_mel[b] += f->mel[b] * f->mel[b];
    }
    if (i > 0) {
        float flux = 0.0f;
        for (int b = 0; b < BM_NMEL; b++) flux += fabsf(f->mel[b] - f->prev_mel[b]);
        f->sum_flux += flux / (float)BM_NMEL;
    }
    memcpy(f->prev_mel, f->mel, sizeof f->prev_mel);
    f->sum_e += le;
    f->sum2_e += le * le;
    if (i == 0 || le > f->max_e) f->max_e = le;
    f->e_hist[i] = le;
    f->sum_centroid += cen;
    f->sum_harm += harm;
    /* C3 (BMFEAT2): voicing gate relative to the tracked noise floor instead of the absolute -12 nats (~ -48 dBFS),
     * which suppressed the cry-pitch features for faint cries at 30-40 cm (ml/c2/BENCHMARK.md amendment 3). */
    if (!s_floor_ok || le < s_floor) { s_floor = le; s_floor_ok = true; }
    else s_floor += C3_FLOOR_RISE;
    bool voiced = harm > 0.6f && le > s_floor + C3_VOICE_ABOVE_FLOOR && le > -23.0f;
    if (voiced && f0 >= 250.0f) f->n_hi_voiced++;
    else if (voiced && f0 > 0.0f) f->n_lo_voiced++;
    f->frames++;

    if (f->frames == BM_WIN_FRAMES) {
        finalize(f, out);
        emitted = true;
        /* reset window accumulators, keep the stream ring */
        f->frames = 0;
        memset(f->sum_mel, 0, sizeof f->sum_mel);
        memset(f->sum2_mel, 0, sizeof f->sum2_mel);
        f->sum_e = f->sum2_e = f->max_e = 0.0f;
        f->sum_flux = f->sum_centroid = f->sum_harm = 0.0f;
        f->n_hi_voiced = f->n_lo_voiced = 0;
    }
    return emitted;
}
