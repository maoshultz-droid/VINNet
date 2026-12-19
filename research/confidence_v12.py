"""Field reliability by available historical support."""

import json
from collections import Counter, defaultdict
from itertools import chain
import duckdb
from catboost import CatBoostClassifier
from .api_v11 import Decoder as Previous
from .technical_v11 import base, lookup, run as train_fields

OUT = base.ROOT.parent / "v12"
FIELDS = ("make", "model", "body", "fuel", "cc", "manufacture_year")


def support():
    counts = Counter()
    for f, c, a, b, n in chain(base.read("train"), base.read("fit")):
        counts[f, c] += n
    return counts


def bucket(n):
    return "new" if not n else "rare" if n < 20 else "common" if n < 200 else "frequent"


class Raw(Previous):
    load_legacy_year = True

    def __init__(self):
        super().__init__()
        self.counts = support()
        if not self.load_legacy_year:
            return
        field = "manufacture_year"
        policy = json.loads((OUT / "tech_policy.json").read_text())
        with duckdb.connect() as db:
            self.technical[field] = (
                lookup(db, field, OUT),
                CatBoostClassifier().load_model(str(OUT / (field + ".cbm"))),
                policy[field]["cutoff"],
            )


def observe(stats, key, field, correct, n):
    for group in (key, "all"):
        stats[field][group].update(correct=n * int(correct), n=n)


def evaluate(decoder, split):
    stats = {field: defaultdict(Counter) for field in FIELDS}
    results = {}
    for f, c, a, b, n in base.read(split):
        key = f, c
        if key not in results:
            results[key] = decoder.decode(f + "0" + c)
        r = results[key]
        group = bucket(decoder.counts[key])
        if a and r["make"]:
            observe(stats, group, "make", r["make"] == a, n)
        if a and b and r["model"]:
            observe(stats, group, "model", (r["make"], r["model"]) == (a, b), n)
    period = 2 if split == "calibration" else 4
    with duckdb.connect() as db:
        rows = db.execute(
            f"""SELECT family,p10,body,fuel,cc,manufacture_year,n FROM '{OUT}/fields.parquet' WHERE period={period}"""
        ).fetchall()
    for f, c, *values, n in rows:
        r = results[f, c]
        group = bucket(decoder.counts[f, c])
        for field, v in zip(FIELDS[2:], values):
            if v is not None and r[field] is not None:
                observe(stats, group, field, v == r[field], n)
    return stats


def estimate(groups, group):
    item = groups.get(group, {})
    if item.get("n", 0) < 200:
        item = groups["all"]
    return round(item["correct"] / item["n"], 5)


def run():
    decoder = Raw()
    cal = evaluate(decoder, "calibration")
    (OUT / "confidence.json").write_text(json.dumps(cal, indent=2))
    test = evaluate(decoder, "test")
    report = {}
    for field, groups in test.items():
        error = sum(
            abs(estimate(cal[field], k) * v["n"] - v["correct"])
            for k, v in groups.items()
            if k != "all"
        )
        report[field] = dict(
            groups["all"], weighted_absolute_gap=error / groups["all"]["n"]
        )
    (OUT / "replay.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    import sys

    if "--train" in sys.argv:
        train_fields(OUT, ("manufacture_year",))
    run()
