import pytest

pytest.importorskip("duckdb")
pytest.importorskip("catboost")
pytest.importorskip("sklearn")
from research.chars_v10 import encode, collapse
from research.decode_v10 import combine, generation


def test_character_positions():
    x = encode([("ABCDEFGH", "X"), ("BACDEFGH", "X"), ("ABCDEFGH", "Y")])
    assert x.nnz == 27
    assert (x[0] != x[1]).nnz == 4
    assert (x[0] != x[2]).nnz == 2


def test_partial_answer():
    policy = {"make": {"cutoff": 0.8}, "fallback": 1.01}
    assert combine(None, (0.9, ("A", "A")), (1, ("A", "B")), policy) == ("A", None)
    assert combine(("B", "C"), None, None, policy) == ("B", "C")
    assert collapse([("F", "X", "A", None, 7)], True)["F", "X"]["A", "A"] == 7


def test_boundaries():
    assert generation("VOLKSWAGEN", "GOLF", 2005) == "Golf 5"
    for year in (None, 2003, 2008, 2012, 2020):
        assert generation("VOLKSWAGEN", "GOLF", year) is None
    assert generation("VOLKSWAGEN", "GOLF PLUS", 2005) is None
