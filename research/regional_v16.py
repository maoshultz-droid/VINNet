"""Region-specific UA stackers. Only predicted makes select thresholds."""

import json
from collections import defaultdict
from catboost import CatBoostClassifier
from .ensemble_v15 import Stack, base, region, matrix, breakdown, fitting, torch

OUT = base.ROOT.parent / "v16"
TARGETS = {"Europe": 0.977, "Asia": 0.978, "North America": 0.983}
FILES = {"Europe": "eu", "Asia": "asia", "North America": "na"}


def route(k):
    r = region(k[0])
    return r if r in TARGETS else "other"


def fit_thresholds(t, w, target):
    default = base.choose(t, w, target)
    groups = defaultdict(dict)
    for k, v in w.items():
        groups[v[1][0]][k] = v
    custom = {}
    for make, options in groups.items():
        if sum(t[k].total() for k in options) >= 1500:
            custom[make] = base.choose(t, options, target)
    return dict(default=default, custom=custom)


def accept(policy, v):
    score, label = v
    return score >= policy["custom"].get(label[0], policy["default"])


def group(t):
    parts = defaultdict(dict)
    for k, v in t.items():
        parts[route(k)][k] = v
    return parts


def model_path(r):
    return OUT / (FILES[r] + ".cbm") if r in FILES else OUT.parent / "v15" / "stack.cbm"


def apply(stack, truth, votes, policy, calibrate):
    selected = {}
    regional = {}
    for r, t in group(truth).items():
        model = CatBoostClassifier().load_model(str(model_path(r)))
        _, w = base.predict(model, matrix(t, votes, stack.old.lookup))
        if calibrate:
            policy[r] = fit_thresholds(t, w, TARGETS.get(r, 0.98))
        for k, v in w.items():
            if v[0] >= policy[r]["default"]:
                regional[k] = v
            if accept(policy[r], v):
                selected[k] = v
    return regional, selected


def run():
    OUT.mkdir(exist_ok=True)
    torch.set_num_threads(2)
    s = Stack()
    t, v = s.votes(list(base.read("calibration")))
    for r, part in group({k: c for k, c in t.items() if fitting(k[0])}).items():
        if r not in FILES:
            continue
        _, _, x, h, w = matrix(part, v, s.old.lookup)
        model = CatBoostClassifier(
            loss_function="CrossEntropy",
            iterations=115,
            depth=4,
            learning_rate=0.06,
            random_seed=17,
            thread_count=4,
            verbose=False,
            allow_writing_files=False,
        )
        model.fit(x, h / w, sample_weight=w)
        model.save_model(str(model_path(r)))
    policy = {}
    valid = {k: c for k, c in t.items() if not fitting(k[0])}
    a, b = apply(s, valid, v, policy, True)
    report = dict(
        calibration=dict(
            regional=base.metrics(valid, a, 0), personalized=base.metrics(valid, b, 0)
        )
    )
    (OUT / "policy.json").write_text(json.dumps(policy, indent=2))
    t, v = s.votes(list(base.read("test")))
    a, b = apply(s, t, v, policy, False)
    for name, w in (
        ("baseline", s.baseline(t, v)),
        ("regional", a),
        ("personalized", b),
    ):
        report[name] = dict(overall=base.metrics(t, w, 0), groups=breakdown(t, w))
        print(name, report[name]["overall"], flush=True)
    (OUT / "results.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
