"""Model forward pass in numpy float32 (same arithmetic as src/audio/cry_model.c)."""
import numpy as np


def prob(p, X):
    z = (X.astype(np.float32) - np.array(p["mean"], np.float32)) / np.array(p["scale"], np.float32)
    if p["hidden"]:
        h = np.maximum(z @ np.array(p["W1"], np.float32).T + np.array(p["b1"], np.float32), 0)
        a = h @ np.array(p["w2"], np.float32) + p["b2"]
    else:
        a = z @ np.array(p["w2"], np.float32) + p["b2"]
    return 1 / (1 + np.exp(-a))
