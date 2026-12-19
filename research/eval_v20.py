"""Freeze calibration cutoffs before replaying the repeated UA benchmark."""

import json
from collections import Counter, defaultdict
from catboost import CatBoostClassifier
from .rank_v20 import OUT, FOCUS, base, index, generate, normalized
from .decode_v09 import Decoder


def baseline(old, rows):
    out = {}
    for novel, d in [(False, old), (True, old.refresh)]:
        subset = [r for r in rows if (r[0] not in old.lookup) == novel]
        _, w = base.predict(d.model, base.examples(d.lookup, subset, True, d.generate))
        out.update({k: v for k, v in w.items() if v[0] >= d.threshold[str(novel)]})
    return out


def diagnostics(t, original, new, options, old):
    groups = defaultdict(Counter)
    confusion = Counter()
    for k, counts in t.items():
        d = old if k[0] in old.lookup else old.refresh
        prior = {label for label, _ in d.generate(d.lookup, *k, True)}
        for pair, n in counts.items():
            for make in ("all", pair[0]):
                if make not in (*FOCUS, "all"):
                    continue
                g = groups[make]
                g["vehicles"] += n
                known = None not in pair
                if known:
                    g["known"] += n
                    g["before_candidates"] += n * (pair in prior)
                    g["after_candidates"] += n * (pair in options[k])
                for tag, w in [("old", original), ("new", new)]:
                    if k in w:
                        g[tag + "_answers"] += n
                        g[tag + "_evaluable"] += n * known
                        g[tag + "_correct"] += n * (pair == w[k][1])
            if (
                pair[0] == "BMW"
                and None not in pair
                and k in original
                and original[k][1] != pair
            ):
                prediction = original[k][1]
                confusion[pair[1], prediction[1]] += n
                g = groups["BMW"]
                g["format_only"] += n * (normalized(pair) == normalized(prediction))
                g["also_correct_for_other_vehicles_at_key"] += n * (
                    counts[prediction] > 0
                )
                g["corrected"] += n * (k in new and new[k][1] == pair)
                g["abstained"] += n * (k not in new)
    return dict(
        groups=groups,
        bmw_confusions=[[a, b, n] for (a, b), n in confusion.most_common(10) if n >= 5],
    )


def run():
    model = CatBoostClassifier().load_model(str(OUT / "rank.cbm"))
    old = Decoder()
    lookup = index(list(base.read("train")) + list(base.read("fit")))
    report = {"model_sha256": base.sha(OUT / "rank.cbm")}
    for split in ("calibration", "test"):
        rows = list(base.read(split))
        prior = baseline(old, rows)
        examples = base.examples(lookup, rows, True, generate)
        truth, w = base.predict(model, examples)
        extra = {k: v for k, v in w.items() if k not in prior}
        if split == "calibration":
            policy = dict(
                primary=base.choose(truth, w, 0.977),
                wide=base.choose(truth, w, 0.97),
                extra=base.choose(truth, extra, 0.97),
            )
            report["policy"] = policy
            (OUT / "policy.json").write_text(json.dumps(report, indent=2))
        new = {k: v for k, v in w.items() if v[0] >= policy["primary"]}
        supplement = prior | {k: v for k, v in extra.items() if v[0] >= policy["extra"]}
        report[split] = dict(
            old=base.metrics(truth, prior, 0),
            primary=base.metrics(truth, new, 0),
            wide=base.metrics(truth, w, policy["wide"]),
            supplement=base.metrics(truth, supplement, 0),
        )
        print(split, report[split], flush=True)
        if split == "test":
            options = defaultdict(set)
            for k, label in examples[1]:
                options[k].add(label)
            report.update(diagnostics(truth, prior, new, options, old))
            novel = {k: v for k, v in truth.items() if k[0] not in old.lookup}
            report["novel"] = {
                tag: base.metrics(
                    novel, {k: v for k, v in pred.items() if k in novel}, 0
                )
                for tag, pred in [("old", prior), ("primary", new)]
            }
        del examples
    (OUT / "results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    run()
