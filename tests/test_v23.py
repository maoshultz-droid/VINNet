import duckdb
from research.cohort_v23 import screen
from research.eval_v23 import metrics, score, new


def test_screen():
    with duckdb.connect() as db:
        db.execute("CREATE TABLE prior(token INTEGER)")
        db.execute("INSERT INTO prior VALUES (1)")
        db.execute(
            "CREATE TABLE future(token INTEGER,family VARCHAR,p10 VARCHAR,segment VARCHAR,a VARCHAR,b VARCHAR,fuel VARCHAR)"
        )
        db.execute("""INSERT INTO future VALUES
        (1,'F','1','car','M','A',''),
        (2,'F','1','car','M','A',''),
        (2,'F','1','light_proxy','M','A',''),
        (3,'F','1','car','M','A',''),
        (3,'F','1','car','M','B','')""")
        assert screen(db) == dict(
            screened=5, unique_vehicles=3, fresh=2, eligible=1, overlap=0
        )
        assert db.execute("SELECT token,model FROM vehicles").fetchall() == [(3, None)]


def test_weighting():
    rows = [
        ("a", "1", "BMW", "X3 M40I", "car", False, 3),
        ("a", "1", "BMW", None, "car", False, 2),
        ("b", "1", "BMW", "X3", "car", False, 5),
    ]
    w = {("a", "1"): (1, ("BMW", "X3"))}
    m = metrics(score(rows, w, new.family))
    assert m["coverage"] == 0.5 and m["precision"] == 1 and m["correct_fraction"] == 0.3
    assert metrics(score(rows, {}, new.family))["precision"] is None
