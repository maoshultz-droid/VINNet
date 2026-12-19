"""UA technical ranking. Route by historical VIN evidence only."""

import json
from collections import Counter, defaultdict
import duckdb
import numpy as np
from catboost import CatBoostClassifier
from . import year_v13 as yr
from .technical_v24 import OUT as DATA, FIELDS, sha

OUT = DATA.parent / "v25"
TARGET = dict(body=0.978, fuel=0.98, cc=0.98, manufacture_year=0.985)


def connect():
    db = duckdb.connect(config={"threads": 2})
    db.execute(f"create view v as select * from '{DATA}/vehicles.parquet'")
    if db.execute("select count(*),count(distinct token) from v").fetchall() != [
        (5123915, 5123915)
    ]:
        raise ValueError("Unexpected cohort")
    return db


def router(db):
    makes = [
        r[0]
        for r in db.execute(
            "select make from v where period=1 group by make order by count(*) desc,make limit 12"
        ).fetchall()
    ]
    counts = defaultdict(Counter)
    for f, m, n in db.execute(
        "select family,make,count(*) from v where period=0 group by all order by all"
    ).fetchall():
        for k in (f, f[:3]):
            counts[k][m] += n
    routes = {}
    for k, c in counts.items():
        m, n = c.most_common(1)[0]
        routes[k] = makes.index(m) if m in makes and n >= 0.9 * c.total() else -1
    return makes, routes


def route(routes, f):
    return routes.get(f, routes.get(f[:3], -1))


def rows(db, field, p):
    if field not in FIELDS:
        raise ValueError(field)
    return db.execute(
        f"""select family,p10,{field},{field},count(*) from v where period=?
        and (? >=2 or {field} is not null) group by all order by all""",
        [p, p],
    ).fetchall()


def matrix(table, records, field, routes):
    generator = yr.generate if field == "manufacture_year" else yr.base.candidates
    truth, pairs, x, h, w = yr.base.examples(table, records, True, generator)
    ids = np.array([route(routes, k[0]) for k, label in pairs])
    return truth, pairs, x, h, w, ids


def train(x, h, w, mask, depth):
    model = CatBoostClassifier(
        loss_function="CrossEntropy",
        depth=depth,
        iterations=160 if depth == 6 else 90,
        learning_rate=0.09,
        random_seed=25,
        thread_count=2,
        verbose=False,
        allow_writing_files=False,
    )
    model.fit(x[mask], h[mask] / w[mask], sample_weight=w[mask])
    return model


def winners(pairs, scores):
    out = {}
    for (k, label), s in zip(pairs, scores):
        if k not in out or s > out[k][0]:
            out[k] = (float(s), label)
    return out


def predict(models, examples):
    truth, pairs, x, _, _, ids = examples
    scores = models[-1].predict_proba(x, thread_count=2)[:, 1]
    pooled = winners(pairs, scores)
    for i, model in models.items():
        mask = ids == i
        if i >= 0 and mask.any():
            scores[mask] = (
                scores[mask] + model.predict_proba(x[mask], thread_count=2)[:, 1]
            ) / 2
    return truth, pooled, winners(pairs, scores)


def fit():
    OUT.mkdir(exist_ok=True, mode=0o700)
    with connect() as db:
        makes, routes = router(db)
        policy = dict(makes=makes, fields={}, inputs=sha(DATA / "vehicles.parquet"))
        for field in FIELDS:
            print("fit", field, flush=True)
            initial = rows(db, field, 0)
            learn = rows(db, field, 1)
            _, _, x, h, w, ids = matrix(yr.index(initial), learn, field, routes)
            models = {-1: train(x, h, w, ids >= -1, 6)}
            for i in range(len(makes)):
                mask = ids == i
                if mask.sum() >= 200 and np.ptp(h[mask] / w[mask]) > 0:
                    models[i] = train(x, h, w, mask, 4)
            files = {}
            for i, model in models.items():
                path = OUT / f"{field}_{i}.cbm"
                model.save_model(str(path))
                files[str(i)] = sha(path)
            t, a, b = predict(
                models,
                matrix(yr.index(initial + learn), rows(db, field, 2), field, routes),
            )
            settings = {}
            for tag, p in [("pooled", a), ("specialist", b)]:
                c = yr.base.choose(t, p, TARGET[field])
                settings[tag] = dict(cutoff=c, calibration=yr.base.metrics(t, p, c))
            policy["fields"][field] = dict(files=files, **settings)
            print(field, len(files), settings, flush=True)
        (OUT / "policy.json").write_text(
            json.dumps(policy, ensure_ascii=False, indent=2) + "\n"
        )


if __name__ == "__main__":
    fit()
