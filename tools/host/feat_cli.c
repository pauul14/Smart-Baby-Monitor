/*
 * feat_cli.c - host wrapper around src/audio/features.c (the exact firmware code).
 *
 * Protocol on stdin/stdout (binary, little-endian), one request after another:
 *   request : u32 n_samples, then n_samples x int16 PCM (16 kHz mono); n_samples = 0 ends.
 *   window mode (default) reply: u32 n_windows, then n_windows x BM_FEAT_DIM float32
 *   frame mode (--frames) reply: u32 n_frames, then n_frames x (32 logmel, log_e, harm, f0, centroid) float32
 * Each request starts from a reset extractor (clips are independent).
 */
#include "features.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

static int read_all(void *p, size_t n) { return fread(p, 1, n, stdin) == n; }

int main(int argc, char **argv)
{
    int frames_mode = argc > 1 && strcmp(argv[1], "--frames") == 0;
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    bm_feat_init();
    static bm_feat_t f;
    for (;;) {
        uint32_t n;
        if (!read_all(&n, 4) || n == 0) break;
        int16_t *pcm = (int16_t *)malloc((size_t)n * 2 + 2);
        if (!pcm || !read_all(pcm, (size_t)n * 2)) return 2;
        bm_feat_reset(&f);
        if (frames_mode) {
            uint32_t nf = n >= BM_FRAME ? 1 + (n - BM_FRAME) / BM_HOP : 0;
            fwrite(&nf, 4, 1, stdout);
            float frame[BM_FRAME], out[BM_NMEL + 4];
            for (uint32_t i = 0; i < nf; i++) {
                for (int k = 0; k < BM_FRAME; k++) frame[k] = (float)pcm[i * BM_HOP + k] * (1.0f / 32768.0f);
                bm_feat_frame_logmel(&f, frame, out, &out[BM_NMEL], &out[BM_NMEL + 1], &out[BM_NMEL + 2], &out[BM_NMEL + 3]);
                fwrite(out, sizeof(float), BM_NMEL + 4, stdout);
            }
        } else {
            uint32_t cap = n / BM_WIN_SAMPLES + 2, nw = 0;
            float *outv = (float *)malloc((size_t)cap * BM_FEAT_DIM * sizeof(float));
            if (!outv) return 2;
            for (uint32_t i = 0; i + BM_HOP <= n; i += BM_HOP) {
                if (bm_feat_push(&f, pcm + i, BM_HOP, outv + (size_t)nw * BM_FEAT_DIM) && nw + 1 < cap) nw++;
            }
            fwrite(&nw, 4, 1, stdout);
            fwrite(outv, sizeof(float), (size_t)nw * BM_FEAT_DIM, stdout);
            free(outv);
        }
        fflush(stdout);
        free(pcm);
    }
    return 0;
}
