from copy import deepcopy
from hashlib import sha256

import duckdb
import pyarrow as pa
import pytest

from research.catalog_storage import SOURCES, approved, shard, verify
from research.knowledge import create
from research.nz_audit import FIELDS, audit


def test_pins_only():
    assert {k for k,s in SOURCES.items() if approved(s)} == {"uk_dft_vehicle_stats", "nl_rdw_vehicle", "ua_mvs_groups"}
    s = deepcopy(SOURCES["uk_dft_vehicle_stats"])
    s["rights"]["redistribution"] = "uncertain"
    assert not approved(s)
    assert not approved(dict(SOURCES["nl_rdw_vehicle"], sha256="changed"))


def test_shards(tmp_path):
    t = pa.table({"make": [sha256(str(i).encode()).hexdigest() for i in range(500)]})
    files = shard(t, tmp_path, limit=6000)
    assert len(files) > 1 and max(f["bytes"] for f in files) <= 6000
    m = dict(files=files, columns=["make"], prefix="catalogs", row_count=500)
    def get(name):
        return tmp_path / name.split("/")[-1]
    verify(m, get)
    with pytest.raises(ValueError):
        verify(dict(m, columns=["vin"]), get)
    with pytest.raises(ValueError):
        verify(dict(m, row_count=1), get)
    get(files[0]["name"]).write_bytes(b"bad")
    with pytest.raises(ValueError):
        verify(m, get)


def test_holdout_aggregates():
    data = (",".join(FIELDS) + "\n" + ",".join(["TEST","A","ABCDE123456"] + [""]*7) + "\n").encode()
    result = audit(data)
    assert result["unique_vin11"] == 1 and result["split"] == "nz_holdout"
    assert "ABCDE" not in str(result)


def test_evidence_schema():
    db = duckdb.connect()
    create(db)
    with pytest.raises(duckdb.ConstraintException):
        db.execute("INSERT INTO observations(evidence) VALUES ('guessed_fact')")
