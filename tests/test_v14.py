import pytest

pytest.importorskip("duckdb")
pytest.importorskip("catboost")
pytest.importorskip("sklearn")
pytest.importorskip("openpyxl")
from research.api_v14 import CATALOG, generation, variant
from research.intake_v14 import project
from research.pairs_v14 import generate, index


def test_private_projection():
    assert project(["ABCDEFGH0X1234567", "Make"]) == ("ABCDEFGH0X", "MAKE")
    assert project(["ABCDEFGH0X*******", "Make"]) == ("ABCDEFGH0X", "MAKE")
    for key in ("ABCDEFGH0*1234567", "[REDACTED]", "ABCDEFGH0X"):
        assert project([key, "X"]) is None
    assert project(["ABCDEFGH0X1234567", "user@example.com"]) is None


def test_golf_versions():
    assert generation("VOLKSWAGEN", "GOLF GTI", 2016, CATALOG)[0] == "Golf 7 GTI"
    assert generation("VOLKSWAGEN", "GOLF VARIANT", 2009, CATALOG) == (None, None)
    assert variant("VOLKSWAGEN", "GOLF") is None
    assert variant("VOLKSWAGEN", "GOLF VARIANT") == "Variant"


def test_same_year_evidence():
    lookup = index([("ABCDEFGH", "A", "A", "B", 6)])
    assert next(generate(lookup, "ABCXYFGH", "A", True))[0] == ("A", "B")
    assert not list(generate(lookup, "ABCXYFGH", "B", True))
