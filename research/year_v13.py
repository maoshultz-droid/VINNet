"""UA manufacture year ranker with region and cyclic model-year evidence."""

import json
from collections import Counter, defaultdict
import duckdb
from catboost import CatBoostClassifier
from .technical_v11 import base, rows
from .years import cycles, us_year

OUT = base.ROOT.parent / "v13"
DATA = OUT.parent / "v12"


def keys(f, c):
    yield f[:3], c
    yield f[:3], c, f[6].isdigit()
    for i in range(3, 8):
        yield f[:i] + "*" + f[i + 1 :], c


def index(records):
    lookup = base.index(records)
    extra = defaultdict(Counter)
    for f, c, a, b, n in records:
        for k in keys(f, c):
            extra[k][a, b] += n
    lookup.update({k: (v.total(), v.most_common(1)[0][0], v) for k, v in extra.items()})
    return lookup


def generate(lookup, f, c, use_year):
    extra = [lookup.get(k) for k in keys(f, c)]
    options = cycles(c)
    us = us_year(f + "0" + c)
    for label, x in base.candidates(lookup, f, c, True, extra):
        y = label[0]
        yield label, x + [
            int(f[0] in region)
            for region in ("12345", "ABCDEFGH", "JKLMNPR", "STUVWXYZ", "67890")
        ] + [
            int(f[6].isdigit()),
            int(y == us),
            int(y in options),
            int(y + 1 in options),
            int(y - 1 in options),
        ]


def records(db, i):
    return rows(db, "manufacture_year", i, DATA)


def run():
    OUT.mkdir(exist_ok=True)
    with duckdb.connect() as db:
        train, fit = records(db, 0), records(db, 1)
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
        model.save_model(str(OUT / "year.cbm"))
        table = index(train + fit)
        t, p = base.predict(model, base.examples(table, records(db, 2), True, generate))
        cutoff = base.choose(t, p, 0.985)
        report = dict(cutoff=cutoff, calibration=base.metrics(t, p, cutoff))
        (OUT / "policy.json").write_text(json.dumps(report))
        t, p = base.predict(model, base.examples(table, records(db, 4), True, generate))
        report["test"] = base.metrics(t, p, cutoff)
        (OUT / "year.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
