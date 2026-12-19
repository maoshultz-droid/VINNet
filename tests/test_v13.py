import pytest

pytest.importorskip("duckdb")
pytest.importorskip("catboost")
pytest.importorskip("sklearn")
from research.api_v13 import us_passenger_model_year
from research.year_v13 import generate, index
from research.intake_v04 import review_dir


def test_model_cycle_and_region():
    assert us_passenger_model_year("ABCDEF1H0A") == 1980
    assert us_passenger_model_year("ABCDEFGH0A") == 2010
    assert us_passenger_model_year("ABCDEFGH00") is None


def test_wmi_year_evidence():
    table = index([("ABCDEFGH", "A", 2009, 2009, 10)])
    label, x = next(generate(table, "ABCXYFGH", "A", True))
    assert label == (2009, 2009) and x[-2] == 1
    assert not list(generate(table, "XYZXYFGH", "A", True))


def test_versions_do_not_collide():
    assert review_dir("v13").name == "v13"
    assert review_dir("v06").name == "v6"
