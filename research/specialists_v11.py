"""Manufacturer-specific candidate rankers, gated by the v1.0 make."""

from collections import defaultdict, Counter
from itertools import combinations
import json
import joblib
from catboost import CatBoostClassifier
from .technical_v11 import OUT, base
from .decode_v10 import Decoder, combine, predict, collapse


def masks(f):
    for i, j in combinations(range(3, 8), 2):
        yield f[:i] + "*" + f[i + 1 : j] + "*" + f[j + 1 :]


def index(rows):
    lookup = base.index(rows)
    extra = defaultdict(Counter)
    for f, c, a, b, n in rows:
        for key in masks(f):
            extra[key][a, b] += n
    for k, v in extra.items():
        lookup[k] = (v.total(), v.most_common(1)[0][0], v)
    return lookup


def generate(lookup, f, c, use_year):
    yield from base.candidates(
        lookup, f, c, use_year, [lookup.get(k) for k in masks(f)]
    )


def fit():
    train = defaultdict(list)
    counts = Counter()
    for row in base.read("train"):
        train[row[2]].append(row)
        counts[row[2]] += row[-1]
    fitrows = defaultdict(list)
    for row in base.read("fit"):
        fitrows[row[2]].append(row)
    models = {}
    for make, _ in counts.most_common(20):
        _, _, x, h, w = base.examples(index(train[make]), fitrows[make], True, generate)
        if not len(w) or len(set(h / w)) < 2:
            continue
        model = CatBoostClassifier(
            loss_function="CrossEntropy",
            iterations=100,
            depth=4,
            learning_rate=0.08,
            random_seed=17,
            thread_count=2,
            verbose=False,
            allow_writing_files=False,
        )
        model.fit(x, h / w, sample_weight=w)
        models[make] = (index(train[make] + fitrows[make]), model)
    joblib.dump(models, OUT / "specialists.pkl", compress=3)
    return models


def replay(decoder, models, split):
    truth = collapse(base.read(split), False)
    neural = {name: predict(net, truth) for name, net in decoder.nets.items()}
    prior = {}
    pending = defaultdict(list)
    for k in truth:
        f, c = k
        result = super(Decoder, decoder).decode(f + "0" + c)
        old = (result["make"], result["model"]) if result["model"] else None
        a, b = combine(
            old, neural["make"].get(k), neural["pair"].get(k), decoder.policy
        )
        if b:
            prior[k] = (1, (a, b))
        elif a in models:
            pending[a].append((f, c, None, None, 1))
    winners = {}
    for a, rows in pending.items():
        lookup, model = models[a]
        examples = base.examples(lookup, rows, True, generate)
        if examples[1]:
            winners.update(base.predict(model, examples)[1])
    return truth, prior, winners


def run():
    OUT.mkdir(exist_ok=True)
    models = fit()
    decoder = Decoder()
    report = dict(count=len(models))
    for split in ("calibration", "test"):
        truth, prior, winners = replay(decoder, models, split)
        if split == "calibration":
            cutoff = base.choose(truth, winners, 0.975)
            report["cutoff"] = cutoff
            (OUT / "specialist_policy.json").write_text(json.dumps(report))
        added = {k: v for k, v in winners.items() if v[0] >= cutoff}
        report[split] = dict(
            previous=base.metrics(truth, prior, 0),
            added=base.metrics(truth, added, 0),
            combined=base.metrics(truth, prior | added, 0),
        )
    (OUT / "pairs.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
