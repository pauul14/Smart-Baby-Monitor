/*
 * cry_model.h - window classifier for BMFEAT1 features (generated parameters in
 * cry_model_data.h, written by ml/train.py; do not edit that file by hand).
 * prob = sigmoid( w2 . relu(W1 . z + b1) + b2 ),  z = (x - mean) / scale
 * (n_hidden == 0 -> logistic regression: prob = sigmoid(w2 . z + b2)).
 */
#ifndef BM_CRY_MODEL_H
#define BM_CRY_MODEL_H

#include "features.h"

float bm_cry_prob(const float x[BM_FEAT_DIM]);
const char *bm_cry_model_id(void);
float bm_cry_model_threshold(void);
int bm_cry_model_hidden(void);

#endif
