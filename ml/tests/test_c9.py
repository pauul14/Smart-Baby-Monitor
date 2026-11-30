"""C9 checks on generated data only (no project audio, feature caches or scores)."""
import pathlib
import sys

import numpy as np
import pytest

ML = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ML / "c9"))
pytest.importorskip("sklearn")
try:
    import c9
except Exception as e:  # noqa: BLE001  (local model folder or LiteRT missing)
    pytest.skip(f"C9 dependencies missing: {e}", allow_module_level=True)


def test_pool_layout():
    rng = np.random.default_rng(1)
    cuts, embs, b = rng.random((2, 24, 512)), rng.random((2, 1024)), rng.random((2, 72))
    cand, ceil = c9.pool(list(cuts), list(embs), b)
    assert cand.shape == ceil.shape == (1096,)
    assert np.allclose(cand[:512], (cuts[0].mean(0) + cuts[1].mean(0)) / 2, atol=1e-6)
    assert np.allclose(cand[512:1024], np.maximum(cuts[0].max(0), cuts[1].max(0)), atol=1e-6)
    assert np.allclose(ceil[:1024], embs.mean(0), atol=1e-6)
    assert np.allclose(cand[1024:], b.mean(0), atol=1e-6) and np.array_equal(cand[1024:], ceil[1024:])


def test_row_weights_balance_classes_groups_and_conditions():
    cry = np.array([1, 1, 1, 0, 0, 0, 0, 0], bool)
    group = np.array(["a", "a", "a", "b", "b", "c", "c", "c"])
    clean = np.array([1, 1, 0, 1, 0, 1, 0, 0], bool)
    w = c9.row_weights(cry, group, clean)
    assert w.mean() == pytest.approx(1)
    assert w[cry].sum() == pytest.approx(w[~cry].sum())
    assert w[group == "b"].sum() == pytest.approx(w[group == "c"].sum())
    for g in "abc":
        assert w[(group == g) & clean].sum() == pytest.approx(w[(group == g) & ~clean].sum())


def test_cut_matches_student_screen_rule():
    rng = np.random.default_rng(2)
    s, cry = rng.normal(size=(200, 2)), np.zeros(200, bool)
    cry[:20] = True
    cut = c9.cut_for(s, cry)
    neg = s[~cry]
    assert (neg[:, 0] >= cut).sum() <= int(180 * 0.015) and (neg[:, 1] >= cut).sum() <= int(180 * 0.025)
    lower = np.nextafter(cut, -np.inf)
    assert (neg[:, 0] >= lower).sum() > int(180 * 0.015) or (neg[:, 1] >= lower).sum() > int(180 * 0.025)


@pytest.mark.parametrize("counts,ok", [((126, 89, 13, 23), True), ((125, 89, 13, 23), False), ((126, 88, 13, 23), False),
                                       ((126, 89, 14, 23), False), ((126, 89, 13, 24), False)])
def test_gates(counts, ok):
    c = {"clean": {"detected": counts[0], "cries": 148, "false_alerts": counts[2], "noncry": 927},
         "quiet": {"detected": counts[1], "cries": 148, "false_alerts": counts[3], "noncry": 927}}
    assert all(c9.gates(c).values()) is ok


def test_version_audio_is_repeatable_and_in_bounds():
    x = np.random.default_rng(3).normal(0, 0.1, 40000).astype(np.float32)
    calls = []

    def render(y, rng, level, floor, pad):
        calls.append((level, floor, pad))
        return y, None, None
    for v in c9.VERSIONS:
        a = c9.version_audio(x, 0, "clip", v, render)
        assert len(a) == c9.EXCERPT and np.array_equal(a, c9.version_audio(x, 0, "clip", v, render))
    assert (*c9.QUIET, False) in calls and c9.version_audio(x, 6400, "clip", "c0", render).shape == (c9.EXCERPT,)


def test_loudest_matches_c6_excerpt():
    x = np.zeros(60000, np.float32)
    x[20000:45000] = 0.2
    s = c9.loudest(x)
    assert np.array_equal(x[s:s + c9.EXCERPT], c9.c6.excerpt(x))
    assert c9.loudest(np.zeros(60000, np.float32)) is None and c9.loudest(np.ones(1000, np.float32)) is None


def synthetic(n=120, dim=6, shift=3.0, seed=4):
    rng, rows, meta = np.random.default_rng(seed), [], []
    for i in range(n):
        cry = i % 4 == 0
        for kind in ("clean", "quiet", "c0", "c1", "q0", "q1"):
            v = rng.normal(size=dim)
            v[0] += shift * cry
            rows.append(v)
            meta.append({"group": f"g{i:03d}", "kind": kind, "cry": cry, "category": "cry" if cry else "cat"})
    X = np.array(rows, np.float32)
    return {"candidate": X, "ceiling": X.copy()}, meta


def test_screen_never_fits_on_threshold_or_scored_folds(monkeypatch):
    monkeypatch.setattr(c9, "C_GRID", (0.01, 0.1))
    X, meta = synthetic()
    # tag every row with its fold; the tag must never appear in a fit that should exclude it
    folds = np.array([c9.fold_of(m["group"]) for m in meta])
    for a in X:
        X[a][:, -1] = folds
    seen, real = [], c9.fit_head

    def spy(Xf, cry, w, C):
        seen.append(frozenset(int(v) for v in np.unique(Xf[:, -1])))
        return real(Xf, cry, w, C)
    monkeypatch.setattr(c9, "fit_head", spy)
    res, models = c9.run_screen(X, meta)
    per_arm = len(seen) // 2
    per_fold = per_arm // 5
    assert per_fold == 2 * 3 + 1
    for k in range(5):
        banned = {k, (k + 1) % 5}
        block = seen[k * per_fold:(k + 1) * per_fold]
        assert all(not (s & banned) for s in block)
        assert all(len(s) == 2 for s in block[:-1]) and len(block[-1]) == 3
    assert set(models) == set(range(5)) and len(res["candidate"]["groups"]) == 120
    assert res["candidate"]["conditions"]["clean"]["cries"] == 30


def test_scored_labels_do_not_change_models_or_scores(monkeypatch):
    monkeypatch.setattr(c9, "C_GRID", (0.01,))
    X, meta = synthetic()
    a, ma = c9.run_screen(X, meta)
    k = 0
    flipped = [{**m, "cry": (not m["cry"]) if c9.fold_of(m["group"]) == k else m["cry"]} for m in meta]
    b, mb = c9.run_screen(X, flipped)
    assert ma[k] == mb[k]
    pick = lambda r: [g["margin"] for g in r["candidate"]["groups"] if g["fold"] == k]  # noqa: E731
    assert pick(a) == pick(b)


def test_ceiling_can_never_pass(monkeypatch):
    monkeypatch.setattr(c9, "C_GRID", (0.1,))
    X, meta = synthetic()
    for a in X:                                     # separable, and every non-cry scores the same (no chance exceedances)
        X[a][:] = 0
        X[a][:, 0] = [m["cry"] for m in meta]
    res, _ = c9.run_screen(X, meta)
    assert res["candidate"]["passes"] and not res["ceiling"]["passes"] and all(res["ceiling"]["gates"].values())


def test_real_network_on_generated_audio():
    from ai_edge_litert.interpreter import Interpreter
    from featlib import Extractor
    rng = np.random.default_rng(5)
    t = np.arange(c9.EXCERPT) / 16000
    pcm = np.clip((0.02 * np.sin(2 * np.pi * 450 * t) + rng.normal(0, 0.002, t.size)) * 32768, -32768, 32767).astype(np.int16)
    net = c9.Net()
    with Extractor() as ext:
        F = ext(pcm)
        cand, ceil, f0, y0 = c9.features(net, ext, pcm)
        assert F.shape == (2, 72) and np.array_equal(f0, ext(pcm[:c9.c6.SPAN_F])[0])
        assert np.allclose(cand[1024:], F.mean(0), atol=1e-6)
    s = pcm[:c9.SPAN_Y].astype(np.float32) / 32768
    plain = c9.c6.yamnet_windows(c9.bm.Pretrained(c9.GOOGLE, Interpreter), np.r_[s, np.zeros(40000, np.float32)])[0]
    assert y0 == plain
    assert (cand[:1024] >= 0).all() and (cand[:1024] <= 6.01).all() and (ceil[:1024] >= 0).all()
