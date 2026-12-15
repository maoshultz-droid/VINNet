import duckdb
from research.cohorts import PERIOD, KIND, VALID
from research.learning import estimate, score


def test_windows_and_class():
    db = duckdb.connect()
    assert (
        db.sql(f"""SELECT {PERIOD} FROM
        (SELECT unnest([DATE '2024-12-31', DATE '2025-03-01', DATE '2025-08-01',
                        DATE '2026-01-31',DATE '2026-02-01', DATE '2026-06-01']) AS day)""").fetchall()
        == [
            (x,)
            for x in ["train", "tune", "calibration", "prior", "test", "prior_june"]
        ]
    )
    for kg, expected in [
        (3500, "light_proxy"),
        (3501, "other_truck"),
        (0, "other_truck"),
    ]:
        assert (
            db.sql(
                f"SELECT {KIND} FROM (SELECT 'ВАНТАЖНИЙ' AS kind,{kg} AS kg)"
            ).fetchall()[0][0]
            == expected
        )
    assert not db.sql(f"SELECT {VALID} FROM (SELECT repeat('A',17) AS v)").fetchall()[
        0
    ][0]


def test_nested_and_missing_truth():
    db = duckdb.connect()
    db.execute("""CREATE TABLE training AS SELECT i AS rank,'AAA00000' AS family,
        'a' AS make,if(i=6,'y','x') AS model FROM range(1,7) s(i)""")
    db.execute("""CREATE TABLE testing AS SELECT * FROM (VALUES
        ('AAA00000','car','a','x',true),('AAA00000','car','a',NULL,true),
        ('AAA11111','car','a','z',false)) t(family,segment,make,model,seen)""")
    estimate(db, 4)
    assert score(db)[0]["answers"] == 0
    estimate(db, 5)
    row = score(db)[0]
    assert (
        row["n"],
        row["labeled"],
        row["answers"],
        row["evaluated_answers"],
        row["correct"],
        row["make_answers"],
    ) == (3, 2, 2, 1, 1, 3)
    estimate(db, 6)
    assert score(db)[0]["answers"] == 0


def test_threshold_respects_reference():
    from research.threshold import choose

    ref = dict(correct=97, evaluated_answers=100)
    grid = {
        95: dict(correct=96, evaluated_answers=100, answers=100),
        98: dict(correct=50, evaluated_answers=50, answers=50),
        99: dict(correct=40, evaluated_answers=40, answers=40),
    }
    assert choose(ref, grid) == 98
    assert choose(ref, {95: grid[95]}) is None
