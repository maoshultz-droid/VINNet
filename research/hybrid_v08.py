"""Local v0.8 UA experiment."""

from collections import defaultdict, Counter
import json
import numpy as np
from catboost import CatBoostClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from . import ranker_v07 as base
from .mask_fit import learn, rules

OUT = base.ROOT.parent / "v08"
TARGET = 0.975


def adaptive(lookup):
    groups = defaultdict(dict)
    for f, (_, _, counts) in lookup.items():
        if len(f) == 8 and "*" not in f:
            groups[f[:3]][f] = counts
    return {
        w: [(mask, rules(values, mask)) for mask in learn(values)]
        for w, values in groups.items()
        if len(values) >= 3
    }


def generator(tables):
    def generate(lookup, f, c, use_year):
        extra = [None] * 4
        for i, (mask, table) in enumerate(tables.get(f[:3], ())):
            key = "".join(f[int(j) - 1] for j in mask)
            if key in table:
                label, n, share = table[key]
                # Only modal support is retained for adaptive rules.
                extra[i] = (n, label, Counter({label: n * share}))
        yield from base.candidates(lookup, f, c, use_year, extra)

    return generate


class Neural:
    def fit(self, x, h, w, epochs=40):
        self.scale = StandardScaler()
        z = self.scale.fit_transform(np.log1p(x))
        weights = np.r_[h, w - h]
        keep = weights > 0
        self.net = MLPClassifier((32, 16), random_state=17, max_iter=epochs, batch_size=512)
        self.net.fit(
            np.vstack([z, z])[keep],
            np.repeat([1, 0], len(h))[keep],
            sample_weight=weights[keep],
        )

    def predict_proba(self, x, thread_count=1):
        return self.net.predict_proba(self.scale.transform(np.log1p(x)))


def subset(truth, winners, lookup, novel):
    keys = {k: v for k, v in truth.items() if (k[0] not in lookup) == novel}
    return keys, {k: v for k, v in winners.items() if k in keys}


def score(truth, winners, lookup, policy):
    accepted = {
        k: v for k, v in winners.items() if v[0] >= policy[str(k[0] not in lookup)]
    }
    return dict(
        all=base.metrics(truth, accepted, 0),
        novel=base.metrics(*subset(truth, accepted, lookup, True), 0),
        available=base.metrics(truth, winners, 0),
    )


def run():
    import joblib

    OUT.mkdir(exist_ok=True)
    lookup = base.index(base.read("train"))
    tables = adaptive(lookup)
    joblib.dump(tables, OUT / "masks.pkl", compress=3)

    def data(name):
        return base.examples(lookup, base.read(name), True, generator(tables))

    _, _, x, h, w = data("fit")
    cal = data("calibration")
    report = {}
    for name in ("catboost", "mlp"):
        if name == "catboost":
            model = CatBoostClassifier(
                loss_function="CrossEntropy",
                iterations=180,
                depth=6,
                random_seed=17,
                thread_count=4,
                learning_rate=0.09,
                verbose=False,
                allow_writing_files=False,
            )
            model.fit(x, h / w, sample_weight=w)
        else:
            model = Neural()
            model.fit(x, h, w)
        joblib.dump(model, OUT / (name + ".pkl"))
        truth, winners = base.predict(model, cal)
        policy = {
            str(n): base.choose(*subset(truth, winners, lookup, n), TARGET)
            for n in (False, True)
        }
        report[name] = dict(
            policy=policy, calibration=score(truth, winners, lookup, policy)
        )
    selected = max(report, key=lambda k: report[k]["calibration"]["all"]["coverage"])
    result = dict(selected=selected, target=TARGET, models=report)
    (OUT / "policy.json").write_text(json.dumps(result, indent=2))
    test = data("test")
    for name, item in report.items():
        model = joblib.load(OUT / (name + ".pkl"))
        item["test"] = score(*base.predict(model, test), lookup, item["policy"])
    (OUT / "results.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    from .hybrid_v08 import run

    run()
