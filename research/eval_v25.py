"""Compare unchanged service outputs and calibrated technical experiments."""

from collections import Counter, defaultdict
import json
from . import specialists_v25 as sp
from .technical_v24 import guarded_cc


def load(field, config):
    models = {}
    for ident, digest in config["files"].items():
        path = sp.OUT / f"{field}_{ident}.cbm"
        if sp.sha(path) != digest:
            raise ValueError("Changed model")
        models[int(ident)] = sp.CatBoostClassifier().load_model(str(path))
    return models


def score(truth, answers):
    total = known = answered = evaluable = correct = 0
    for key, counts in truth.items():
        total += counts.total()
        available = counts.total() - counts[None]
        known += available
        label = answers.get(key)
        if label is not None:
            answered += counts.total()
            evaluable += available
            correct += counts[label]
    return dict(
        total=total,
        known=known,
        answers=answered,
        evaluable=evaluable,
        correct=correct,
        coverage=answered / total,
        precision=correct / evaluable if evaluable else None,
    )


def compatibility(db, outputs):
    result = {}
    for name, fields in outputs.items():
        c = Counter()
        for f, p, fuel, cc, n in db.execute(
            "select family,p10,fuel,cc,count(*) from v where period=4 group by all"
        ).fetchall():
            key = f, p
            predicted = fields["fuel"].get(key)
            volume = fields["cc"].get(key)
            if volume is not None and guarded_cc(predicted, volume) is None:
                c["suppressed"] += n
                c["lost_correct"] += n * (cc == volume)
                c["known_ev_removed"] += n * (fuel == "ЕЛЕКТРО")
            if fuel == "ЕЛЕКТРО" and guarded_cc(predicted, volume) is not None:
                c["ev_remaining"] += n
        result[name] = c
    return result


def run():
    policy = json.loads((sp.OUT / "policy.json").read_text())
    if sp.sha(sp.DATA / "vehicles.parquet") != policy["inputs"]:
        raise ValueError("Changed projection")
    report = dict(fields={}, makes={}, targets=sp.TARGET)
    outputs = {k: {} for k in ("existing", "pooled", "specialist")}
    with sp.connect() as db:
        makes, routes = sp.router(db)
        if makes != policy["makes"]:
            raise ValueError("Changed router")
        for field in sp.FIELDS:
            config = policy["fields"][field]
            models = load(field, config)
            initial = sp.rows(db, field, 0) + sp.rows(db, field, 1)
            _, a, b = sp.predict(
                models,
                sp.matrix(sp.yr.index(initial), sp.rows(db, field, 4), field, routes),
            )
            existing = {
                (f, c): value
                for f, c, value in db.execute(
                    f"select family,p10,{field} from '{sp.DATA}/pred.parquet'"
                ).fetchall()
            }
            outputs["existing"][field] = existing
            for tag, pred in [("pooled", a), ("specialist", b)]:
                outputs[tag][field] = {
                    k: label[0]
                    for k, (s, label) in pred.items()
                    if s >= config[tag]["cutoff"]
                }
            truth = defaultdict(Counter)
            groups = {m: defaultdict(Counter) for m in makes}
            for f, c, m, value, n in db.execute(
                f"select family,p10,make,{field},count(*) from v where period=4 group by all"
            ).fetchall():
                truth[f, c][value] += n
                if m in groups:
                    groups[m][f, c][value] += n
            if set(truth) != set(existing):
                raise ValueError("Incomplete baseline")
            report["fields"][field] = {
                tag: score(truth, d[field]) for tag, d in outputs.items()
            }
            for m, g in groups.items():
                report["makes"].setdefault(m, {})[field] = {
                    tag: score(g, d[field]) for tag, d in outputs.items()
                }
            print(field, report["fields"][field], flush=True)
        # Exploratory combination selected after looking at the development benchmark.
        mixed = dict(
            body=outputs["pooled"]["body"],
            fuel=outputs["pooled"]["fuel"],
            cc=outputs["specialist"]["cc"],
            manufacture_year=outputs["existing"]["manufacture_year"],
        )
        outputs["mixed"] = mixed
        report["compatibility"] = compatibility(db, outputs)
        guarded = {
            k: guarded_cc(mixed["fuel"].get(k), value)
            for k, value in mixed["cc"].items()
        }
        cc_truth = defaultdict(Counter)
        for f, c, value, _, n in sp.rows(db, "cc", 4):
            cc_truth[f, c][value] += n
        report["mixed_guarded_cc"] = score(cc_truth, guarded)
    (sp.OUT / "results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    run()
