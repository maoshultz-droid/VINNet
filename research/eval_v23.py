"""One frozen temporal replay. Aggregate metrics only."""

import json
from collections import Counter, defaultdict
import numpy as np
from .cohort_v23 import cohort, DIR
from . import eval_v21 as ev, family_v21 as old, family_v22 as new


def predict(version, rows):
    path = version.OUT / "family.cbm"
    policy = json.loads((version.OUT / "policy.json").read_text())
    if old.base.sha(path) != policy["model"]:
        raise ValueError("Model mismatch")
    model = old.CatBoostClassifier().load_model(str(path))
    table = ev.lookup(version.project)
    _, w = old.base.predict(
        model, old.base.examples(table, version.project(rows), True, old.generate)
    )
    return policy, w


def metrics(c):
    total, answers, evaluable, correct, known = c
    return dict(
        total=total,
        answers=answers,
        evaluable=evaluable,
        correct=correct,
        known=known,
        coverage=answers / total,
        precision=correct / evaluable if evaluable else None,
        correct_fraction=correct / total,
    )


def score(rows, w, project):
    c = [0] * 5
    for f, p, a, b, _, _, n in rows:
        known = None not in (a, b)
        c[0] += n
        c[4] += n * known
        if (f, p) in w:
            c[1] += n
            c[2] += n * known
            c[3] += n * (known and w[f, p][1] == project(a, b))
    return c


def intervals(rows, w):
    groups = defaultdict(list)
    for row in rows:
        groups[row[0]].append(row)
    arr = np.array([score(g, w, new.family) for g in groups.values()])
    rng = np.random.default_rng(23)
    totals = np.array(
        [arr[rng.integers(len(arr), size=len(arr))].sum(axis=0) for _ in range(2000)]
    )
    return {
        tag: np.quantile(totals[:, i] / totals[:, j], [0.025, 0.975]).tolist()
        for tag, i, j in [("coverage", 1, 0), ("precision", 3, 2)]
    }


def run():
    counts, rows = cohort()
    flat = [(f, c, a, b, n) for f, c, a, b, _, _, n in rows]
    decoder = ev.Decoder()
    exact = ev.baseline(decoder, flat)
    mapped = {k: (s, new.family(*pair)) for k, (s, pair) in exact.items()}
    p21, w21 = predict(old, flat)
    p22, w22 = predict(new, flat)
    v21 = ev.combine(
        mapped,
        {k: (s, new.family(*pair)) for k, (s, pair) in w21.items()},
        p21["extra"],
    )
    primary = {k: v for k, v in w22.items() if v[0] >= p22["standalone"]}
    methods = dict(
        v18_exact=exact,
        v18_family=mapped,
        v21=v21,
        v22_default=ev.combine(mapped, w22, p22["extra"]),
        v22_standalone=primary,
    )
    for q, c in json.loads((new.OUT / "explore.json").read_text())["cutoffs"].items():
        methods["pooled_" + q] = ev.combine(mapped, w22, c)

    def compare(group):
        return {
            name: metrics(
                score(
                    group,
                    w,
                    (lambda a, b: (a, b)) if name == "v18_exact" else new.family,
                )
            )
            for name, w in methods.items()
        }

    by_make = defaultdict(list)
    strata = defaultdict(list)
    for row in rows:
        f, c, a, b, segment, electric, n = row
        by_make[a or "(unknown)"].append(row)
        strata[segment].append(row)
        strata["seen" if f in decoder.lookup else "unseen"].append(row)
        if electric:
            strata["electric"].append(row)
    sizes = {m: sum(r[-1] for r in g) for m, g in by_make.items()}
    strata["rare_under_100"] = [
        r for m, g in by_make.items() if sizes[m] < 100 for r in g
    ]
    report = dict(
        cohort=counts,
        overall=compare(rows),
        primary_cluster95=intervals(rows, primary),
        strata={m: compare(g) for m, g in strata.items() if g},
        makes={
            m: compare(by_make[m]) for m in sorted(sizes, key=sizes.get, reverse=True)
        },
    )
    (DIR / "results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    print(
        report["overall"]["v22_standalone"], report["primary_cluster95"], len(by_make)
    )


if __name__ == "__main__":
    run()
