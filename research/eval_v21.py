"""Compare exact, projected and augmented predictions on identical cohorts."""

from collections import Counter, defaultdict
import json
from .eval_v20 import baseline, Decoder
from .family_v21 import OUT, base, generate, index, project, family, CatBoostClassifier
from .rank_v20 import FOCUS


def lookup(project=project):
    return index(project(base.read("train")) + project(base.read("fit")))


def grouped(rows):
    truth = defaultdict(Counter)
    for f, c, a, b, n in rows:
        truth[f, c][a, b] += n
    return truth


def combine(mapped, winners, cutoff):
    return {k: v for k, v in winners.items() if v[0] >= cutoff} | mapped


def run(OUT=OUT,project=project,family=family,focus=FOCUS,compare=None):
    model = CatBoostClassifier().load_model(str(OUT / "family.cbm"))
    old = Decoder()
    table = lookup(project)
    catalog = json.loads((OUT / "catalog.json").read_text())
    result = dict(
        labels=len(catalog),
        families=len({(a, m) for a, b, m, n in catalog}),
        changed=sum(n for a, b, m, n in catalog if b != m),
    )
    for split in ("calibration", "test"):
        rows = list(base.read(split))
        exact = baseline(old, rows)
        mapped = {k: (s, family(*pair)) for k, (s, pair) in exact.items()}
        truth, w = base.predict(
            model, base.examples(table, project(rows), True, generate)
        )
        extra = {k: v for k, v in w.items() if k not in exact}
        if split == "calibration":
            policy = dict(
                extra=base.choose(truth, extra, 0.97),
                standalone=base.choose(truth, w, 0.977),
                model=base.sha(OUT / "family.cbm"),
            )
            (OUT / "policy.json").write_text(json.dumps(policy, indent=2))
            result["policy"] = policy
        enriched = combine(mapped, w, policy["extra"])
        result[split] = dict(
            exact=base.metrics(grouped(rows), exact, 0),
            mapped=base.metrics(truth, mapped, 0),
            standalone=base.metrics(truth, w, policy["standalone"]),
            augmented=base.metrics(truth, enriched, 0),
            added=base.metrics(truth, extra, policy["extra"]),
        )
        print(split, result[split], flush=True)
        if split == "test":
            result["groups"] = {}
            for make in (*focus, "unseen"):
                subset = [
                    r
                    for r in rows
                    if (r[0] not in old.lookup if make == "unseen" else r[2] == make)
                ]
                t = grouped(project(subset))
                result["groups"][make] = {
                    tag: base.metrics(
                        grouped(subset) if tag == "exact" else t,
                        {k: v for k, v in p.items() if k in t},
                        0,
                    )
                    for tag, p in [
                        ("exact", exact),
                        ("mapped", mapped),
                        ("augmented", enriched),
                    ]
                }
            if compare:
                compare(result,rows,exact,truth,enriched)
    (OUT / "results.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    run()
