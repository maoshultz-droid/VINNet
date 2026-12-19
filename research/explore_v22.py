"""Post-audit exploration of pooled precision targets. No serving changes."""

import json
from . import eval_v21 as ev
from .family_v22 import OUT, family, project, prev


def pooled(truth, mapped, extra, target):
    # Score 2 fixes all mapped answers ahead of every new candidate.
    fixed = {k: (2.0, v[1]) for k, v in mapped.items()}
    return prev.base.choose(truth, extra | fixed, target)


def run():
    old = ev.Decoder()
    table = ev.lookup(project)
    model = prev.CatBoostClassifier().load_model(str(OUT / "family.cbm"))
    result = {"model": prev.base.sha(OUT / "family.cbm")}
    for split in ("calibration", "test"):
        rows = list(prev.base.read(split))
        exact = ev.baseline(old, rows)
        mapped = {k: (s, family(*pair)) for k, (s, pair) in exact.items()}
        t, w = prev.base.predict(
            model, prev.base.examples(table, project(rows), True, prev.generate)
        )
        extra = {k: v for k, v in w.items() if k not in mapped}
        if split == "calibration":
            result["cutoffs"] = {
                str(q): pooled(t, mapped, extra, q) for q in (0.977, 0.975)
            }
            (OUT / "explore.json").write_text(json.dumps(result))
        result[split] = {
            q: dict(
                overall=prev.base.metrics(t, ev.combine(mapped, extra, c), 0),
                fallback=prev.base.metrics(t, extra, c),
            )
            for q, c in result["cutoffs"].items()
        }
    (OUT / "explore.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    run()
