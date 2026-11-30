/*
 * cry_model.c - fixed-size float inference for the generated cry model.
 * No dynamic memory; hidden activations on the caller's stack (<= 64 floats).
 */
#include "cry_model.h"
#include "cry_model_data.h"
#include <math.h>

#if BM_MODEL_IN != BM_FEAT_DIM
#error "cry_model_data.h was generated for a different feature dimension"
#endif

float bm_cry_prob(const float x[BM_FEAT_DIM])
{
    float z[BM_MODEL_IN];
    for (int i = 0; i < BM_MODEL_IN; i++) z[i] = (x[i] - bm_model_mean[i]) / bm_model_scale[i];
    float acc = bm_model_b2;
#if BM_MODEL_HIDDEN > 0
    for (int h = 0; h < BM_MODEL_HIDDEN; h++) {
        float a = bm_model_b1[h];
        const float *w = &bm_model_w1[h * BM_MODEL_IN];
        for (int i = 0; i < BM_MODEL_IN; i++) a += w[i] * z[i];
        if (a > 0.0f) acc += bm_model_w2[h] * a;
    }
#else
    for (int i = 0; i < BM_MODEL_IN; i++) acc += bm_model_w2[i] * z[i];
#endif
    if (acc > 30.0f) return 1.0f;
    if (acc < -30.0f) return 0.0f;
    return 1.0f / (1.0f + expf(-acc));
}

const char *bm_cry_model_id(void) { return BM_MODEL_ID; }
float bm_cry_model_threshold(void) { return BM_MODEL_THRESHOLD; }
int bm_cry_model_hidden(void) { return BM_MODEL_HIDDEN; }
