from research.us_rules import FIELDS
import pytest


def test_public_fields():
    assert [FIELDS[i] for i in (14, 34, 38, 109, 110)] == [
        "Doors",
        "Series",
        "Trim",
        "Trim2",
        "Series2",
    ]


def test_regional_thresholds():
    pytest.importorskip("torch")
    pytest.importorskip("catboost")
    pytest.importorskip("duckdb")
    pytest.importorskip("sklearn")
    from research.regional_v16 import route, fit_thresholds, accept
    from collections import Counter

    assert [route((c + "AAAAAAA", "X")) for c in "1JW0"] == [
        "North America",
        "Asia",
        "Europe",
        "other",
    ]
    t = {1: Counter({("A", "X"): 1500}), 2: Counter({("B", "Y"): 2000})}
    w = {1: (0.7, ("A", "X")), 2: (0.9, ("A", "Z"))}
    policy = fit_thresholds(t, w, 0.98)
    assert policy["custom"] == {"A": 1.01}
    assert not accept(policy, w[1])
    assert accept({"default": 0.9, "custom": {"A": 0.7}}, w[1])
