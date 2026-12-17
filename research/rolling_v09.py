"""Temporal refresh of UA pair evidence, retaining exact registration targets."""

from collections import Counter
from itertools import chain
from functools import lru_cache
import json
import re
import unicodedata
import joblib
import numpy as np
from catboost import CatBoostClassifier
from . import hybrid_v08 as prev
from .hybrid_v08 import base

OUT = prev.OUT.parent / "v09"


@lru_cache(maxsize=100000)
def normalized(label):
    # Keep all grade, engine and numeric tokens. Only fold separators.
    return tuple(
        re.sub(r"[ .-]+", "", unicodedata.normalize("NFKC", s).upper()) for s in label
    )


def features(tables):
    generate = prev.generator(tables)

    def options(lookup, f, c, use_year):
        groups = [lookup.get(key) for key in base.masks(f, c, True) if len(key) > 3]
        for label, x in generate(lookup, f, c, use_year):
            for g in groups:
                x.append(
                    sum(
                        n
                        for other, n in g[2].items()
                        if normalized(other) == normalized(label)
                    )
                    / g[0]
                    if g
                    else 0
                )
            yield label, x

    return options


def audit(truth, winners, lookup, policy):
    counts = Counter()
    for key, labels in truth.items():
        for label, n in labels.items():
            if None in label:
                reason = "missing"
            elif key not in winners:
                reason = "no_candidate"
            else:
                score, pred = winners[key]
                if score < policy[str(key[0] not in lookup)]:
                    reason = "below_threshold"
                elif pred == label:
                    reason = "correct"
                elif normalized(pred) == normalized(label):
                    reason = "format"
                elif pred[0] == label[0]:
                    reason = "model"
                else:
                    reason = "make"
            counts[reason] += n
    return counts


def run():
    OUT.mkdir(exist_ok=True)
    original = base.index(base.read("train"))
    tables = joblib.load(prev.OUT / "masks.pkl")
    previous = json.loads((prev.OUT / "policy.json").read_text())["models"]["catboost"][
        "policy"
    ]

    def baseline(split):
        examples = base.examples(
            original, base.read(split), True, prev.generator(tables)
        )
        return audit(
            *base.predict(joblib.load(prev.OUT / "catboost.pkl"), examples),
            original,
            previous,
        )

    report = {"v08_calibration": baseline("calibration"), "models": {}}
    _, _, x, h, w = base.examples(original, base.read("fit"), True, features(tables))
    refreshed = base.index(chain(base.read("train"), base.read("fit")))
    updated = prev.adaptive(refreshed)
    joblib.dump(updated, OUT / "masks.pkl", compress=3)

    def data(split):
        return base.examples(refreshed, base.read(split), True, features(updated))

    cal = data("calibration")
    for name in ("catboost", "mlp"):
        if name == "catboost":
            model = CatBoostClassifier(
                loss_function="CrossEntropy",
                iterations=240,
                depth=6,
                random_seed=17,
                thread_count=4,
                learning_rate=0.07,
                verbose=False,
                allow_writing_files=False,
            )
            model.fit(x, h / w, sample_weight=w)
        else:
            model = prev.Neural()
            model.fit(x, h, w, epochs=180)
            report["epochs"] = int(model.net.n_iter_)
        joblib.dump(model, OUT / (name + ".pkl"))
        t, p = base.predict(model, cal)
        policy = {
            str(n): base.choose(*prev.subset(t, p, original, n), 0.98 if n else 0.975)
            for n in (False, True)
        }
        report["models"][name] = dict(
            policy=policy, calibration=prev.score(t, p, original, policy)
        )
    report["selected"] = max(
        report["models"],
        key=lambda k: report["models"][k]["calibration"]["all"]["coverage"],
    )
    (OUT / "policy.json").write_text(json.dumps(report, indent=2))
    test = data("test")
    report["v08_test"] = baseline("test")
    for name, item in report["models"].items():
        t, p = base.predict(joblib.load(OUT / (name + ".pkl")), test)
        item["test"] = prev.score(t, p, original, item["policy"])
        item["audit"] = audit(t, p, original, item["policy"])
        unseen = prev.subset(t, p, refreshed, True)
        item["still_unseen"] = base.metrics(
            unseen[0],
            {k: v for k, v in unseen[1].items() if v[0] >= item["policy"]["True"]},
            0,
        )
    (OUT / "results.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
