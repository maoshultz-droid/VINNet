from collections import Counter
import numpy as np
from research.specialists_v25 import predict, route
from research.eval_v25 import score


def test_ambiguous_family_does_not_inherit_make():
    routes = {"ABC": 3, "ABCDEFGH": -1}
    assert route(routes, "ABCDEFGH") == -1
    assert route(routes, "ABCDEF12") == 3
    assert route(routes, "ZYX00000") == -1


def test_blend_only_for_matching_route():
    class Model:
        def __init__(self, p):
            self.p = p

        def predict_proba(self, x, thread_count):
            assert len(x) == len(self.p)
            return np.array([[1 - p, p] for p in self.p])

    pairs = [("a", ("X", "X")), ("a", ("Y", "Y")), ("b", ("Z", "Z"))]
    _, a, b = predict(
        {-1: Model([0.6, 0.4, 0.7]), 0: Model([0.1, 0.9])},
        ({}, pairs, np.zeros((3, 1)), None, None, np.array([0, 0, -1])),
    )
    assert a["a"][1][0] == "X" and b["a"][1][0] == "Y"
    assert a["b"] == b["b"]


def test_weighed_unknowns_and_abstentions():
    t = {"a": Counter({None: 2, 2010: 3, 2011: 1}), "b": Counter({2010: 4})}
    s = score(t, {"a": 2010})
    assert s["coverage"] == 0.6 and s["precision"] == 0.75
    assert s["known"] == 8 and score(t, {})["precision"] is None
