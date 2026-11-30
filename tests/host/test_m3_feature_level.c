// SOURCES: src/audio/features.c src/core/logic_ext.c
/*
 * test_m3_feature_level.c - offline validation of microphone check M3 (HW-04 finding) with the UNCHANGED,
 * frozen feature extractor (src/audio/features.c, contract BMFEAT1). SYNTHETIC signals only; no hardware.
 *
 * Question: is "#WIN level (feature[64], mean of 64 per-frame log energies) rises >= 1.38 nats" a valid test of a
 * TRANSIENT (hand clap) response, as it is for a SUSTAINED tone? The harness mirrors the firmware path:
 * 256-sample chunks -> bm_pcm_acc_add (in_* statistics) -> bm_feat_push; on window completion -> stats finish/reset.
 *
 * Cases (quiet floor = Gaussian noise, AC RMS 76.45 = HW-04 quiet median):
 *   sustained 1 kHz tone: x2 RMS, and the HW-04 tone (total in_ac 162.9)
 *   transient claps: 1/3/5 decaying noise bursts (tau 5/15/40 ms) scaled to window in_ac 1026 (HW-04 clap max)
 *   transient claps at x2 window RMS (minimum M7 response)
 * Asserts the facts the revised criterion relies on; prints a table (stdout) for the evidence file.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "bm_core.h"
#include "features.h"

#define WINS 4                      /* windows per case; window 0 (first after reset, 16640 samples) is skipped */
#define NS   (BM_WIN_SAMPLES * WINS + BM_HOP)
static const double QUIET_AC = 76.45, LN6DB = 1.3815510557964272;

static int fails, checks;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("FAIL: " __VA_ARGS__); printf("\n"); } } while (0)

static uint64_t rng = 0x9E3779B97F4A7C15ull;
static double urand(void) { rng = rng * 6364136223846793005ull + 1442695040888963407ull; return ((rng >> 11) + 0.5) / 9007199254740992.0; }
static double gauss(void) { return sqrt(-2.0 * log(urand())) * cos(6.283185307179586 * urand()); }

static double sig[NS];
static int16_t pcm[NS];

typedef struct { double level, level_std, act, in_ac; uint32_t n, clip; } win_t;

/* firmware path: chunks of AUDIO_HALF_FRAMES (= BM_HOP) samples */
static int run(win_t *w)
{
    static bm_feat_t f;
    float out[BM_FEAT_DIM];
    bm_pcm_acc_t acc;
    bm_pcm_stats_t st;
    bm_feat_reset(&f);
    bm_pcm_acc_reset(&acc);
    int k = 0;
    for (uint32_t i = 0; i + BM_HOP <= NS; i += BM_HOP) {
        bm_pcm_acc_add(&acc, &pcm[i], BM_HOP, 1u);
        if (bm_feat_push(&f, &pcm[i], BM_HOP, out)) {
            bm_pcm_acc_finish(&acc, &st);
            bm_pcm_acc_reset(&acc);
            if (k < WINS) w[k++] = (win_t){out[64], out[65], out[71], st.ac_rms, st.n, st.clip};
        }
    }
    return k;
}

static void quantise(void)
{
    for (int i = 0; i < NS; i++) {
        double v = floor(sig[i] + 0.5);
        pcm[i] = (int16_t)(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
    }
}

static void quiet(void) { for (int i = 0; i < NS; i++) sig[i] = QUIET_AC * gauss(); }

static void add_tone(double amp) { for (int i = 0; i < NS; i++) sig[i] += amp * sin(6.283185307179586 * 1000.0 * i / BM_FS_HZ); }

/* n claps per window, decaying noise bursts, scaled so that the window's AC RMS = target (before clipping) */
static void add_claps(int n, double tau_ms, double target_ac)
{
    static double burst[NS];
    memset(burst, 0, sizeof burst);
    for (int w = 0; w < WINS; w++) {
        for (int c = 0; c < n; c++) {
            int start = BM_HOP + w * BM_WIN_SAMPLES + (int)((c + 0.37) * BM_WIN_SAMPLES / n);
            for (int i = 0; i < (int)(tau_ms * 16 * 8) && start + i < NS; i++)
                burst[start + i] += gauss() * exp(-i / (tau_ms * 16.0)) * (i < 16 ? i / 16.0 : 1.0);
        }
    }
    double e = 0;                       /* scale on window 1 (a full window of the measured range) */
    for (int i = BM_HOP + BM_WIN_SAMPLES; i < BM_HOP + 2 * BM_WIN_SAMPLES; i++) e += burst[i] * burst[i];
    double want = target_ac * target_ac - QUIET_AC * QUIET_AC;
    double g = sqrt(want / (e / BM_WIN_SAMPLES));
    for (int i = 0; i < NS; i++) sig[i] += g * burst[i];
}

typedef struct { double level, level_std, act, in_ac; uint32_t clip; } med_t;

static med_t measure(const char *name, med_t *ref)
{
    win_t w[WINS];
    quantise();
    int k = run(w);
    CHECK(k == WINS, "%s: %d windows", name, k);
    CHECK(w[0].n == BM_WIN_SAMPLES + BM_HOP, "%s: first window n=%lu (expected 16640 as on hardware)", name, (unsigned long)w[0].n);
    med_t m = {0};
    for (int i = 1; i < k; i++) {      /* windows 1..3: n = 16384 */
        CHECK(w[i].n == BM_WIN_SAMPLES, "%s: window %d n=%lu", name, i, (unsigned long)w[i].n);
        m.level += w[i].level / (k - 1); m.level_std += w[i].level_std / (k - 1);
        m.act += w[i].act / (k - 1); m.in_ac += w[i].in_ac / (k - 1); m.clip += w[i].clip;
    }
    if (ref)
        printf("| %-38s | %8.1f | x%6.2f (%+6.2f dB) | %7.3f | %+6.2f | %6.3f | %5.3f | %4lu |\n", name, m.in_ac,
               m.in_ac / ref->in_ac, 20 * log10(m.in_ac / ref->in_ac), m.level, m.level - ref->level, m.level_std,
               m.act, (unsigned long)m.clip);
    else
        printf("| %-38s | %8.1f | %-20s | %7.3f | %6s | %6.3f | %5.3f | %4lu |\n", name, m.in_ac, "(reference)", m.level,
               "-", m.level_std, m.act, (unsigned long)m.clip);
    return m;
}

int main(void)
{
    bm_feat_init();
    printf("M3 offline validation, unchanged extractor %s, SYNTHETIC signals (no hardware)\n", BM_FEAT_VERSION);
    printf("| case | in_ac | in_ac vs quiet | level f[64] | dlevel (nats) | f[65] std | f[71] act | clip |\n|---|---|---|---|---|---|---|---|\n");

    quiet();
    med_t q = measure("quiet (noise, AC RMS 76.45)", NULL);
    /* the harness reproduces the hardware quiet level (-13.13 at in_ac 76.45) -> same scale and framing */
    CHECK(fabs(q.level - (-13.13)) < 0.3, "quiet level %.3f not near HW-04 -13.13", q.level);

    quiet(); add_tone(sqrt(2.0 * 3.0) * QUIET_AC);                 /* total RMS = 2 x quiet */
    med_t t2 = measure("sustained tone, total x2 RMS", &q);
    CHECK(fabs((t2.level - q.level) - LN6DB) < 0.1, "x2 sustained: dlevel %.3f, expected 1.38", t2.level - q.level);

    quiet(); add_tone(sqrt(2.0) * sqrt(162.865 * 162.865 - QUIET_AC * QUIET_AC));
    med_t th = measure("sustained tone = HW-04 (in_ac 162.9)", &q);
    CHECK(fabs((th.level - q.level) - 1.53) < 0.15, "HW-04 tone replay: dlevel %.3f, hardware +1.53", th.level - q.level);

    double worst_rise = 0;
    static const double taus[] = {5, 15, 40};
    static const int ns[] = {1, 3, 5};
    char name[64];
    for (int a = 0; a < 3; a++) {
        for (int b = 0; b < 3; b++) {
            quiet(); add_claps(ns[b], taus[a], 1026.06);
            snprintf(name, sizeof name, "%d clap(s)/win, tau %2.0f ms, in_ac 1026", ns[b], taus[a]);
            med_t c = measure(name, &q);
            CHECK(c.in_ac / q.in_ac > 2.0, "%s: in_ac ratio %.2f", name, c.in_ac / q.in_ac);
            if (ns[b] == 1 && c.level - q.level > worst_rise) worst_rise = c.level - q.level;
            if (ns[b] == 1) CHECK(c.level - q.level < LN6DB, "%s: single clap moved level %.3f >= 1.38", name, c.level - q.level);
        }
    }
    for (int a = 0; a < 3; a++) {
        quiet(); add_claps(1, taus[a], 2.0 * QUIET_AC);
        snprintf(name, sizeof name, "1 clap/win, tau %2.0f ms, in_ac x2", taus[a]);
        med_t c = measure(name, &q);
        CHECK(c.level - q.level < 0.5, "%s: dlevel %.3f", name, c.level - q.level);
    }
    printf("\nsingle clap at the HW-04 clap RMS (x13.4, +22.6 dB): level rise <= %.2f nats (< 1.38 required by M3)\n", worst_rise);
    printf("host m3 validation: %d checks, %d failed\n", checks, fails);
    return fails ? 1 : 0;
}
