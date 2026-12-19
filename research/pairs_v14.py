"""Evaluate descriptor masks conditioned on VIN position ten."""

from .year_v13 import base, index, keys
from catboost import CatBoostClassifier
import json

OUT = base.ROOT.parent / "v14"


def generate(lookup, f, c, use_year):
    yield from base.candidates(
        lookup, f, c, use_year, [lookup.get(k) for k in keys(f, c)]
    )


def run():
    OUT.mkdir(exist_ok=True)
    train = list(base.read("train"))
    fit = list(base.read("fit"))
    _, _, x, h, w = base.examples(index(train), fit, True, generate)
    model = CatBoostClassifier(
        loss_function="CrossEntropy",
        iterations=240,
        depth=6,
        random_seed=17,
        thread_count=4,
        learning_rate=0.08,
        verbose=False,
        allow_writing_files=False,
    )
    model.fit(x, h / w, sample_weight=w)
    model.save_model(str(OUT / "pair.cbm"))
    table = index(train + fit)
    t, p = base.predict(
        model, base.examples(table, base.read("calibration"), True, generate)
    )
    cutoff = base.choose(t, p, 0.976)
    report = dict(cutoff=cutoff, calibration=base.metrics(t, p, cutoff))
    (OUT / "policy.json").write_text(json.dumps(report))
    t, p = base.predict(model, base.examples(table, base.read("test"), True, generate))
    report["test"] = base.metrics(t, p, cutoff)
    (OUT / "pair.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
