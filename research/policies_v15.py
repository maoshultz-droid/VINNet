"""Exploratory operating points after inspecting the primary benchmark."""

from .ensemble_v15 import (
    OUT,
    Stack,
    base,
    fitting,
    matrix,
    breakdown,
    CatBoostClassifier,
    json,
    torch,
)


def run():
    torch.set_num_threads(2)
    s = Stack()
    model = CatBoostClassifier().load_model(str(OUT / "stack.cbm"))
    report = {}
    for split in ("calibration", "test"):
        truth, votes = s.votes(list(base.read(split)))
        if split == "calibration":
            truth = {k: v for k, v in truth.items() if not fitting(k[0])}
        old = s.baseline(truth, votes)
        _, p = base.predict(model, matrix(truth, votes, s.old.lookup))
        for target in (0.978, 0.98, 0.982):
            r = report.setdefault(str(target), {})
            if split == "calibration":
                r["cutoff"] = base.choose(truth, p, target)
            accepted = {k: v for k, v in p.items() if v[0] >= r["cutoff"]}
            r[split] = base.metrics(truth, accepted, 0)
            if split == "test":
                r["groups"] = breakdown(truth, accepted)
        extra = {k: v for k, v in p.items() if k not in old}
        r = report.setdefault("fallback", {})
        if split == "calibration":
            r["cutoff"] = base.choose(truth, extra, 0.975)
            (OUT / "exploratory_policy.json").write_text(json.dumps(report))
        r[split] = base.metrics(
            truth, old | {k: v for k, v in extra.items() if v[0] >= r["cutoff"]}, 0
        )
    (OUT / "exploratory.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
