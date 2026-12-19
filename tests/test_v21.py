from types import SimpleNamespace
import numpy as np
import pytest
from research.family_v21 import family, project
from research.eval_v21 import combine, grouped
from research import decode_v21


@pytest.mark.parametrize(
    "make,label,expected",
    [
        ("BMW", "X3 XDRIVE 28I", "X3"),
        ("BMW", "530D", "5 SERIES"),
        ("MERCEDES-BENZ", "SPRINTER 313 CDI", "SPRINTER"),
        ("MERCEDES-BENZ", "E 220 CDI", "E-CLASS"),
        ("TOYOTA", "YARIS CROSS HYBRID", "YARIS CROSS"),
        ("TOYOTA", "LAND CRUISER PRADO 150", "LAND CRUISER PRADO"),
        ("VOLKSWAGEN", "GOLF VARIANT", "GOLF"),
        ("VOLKSWAGEN", "GOLF PLUS", "GOLF PLUS"),
        ("VOLKSWAGEN", "PASSAT CC", "PASSAT CC"),
        ("ВАЗ", "210994-20", "21099"),
        ("ВАЗ", "21093", "2109"),
        ("OTHER", "320D", "320D"),
        ("BMW", None, None),
    ],
)
def test_rules(make, label, expected):
    assert family(make, label) == family(make, expected) == (make, expected)


def test_projection_preserves_weights():
    rows = [
        ("ABCDEFGH", "1", "BMW", model, n) for model, n in [("X3", 2), ("X3 M40I", 3)]
    ]
    assert grouped(project(rows))["ABCDEFGH", "1"] == {("BMW", "X3"): 5}


def test_preserve_exact_and_reject_weak():
    old = {"a": (1, ("BMW", "X3"))}
    new = {key: (score, ("BMW", "X5")) for key, score in zip("abc", [1, 0.91, 0.9])}
    assert combine(old, new, 0.91) == {**old, "b": new["b"]}


def test_family_does_not_invent_trim(monkeypatch):
    d = decode_v21.Decoder.__new__(decode_v21.Decoder)
    d.existing = SimpleNamespace(decode=lambda p: dict(make="BMW", model=None))
    d.table = {}
    d.cutoff = 0.95
    monkeypatch.setattr(decode_v21, "generate", lambda *args: [(("BMW", "X3"), [1])])
    d.model = SimpleNamespace(predict_proba=lambda *a, **k: np.array([[0.01, 0.99]]))
    result = d.decode("ABCDEFGH01")
    assert result["model_family"] == "X3"
    assert result["registration_model"] is result["trim"] is None
    with pytest.raises(ValueError):
        d.decode("invalid")
