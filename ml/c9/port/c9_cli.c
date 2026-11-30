/*
 * c9_cli.c - host wrapper around c9_net.c (binary stdin/stdout, little-endian). Commands (one byte each):
 *   N: 6144 int8 log-mel            -> 12288 int8 (tensor 77)
 *   W: 15600 int16 PCM              -> 6144 int8 log-mel, 512 int32 sums, 512 int8 maxima
 *   H: 1096 float w, float b        -> (nothing; sets the head)
 *   L: two pools (as W writes them), two 72-float BMFEAT1 vectors -> float logit
 */
#include "c9_net.h"
#include <math.h>
#include <stdio.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

static int rd(void *p, size_t n) { return fread(p, 1, n, stdin) == n; }
static int rd_pool(c9_pool_t *p) { return rd(p->sum, sizeof p->sum) && rd(p->max, sizeof p->max); }

int main(void)
{
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    static int8_t mel[C9_FRAMES * C9_MEL], cut[6 * 4 * C9_CH];
    static int16_t pcm[C9_SPAN];
    static float x[C9_SPAN], w[C9_IN], bm[2][72], b;
    static c9_pool_t pool[2];
    c9_init();
    for (int cmd; (cmd = getchar()) != EOF;) {
        if (cmd == 'N') {
            if (!rd(mel, sizeof mel)) return 2;
            c9_net(mel, &pool[0], cut);
            fwrite(cut, 1, sizeof cut, stdout);
        } else if (cmd == 'W') {
            if (!rd(pcm, sizeof pcm)) return 2;
            float peak = 0.0f;
            for (int i = 0; i < C9_SPAN; i++) {
                x[i] = (float)pcm[i] * (1.0f / 32768.0f);
                if (fabsf(x[i]) > peak) peak = fabsf(x[i]);
            }
            for (int i = 0; i < C9_FRAMES; i++) c9_frame(x + i * 160, i);
            c9_quantise(peak, mel);
            c9_net(mel, &pool[0], NULL);
            fwrite(mel, 1, sizeof mel, stdout);
            fwrite(pool[0].sum, 1, sizeof pool[0].sum, stdout);
            fwrite(pool[0].max, 1, sizeof pool[0].max, stdout);
        } else if (cmd == 'H') {
            if (!rd(w, sizeof w) || !rd(&b, sizeof b)) return 2;
            continue;
        } else if (cmd == 'L') {
            if (!rd_pool(&pool[0]) || !rd_pool(&pool[1]) || !rd(bm, sizeof bm)) return 2;
            float z = c9_pair_logit(&pool[0], &pool[1], bm[0], bm[1], w, b);
            fwrite(&z, 1, sizeof z, stdout);
        } else {
            return 3;
        }
        fflush(stdout);
    }
    return 0;
}
