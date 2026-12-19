from collections import Counter

import pytest

duckdb=pytest.importorskip("duckdb")
from research.training_v07 import split


def test_first_period_is_fixed_before_label_filter():
    with duckdb.connect() as db:
        db.execute("""CREATE TABLE events AS SELECT * FROM (VALUES
          ('a','F','X','car',2021,3,'A','M'),
          ('a','F','X','car',2023,1,'A','N'),
          ('a','F','X','car',2025,5,'B','M'),
          ('b','G','Y','car',2026,1,'A','N'),
          ('b','G','Y','car',2026,2,'A','N'),
          ('c','H','T','car',2026,7,'A','N'),
          ('d','J','Y','car',2026,5,'A','N'),
          ('e','K','X','car',2025,7,'B','M')
        ) AS e(token,family,p10,segment,yr,reg_month,make,model)""")
        split(db)
        assert db.execute("SELECT token,period,model FROM cohort ORDER BY token").fetchall()==[
            ("a",0,None),("b",3,"N"),("d",4,"N"),("e",2,"M")]


def test_candidate_masks_and_unseen_wmi():
    pytest.importorskip("catboost")
    from research.ranker_v07 import candidates,index
    rows=[("ABCDEFGH","X","A","M",20),("ABCDEFGH","T","A","N",4)]
    labels=lambda enabled:[a for a,_ in candidates(index(rows,enabled),"ABCDEFGH","T",enabled)]
    assert labels(True)==[("A","M"),("A","N")]
    assert labels(False)==[("A","M")]
    assert not list(candidates(index(rows),"XYZDEFGH","T",True))


def test_tied_scores_and_unknown_truth():
    pytest.importorskip("catboost")
    from research.ranker_v07 import metrics,choose
    label=("A","B")
    truth={1:Counter({label:1000}),2:Counter({("X","Y"):100,(None,None):20})}
    winners={1:(0.95,label),2:(0.95,label)}
    assert choose(truth,winners,0.97)>1
    result=metrics(truth,winners,0.9)
    assert result["answers"]==1120 and result["evaluable"]==1100
    assert result["precision"]==1000/1100
