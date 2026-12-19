"""Pick an agreement threshold on 2025 tuning rows only, then evaluate once."""

import json
from .learning import OUT, REPORT, baseline, connect, estimate, one, score


def choose(reference, candidates):
    valid = [
        k
        for k, x in candidates.items()
        if x["evaluated_answers"]
        and x["correct"] * reference["evaluated_answers"]
        >= reference["correct"] * x["evaluated_answers"]
    ]
    return max(valid, key=lambda k: (candidates[k]["answers"], -k), default=None)


def run():
    db = connect()
    db.execute(f"CREATE VIEW training AS SELECT * FROM '{OUT}/train.parquet'")
    db.execute(f"""CREATE VIEW earlier AS SELECT key FROM '{OUT.parent}/split.parquet'
                   WHERE "group"='train'""")
    db.execute(f"CREATE VIEW u AS SELECT * FROM '{OUT}/unique*.parquet'")
    overlap = one(
        db, "SELECT count(*) FROM u JOIN earlier USING(key) WHERE cohort='test'"
    )
    if overlap:
        raise ValueError("v0.1 leakage")
    db.execute("""CREATE TEMP TABLE testing AS SELECT family, segment,make,model,false AS seen
                  FROM u ANTI JOIN earlier USING(key) WHERE cohort='tune' AND NOT class_conflict""")
    baseline(db)
    reference = score(db)[0]
    reference.pop("seen_family")
    estimate(db, one(db, "SELECT count(*) FROM training"))
    db.execute("CREATE TEMP TABLE full_model AS SELECT * FROM variant")
    grid = {}
    for percent in range(95, 101):
        db.execute(
            f"CREATE OR REPLACE TEMP TABLE variant AS SELECT * FROM full_model WHERE agreement >= {percent}/100.0"
        )
        grid[percent] = score(db)[0]
        grid[percent].pop("seen_family")
    selected = choose(reference, grid)
    result = dict(overlap=overlap, reference=reference, grid=grid, selected=selected)
    if selected is not None:
        db.execute(
            f"CREATE OR REPLACE TEMP TABLE testing AS SELECT * FROM '{OUT}/test.parquet'"
        )
        db.execute(
            f"CREATE OR REPLACE TEMP TABLE variant AS SELECT * FROM full_model WHERE agreement >= {selected}/100.0"
        )
        result["test"] = score(db)
    (REPORT / "R10-threshold.json").write_text(json.dumps(result, indent=2) + "\n")
    print(selected, result.get("test", [None])[0])


if __name__ == "__main__":
    run()
