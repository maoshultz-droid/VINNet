import pytest

pytest.importorskip("duckdb")
pytest.importorskip("catboost")
pytest.importorskip("sklearn")
from research.hybrid_v08 import generator, base
from research.fields_v08 import field_model, evaluate


def test_adaptive_candidate_without_exact_match():
    label = ("A", "M")
    generate = generator({"ABC": [("4", {"D": (label, 40, 0.95)})]})
    result = list(generate({}, "ABCDEFGH", "X", True))
    assert result == [(label, [0] * 35 + [40, 1, 0.95, 0.95, 1] + [0] * 20)]
    assert not list(generate({}, "XYZDEFGH", "X", True))


def test_field_fallback_and_missing():
    table = field_model([("F", "A", 10, 5), ("F", "B", 20, 7), ("G", "C", None, 10)])
    assert table["FA"][1] == (10, 10)
    truth, winners = evaluate(table, [("F", "C", 20, 4), ("G", "C", None, 1)])
    assert base.metrics(truth, winners, 0)["correct"] == 4
    assert ("G", "C") not in winners
