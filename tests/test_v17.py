from collections import Counter
import sqlite3
import pytest
from research.offline import Decoder


def test_us_without_legacy_ua(tmp_path):
    with sqlite3.connect(tmp_path / "wmi.db") as db:
        db.execute("CREATE TABLE wmi(code,manufacturer,make)")
    d = Decoder(tmp_path)
    try:
        assert d.decode("ABCDEFGH0X" + "1234567", "US")["valid_format"]
        assert d.rules is None
    finally:
        d.close()


@pytest.fixture
def api():
    for dependency in ("duckdb", "torch", "catboost", "sklearn"):
        pytest.importorskip(dependency)
    from research import service_v17

    return service_v17


def test_input_contract(api):
    assert api.validate({"vin": "abcdefgh0x"}) == ("ABCDEFGH0X", "UA", None)
    for bad in (
        None,
        {},
        {"vin": "ABCDEFGH0X", "market": "US_PASSENGER"},
        {"vin": "ABCDEFGH0X", "year": True},
        {"vin": "ABCDEFGH0I"},
        {"vin": "ABCDEFGH0X", "market": "XX"},
        {"vin": "ABCDEFGH0X", "extra": 0},
    ):
        with pytest.raises(ValueError):
            api.validate(bad)


def test_historical_probabilities(api):
    a, b, c = ("A", "M"), ("B", "N"), ("C", "O")
    counts = Counter({a: 12, b: 6, c: 2})
    table = {"ABCDEFGH": (20, a, counts), "ABCDEFGHX": (19, b, Counter({b: 19}))}
    d = api.distribution(table, "ABCDEFGH0X")
    assert d["scope"] == "family"
    assert [v["probability"] for v in d["options"]] == [0.6, 0.3]
    assert d["other"] == pytest.approx(0.1)
    assert api.distribution({}, "ABCDEFGH0X") is None
