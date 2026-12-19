import duckdb
import pytest
from research.positions_v26 import compare
from research.catalog_v26 import search


def test_position_split():
    with duckdb.connect() as db:
        db.execute(
            "create table sample(family varchar,p10 varchar,p9 varchar,p11 varchar,period int,make varchar,body varchar)"
        )
        for marker, label in [("A", "wagon"), ("B", "sedan")]:
            db.execute(
                "insert into sample select 'a','1','x',?,1,'brand',? from range(6)",
                [marker, label],
            )
            db.execute(
                "insert into sample select 'a','1','x',?,2,'brand',? from range(3000)",
                [marker, label],
            )
        assert compare(db, "body", "")[0][2] == 0
        assert compare(db, "body", "p11")[0][2:] == (6000, 6000, 6000)
        with pytest.raises(ValueError):
            compare(db, "body", "p12")


def test_lookup_preserves_conflicts_and_excludes_unknown_year():
    with duckdb.connect() as db:
        db.execute(
            """create table specs as select 'US' market,'BRAND' make_key,'M' model_key,
        'test' origin,y model_year,e engine,null transmission,null drive,null cc
        from (values ('2020','A'),('2020','B'),(null,'C')) t(y,e)"""
        )
        assert len(search(db, "us", "Brand", "M")) == 3
        assert len(search(db, "US", "Brand", "M", 2020)) == 2
        assert not search(db, "CA", "Brand", "M", 2020)
        assert not search(db, "US", "Brand", "M' OR 1=1 --")
