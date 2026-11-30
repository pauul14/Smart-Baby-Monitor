"""Single development-only check of a small nonlinear alternative to C8.

Use C6/C7 cached development features at the same source-group folds and gates
as C7 and C8. A shallow boosted tree can use interactions between YAMNet scores
and acoustic features. Fit with equal total class weights and use the strongest
of three windows. One fixed setup, no class or condition labels at inference.
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bca182_context_screen_20261129"))
from screen import CAPS, CONDS, RECALL_FLOORS, load_dev


PARAMETERS = {"max_iter": 80, "learning_rate": 0.075, "max_leaf_nodes": 7, "min_samples_leaf": 20,
              "l2_regularization": 4.0, "early_stopping": False, "random_state": 182}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", type=Path)
    args = ap.parse_args()
    ml = args.project / "ml"
    report = HERE / "small_tree_development.json"
    if report.exists():
        raise ValueError("The fixed development check has already been recorded")
    _, context, y, _, folds = load_dev(args.project)
    group_keys = []
    for path in sorted((ml / "data/c6").glob("dev_*.jsonl")):
        with path.open(encoding="utf-8") as stream:
            group_keys.extend((r["group"], r["clip"]) for line in stream if (r := json.loads(line))["eligible"])
    extra = {}
    for path in sorted((ml / "data/c7").glob("dev_*.jsonl")):
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                key = row["group"], row["clip"]
                if key in extra:
                    raise ValueError("Duplicate C7 development scores")
                extra[key] = [row[c] for c in CONDS]
    if set(extra) != set(group_keys) or len(group_keys) != len(y):
        raise ValueError("C6 and C7 development groups differ")
    scores = np.asarray([extra[key] for key in group_keys])
    if scores.shape != (len(y), 2, 3, 8) or not np.isfinite(scores).all():
        raise ValueError("Missing YAMNet class scores")
    x = np.concatenate([context, scores], axis=-1)
    widths = x.shape[-1]
    predictions = np.zeros((len(y), 2), dtype=bool)
    cuts = []
    for fold in range(5):
        test = folds == fold
        calibration = folds == (fold + 1) % 5
        train = ~(test | calibration)
        window_y = np.repeat(y[train], 6)
        weights = np.where(window_y, len(window_y) / (2 * window_y.sum()),
                           len(window_y) / (2 * (~window_y).sum()))
        model = HistGradientBoostingClassifier(**PARAMETERS)
        model.fit(x[train].reshape(-1, widths), window_y, sample_weight=weights)
        cal = model.predict_proba(x[calibration].reshape(-1, widths))[:, 1].reshape(-1, 2, 3).max(axis=-1)
        negatives = np.sort(cal[~y[calibration]], axis=0)[::-1]
        cut = max(float(np.nextafter(negatives[int(len(negatives) * cap), j], np.inf)) for j, cap in enumerate(CAPS))
        cuts.append(cut)
        result = model.predict_proba(x[test].reshape(-1, widths))[:, 1].reshape(-1, 2, 3).max(axis=-1)
        predictions[test] = result >= cut
        print(f"Development fold {fold + 1}/5 complete", flush=True)
    results = {}
    for j, cond in enumerate(CONDS):
        results[cond] = {"tp": int(np.sum(predictions[:, j] & y)), "cries": int(np.sum(y)),
                         "fp": int(np.sum(predictions[:, j] & ~y)), "noncry": int(np.sum(~y))}
    passed = all(r["tp"] / r["cries"] >= floor and r["fp"] / r["noncry"] <= cap
                 for r, floor, cap in zip(results.values(), RECALL_FLOORS, CAPS, strict=True))
    info = {"stage": "development-only grouped screen", "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "parameters": PARAMETERS, "threshold_rule": "maximum of three; one calibration cutoff for both conditions",
            "thresholds": cuts, "results": results, "passed": passed}
    with report.open("x", encoding="utf-8") as output:
        json.dump(info, output, indent=2)
        output.write("\n")
    print(json.dumps(info, indent=2), flush=True)


if __name__ == "__main__":
    main()
