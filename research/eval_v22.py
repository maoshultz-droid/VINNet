"""Rescore both versions using the same family definitions."""

from collections import Counter, defaultdict
import json
from . import eval_v21 as ev
from .family_v22 import OUT, RULES, family, project, prev


def compare(result, rows, exact, truth, enriched):
    policy = json.loads((prev.OUT / "policy.json").read_text())
    path = prev.OUT / "family.cbm"
    if prev.base.sha(path) != policy["model"]:
        raise ValueError("Stale 2.1 model")
    model = prev.CatBoostClassifier().load_model(str(path))
    _, votes = prev.base.predict(
        model, prev.base.examples(ev.lookup(), prev.project(rows), True, prev.generate)
    )
    prior = ev.combine(
        {k: (s, prev.family(*pair)) for k, (s, pair) in exact.items()},
        votes,
        policy["extra"],
    )
    prior = {k: (s, family(*pair)) for k, (s, pair) in prior.items()}
    result["test"]["prior_rescored"] = prev.base.metrics(truth, prior, 0)
    for make, metrics in result["groups"].items():
        if make == "unseen":
            continue
        subset = ev.grouped(project(r for r in rows if r[2] == make))
        metrics["prior_rescored"] = prev.base.metrics(
            subset, {k: v for k, v in prior.items() if k in subset}, 0
        )
    audit = Counter()
    for k, labels in truth.items():
        for (a, b), n in labels.items():
            if a == "MERCEDES-BENZ" and k not in enriched:
                audit["unanswered"] += n
                if b and b[0].isdigit():
                    audit["numeric_start"] += n
                if len(labels) > 1:
                    audit["multiple_labels"] += n
    result["mercedes"] = audit
    cat = json.loads((OUT / "catalog.json").read_text())
    buckets = defaultdict(set)
    for a, b, m, n in cat:
        if family(a, m) != (a, m) or family(*prev.family(a, b)) != (a, m):
            raise ValueError("Inconsistent projection")
        buckets[a, m].add(b)
    result["merged_groups"] = sum(len(v) > 1 for v in buckets.values())
    result["changed_vs_previous"] = sum(
        n for a, b, m, n in cat if prev.family(a, b)[1] != m
    )


if __name__ == "__main__":
    ev.run(OUT, project, family, sorted(set(ev.FOCUS) | set(RULES)), compare)
