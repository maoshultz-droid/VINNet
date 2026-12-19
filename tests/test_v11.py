import pytest

pytest.importorskip("duckdb")
pytest.importorskip("catboost")
pytest.importorskip("sklearn")
from research.api_v11 import generation, prefix_of, Decoder
from research.specialists_v11 import masks, index, generate


def test_masks_preserve_manufacturer():
    keys = set(masks("ABCDEFGH"))
    assert len(keys) == 10
    assert all(k.startswith("ABC") and k.count("*") == 2 for k in keys)
    table = index([("ABCDEFGH", "T", "A", "B", 20)])
    assert next(generate(table, "ABCXYFGH", "T", True))[0] == ("A", "B")


def test_generation_boundaries():
    assert generation("VOLKSWAGEN", "GOLF", 2015)[0] == "Golf 7"
    assert generation("VOLKSWAGEN", "POLO", 2005)[0] == "Polo 4"
    assert generation("VOLKSWAGEN", "PASSAT", 2006)[0] == "Passat B6"
    for year in (1996, 1997, 2014, None):
        assert generation("VOLKSWAGEN", "PASSAT", year) == (None, None)


def test_prefix():
    assert prefix_of("abcdefgh0x1234567") == "ABCDEFGH0X"
    for value in (None, "ABCDEFGH0I", "ABCDEFGH0X1", "ABCDEFGH0X123456O"):
        with pytest.raises(ValueError):
            prefix_of(value)


def test_api_preserves_abstention():
    class Stub:
        def decode(self, prefix):
            return dict(make="A", model=None, engine_code=None)

    api = Decoder.__new__(Decoder)
    api.previous = Stub()
    api.technical = {}
    api.specialists = {}
    result = api.decode("ABCDEFGH0X")
    assert result["model"] is None and "vin" not in result
    with pytest.raises(ValueError):
        api.decode("ABCDEFGH0X", True)
