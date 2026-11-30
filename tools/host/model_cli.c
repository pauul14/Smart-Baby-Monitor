/*
 * model_cli.c - host wrapper around src/audio/cry_model.c for parity tests.
 * stdin: u32 n, then n x BM_FEAT_DIM float32; stdout: n x float32 probabilities.
 */
#include "cry_model.h"
#include <stdio.h>
#include <stdlib.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

int main(void)
{
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    uint32_t n;
    if (fread(&n, 4, 1, stdin) != 1) return 1;
    float x[BM_FEAT_DIM];
    for (uint32_t i = 0; i < n; i++) {
        if (fread(x, sizeof(float), BM_FEAT_DIM, stdin) != BM_FEAT_DIM) return 2;
        float p = bm_cry_prob(x);
        fwrite(&p, sizeof p, 1, stdout);
    }
    return 0;
}
