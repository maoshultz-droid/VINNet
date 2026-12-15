import pytest
pytest.importorskip("catboost")
pytest.importorskip("sklearn")
from research.compare import metrics, fit


def test_abstentions():
    predict, _ = fit("mask", [("A","x"),("A","x")])
    pred,conf = predict(["A","B"])
    scores = metrics(["x","y"],pred,conf)
    assert scores["coverage"] == scores["accuracy"] == 0.5
    assert scores["conditional"] == 1
    assert scores["ece"] == 0
