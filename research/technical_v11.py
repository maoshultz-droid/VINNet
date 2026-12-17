"""Rank UA fuel and displacement candidates with descriptor evidence."""

import json
from itertools import chain
import duckdb
from catboost import CatBoostClassifier
from .fields_v08 import project, base

OUT = base.ROOT.parent / "v11"


def rows(db, field, period, output=OUT):
    if field not in ("cc", "fuel", "manufacture_year"):
        raise ValueError(field)
    return db.execute(
        f"""SELECT family,p10,{field},{field},sum(n)::BIGINT FROM '{output}/fields.parquet'
        WHERE period={period} AND ({period}>=2 OR {field} IS NOT NULL) GROUP BY ALL ORDER BY ALL"""
    ).fetchall()


def lookup(db, field, output=OUT):
    return base.index(chain(rows(db, field, 0, output), rows(db, field, 1, output)))


def run(output=OUT, fields=("fuel", "cc")):
    output.mkdir(exist_ok=True)
    report = {}
    with duckdb.connect(config={"threads": 4, "memory_limit": "16GB"}) as db:
        project(db, output, True)
        for field in fields:
            initial = base.index(rows(db, field, 0, output))
            _, _, x, h, w = base.examples(initial, rows(db, field, 1, output), True)
            model = CatBoostClassifier(
                loss_function="CrossEntropy",
                iterations=180,
                depth=6,
                random_seed=17,
                thread_count=4,
                learning_rate=0.09,
                verbose=False,
                allow_writing_files=False,
            )
            model.fit(x, h / w, sample_weight=w)
            model.save_model(str(output / (field + ".cbm")))
            table = lookup(db, field, output)
            t, p = base.predict(
                model, base.examples(table, rows(db, field, 2, output), True)
            )
            threshold = base.choose(t, p, 0.98)
            report[field] = dict(
                cutoff=threshold, calibration=base.metrics(t, p, threshold)
            )
        (output / "tech_policy.json").write_text(json.dumps(report, indent=2))
        for field, item in report.items():
            model = CatBoostClassifier().load_model(str(output / (field + ".cbm")))
            t, p = base.predict(
                model,
                base.examples(
                    lookup(db, field, output), rows(db, field, 4, output), True
                ),
            )
            item["test"] = base.metrics(t, p, item["cutoff"])
    (output / "technical.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
