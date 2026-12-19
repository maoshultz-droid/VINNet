import sqlite3
from collections import Counter

import pytest

from research import runtime_index as runtime


def test_descriptor_roundtrip():
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE entries(t,k,v)")
        counts = Counter({("B", "X"): 3, ("A", "Y"): 3})
        row = (6, ("B", "X"), counts)
        descriptor = ("ABC", "9", True)
        runtime.write(db, "stack", {descriptor: row, "family": row})
        table = runtime.Table(db, "stack")
        assert descriptor in table and "family" in table
        assert table.get(descriptor) == row
        assert table.get("family")[2].most_common(1) == [(("B", "X"), 3)]
        assert table.get("missing") is None
        assert descriptor not in runtime.Table(db, "year")
        assert table.get(descriptor)[2][("unknown", "pair")] == 0


def test_index_requires_matching_inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "ARTIFACTS", {"": "model"})
    artifact = tmp_path / "model"
    artifact.write_bytes(b"original")
    assert runtime.connect(tmp_path) is None
    with sqlite3.connect(tmp_path / runtime.NAME) as db:
        db.execute("CREATE TABLE metadata(digest)")
        db.execute("INSERT INTO metadata VALUES (?)", (runtime.fingerprint(tmp_path),))
    index = runtime.connect(tmp_path)
    with pytest.raises(sqlite3.OperationalError):
        index.execute("DELETE FROM metadata")
    index.close()
    artifact.write_bytes(b"new")
    with pytest.raises(ValueError):
        runtime.connect(tmp_path)
