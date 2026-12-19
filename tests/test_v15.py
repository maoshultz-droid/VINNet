import pytest
from collections import Counter

pytest.importorskip("duckdb")
pytest.importorskip("openpyxl")
from research.merge_v15 import normalize, aggregate


def test_codes_preserve_grades():
    assert normalize("inspection", "TOYOT", "RAV4") == ("TOYOTA", "RAV-4")
    assert normalize("sales", "TOYOT", "RAV4")[0] == "TOYOT"
    assert normalize("ny", "VOLKS", "Golf Plus") != normalize("ny", "VOLKS", "Golf")
    assert normalize("dmv", "CHEVR", "") == ("CHEVROLET", None)


def test_vote_and_make_conflict():
    import duckdb

    with duckdb.connect() as db:
        db.execute("""CREATE TEMP TABLE evidence AS SELECT * FROM (VALUES
            ('F','A','X','M','X','M','XM','inspection','ny'),
            ('F','A','X','M','X','M','XM','ny','ny'),
            ('F','A','Y','','Y',NULL,'Y','dmv','dmv'))
            AS t(family,p10,a,b,make,model,label,src,origin)""")
        aggregate(db)
        assert db.execute("SELECT votes,pairs,makes FROM audit").fetchall() == [
            (1, 1, 2)
        ]


def test_truth_independent_features():
    pytest.importorskip("torch")
    pytest.importorskip("catboost")
    pytest.importorskip("sklearn")
    from research.ensemble_v15 import matrix, region, breakdown

    k = ("ABCDEFGH", "X")
    votes = [{k: (0.8, ("A", "M"))}, {}]
    t = {k: Counter({("A", "M"): 7, (None, None): 2})}
    assert (matrix(t, votes, {})[2] == matrix({k: Counter()}, votes, {})[2]).all()
    assert breakdown(t, votes[0])["region/Africa"]["known"] == 7
    assert region("0ABC") == "other"
