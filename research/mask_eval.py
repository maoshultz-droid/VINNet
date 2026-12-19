"""Score full fixed R10 temporal and family strata, including unknown labels."""

import json
from .mask_runtime import infer, load_rules, bucket
from collections import Counter

from .mask_fit import ROOT, FIELDS, OUT, REPORT, connect


def score(rows, lookup, allowed=None):
    groups = {}
    for family, make, model, seen, n in rows:
        predictions = infer(lookup, family, allowed)
        for group in ["all", "seen" if seen else "unseen"]:
            fields = groups.setdefault(
                group,
                {
                    name: Counter(n=0, known=0, answers=0, evaluated=0, correct=0)
                    for name in (*FIELDS, "joint")
                },
            )
            for name, truth, pred in [
                ("make", (make,), predictions[:1]),
                ("model", (model,), predictions[1:]),
                ("joint", (make, model), predictions),
            ]:
                values = tuple(p[0][0] for p in pred)
                c = fields[name]
                c["n"] += n
                if None not in values:
                    c["answers"] += n
                    if any(p[1] not in ("", "45678") for p in pred):
                        c["adaptive_answers"] += n
                    c["min_support"] = min(
                        c.get("min_support", float("inf")), *(p[0][1] for p in pred)
                    )
                if None not in truth:
                    c["known"] += n
                    c["evaluated"] += n * (None not in values)
                    c["correct"] += n * (values == truth)
    for fields in groups.values():
        for c in fields.values():
            c["coverage"] = c["answers"] / c["n"]
            c["correct_fraction"] = c["correct"] / c["known"] if c["known"] else None
            c["precision"] = c["correct"] / c["evaluated"] if c["evaluated"] else None
    return groups


def buckets(rows, lookup, split=False):
    out = {k: {} for k in FIELDS}
    for family, make, model, seen, n in rows:
        predictions = infer(lookup, family)
        for i, truth in enumerate((make, model)):
            pred = predictions[i]
            label = pred[0][0]
            if truth is None or label is None:
                continue
            key = (("seen/" if seen else "novel/") if split else "") + bucket(pred)
            c = out[FIELDS[i]].setdefault(key, Counter(n=0, correct=0))
            c["n"] += n
            c["correct"] += n * (label == truth)
            if (
                make is not None
                and model is not None
                and predictions[0][0][0] is not None
            ):
                c["paired"] += n
                c["joint"] += n * ([p[0][0] for p in predictions] == [make, model])
    return out


def select(groups, target):
    # Keep entire reliability bins. Rank by paired empirical precision.
    candidates = [k for k, x in groups.items() if x.get("paired", 0) >= 100]
    selected = []
    n = correct = 0
    for k in sorted(
        candidates, key=lambda k: (-groups[k]["joint"] / groups[k]["paired"], k)
    ):
        n += groups[k]["paired"]
        correct += groups[k]["joint"]
        if correct / n < target:
            break
        selected.append(k)
    return selected


def run():
    db = connect()

    def window(name):
        return db.execute(f"""SELECT family,make,model,flag IS NOT NULL,count(*) FROM '{OUT}/unique*.parquet'
                            LEFT JOIN (SELECT DISTINCT family,1 AS flag FROM '{OUT}/train.parquet') USING(family)
                            WHERE cohort='{name}' AND NOT class_conflict GROUP BY ALL ORDER BY 1,2,3""").fetchall()

    tune = window("tune")
    lookup = load_rules(ROOT / "adaptive.db")
    target = score(tune, load_rules(ROOT / "r10.db"))["all"]["joint"]["precision"]
    validation = buckets(tune, lookup)["model"]
    allowed = select(validation, target)
    calibration = buckets(window("calibration"), lookup, True)
    families = db.execute(
        f"SELECT DISTINCT family FROM '{OUT}/train.parquet' ORDER BY 1"
    ).fetchall()
    (ROOT / "families.txt").write_text("".join(k + "\n" for (k,) in families))
    policy = dict(target=target, allowed=allowed, calibration=calibration)
    (ROOT / "policy.json").write_text(json.dumps(policy, sort_keys=True))
    (REPORT / "R12-policy.json").write_text(
        json.dumps(dict(**policy, tune=validation), indent=2) + "\n"
    )
    rows = db.execute(f"""SELECT family,make,model,seen,count(*) FROM '{OUT}/test.parquet'
                         GROUP BY ALL""").fetchall()
    result = {}
    for method in ["wmi", "exact", "r10", "adaptive"]:
        result[method] = score(rows, load_rules(ROOT / (method + ".db")))
    result["strict"] = score(rows, lookup, allowed)
    reference = json.loads((REPORT / "R10-curves.json").read_text())["4200463"][
        "scores"
    ][0]
    for k in ["n", "answers", "correct"]:
        if result["r10"]["all"]["joint"][k] != reference[k]:
            raise ValueError("baseline drift")
    (REPORT / "R12.json").write_text(json.dumps(result, indent=2) + "\n")
    print(
        target,
        len(allowed),
        result["strict"]["all"]["joint"],
        result["strict"]["unseen"]["joint"],
    )


if __name__ == "__main__":
    run()
