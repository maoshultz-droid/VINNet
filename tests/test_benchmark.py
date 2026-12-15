import json
import sqlite3
import sys
from research.benchmark import latency


def test_worker(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    root = tmp_path/"data/processed"
    root.mkdir(parents=True)
    for name in ("wmi","rules"):
        sqlite3.connect(root/(name+".db")).close()
    monkeypatch.setattr(sys,"stdin",iter(["invalid"]*103))
    latency()
    report = json.loads(capsys.readouterr().out)
    assert report["n"] == 3
    assert 0 <= report["p50_ms"] <= report["p95_ms"]
