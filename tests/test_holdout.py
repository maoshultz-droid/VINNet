import json
from pathlib import Path


def test_frozen_holdout_accounting():
    result = json.loads(Path("research/reports/R09-June.json").read_text())
    assert sum(result["counts"][g] for g in result["scores"]) == 10000
    for group, fields in result["scores"].items():
        for counts in fields.values():
            assert 0 <= counts["correct"] <= counts["answered"] <= counts["known"]
            assert counts["known"] <= result["counts"][group]
