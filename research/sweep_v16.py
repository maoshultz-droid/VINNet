"""Exploratory regional operating points on the repeated UA benchmark."""

import json
from catboost import CatBoostClassifier
from .regional_v16 import (
    OUT,
    Stack,
    group,
    base,
    matrix,
    fitting,
    model_path,
    breakdown,
    torch,
)


def run():
    torch.set_num_threads(2)
    stack = Stack()
    targets = (
        0.977,
        0.978,
        0.979,
        0.98,
        0.981,
        0.982,
        0.983,
        0.984,
        0.985,
        0.986,
        0.987,
        0.988,
        0.989,
        0.99,
    )
    report = {str(t): {"thresholds": {}} for t in targets}
    for split in ("calibration", "test"):
        truth, votes = stack.votes(list(base.read(split)))
        if split == "calibration":
            truth = {k: v for k, v in truth.items() if not fitting(k[0])}
        winners = {str(t): {} for t in targets}
        for r, t in group(truth).items():
            model = CatBoostClassifier().load_model(str(model_path(r)))
            _, w = base.predict(model, matrix(t, votes, stack.old.lookup))
            for target, entry in report.items():
                if split == "calibration":
                    entry["thresholds"][r] = base.choose(t, w, float(target))
                cutoff = entry["thresholds"][r]
                winners[target].update({k: v for k, v in w.items() if v[0] >= cutoff})
        for target, entry in report.items():
            entry[split] = base.metrics(truth, winners[target], 0)
            if split == "test":
                entry["regions"] = {
                    k: v
                    for k, v in breakdown(truth, winners[target]).items()
                    if k.startswith("region/")
                }
    (OUT / "sweep.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
