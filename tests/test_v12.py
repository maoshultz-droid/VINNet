import pytest

pytest.importorskip("duckdb")
pytest.importorskip("catboost")
pytest.importorskip("sklearn")
from research.api_v12 import GENERATIONS, generation
from research.confidence_v12 import estimate, bucket


def test_calibration_support():
    groups = {
        "rare": {"n": 199, "correct": 190},
        "common": {"n": 200, "correct": 198},
        "all": {"n": 1000, "correct": 950},
    }
    assert estimate(groups, bucket(1)) == 0.95
    assert estimate(groups, bucket(20)) == 0.99
    assert estimate(groups, bucket(0)) == 0.95


def test_catalog():
    assert generation("VOLKSWAGEN", "JETTA", 1984, GENERATIONS) == (None, None)
    assert generation("VOLKSWAGEN", "SCIROCCO PLUS", 2011, GENERATIONS) == (None, None)
    assert generation("VOLKSWAGEN", "SCIROCCO", 2011, GENERATIONS)[0] == "Scirocco 3"


def test_position_embedding():
    pytest.importorskip("torch")
    from research.transformer_v12 import tokens, Network

    x = tokens([("AAAAAAAA", "A"), ("AAAAAAAA", "B")])
    assert x[0].unique().numel() == 9
    assert Network(3)(x).shape == (2, 3)
