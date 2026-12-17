from collections import Counter
import pytest

pytest.importorskip("catboost")
pytest.importorskip("sklearn")
from research.rolling_v09 import audit, base, normalized, features


def test_format_signal_preserves_exact_target_and_grades():
    assert normalized(("A", "ID. 4")) == normalized(("A", "ID-4"))
    for other in ("E-GOLF", "GOLF PLUS", "GOLF 2"):
        assert normalized(("A", "GOLF")) != normalized(("A", other))
    f = "ABCDEFGH"
    lookup = base.index([(f, "X", "A", "ID. 4", 7), (f, "X", "A", "ID-4", 3)])
    label, x = next(features({})(lookup, f, "X", True))
    assert label == ("A", "ID. 4")
    assert x[2] == 0.7 and x[-7] == 1


def test_reference_precedes_refresh_and_format_is_error():
    k = ("F", "X")
    truth = {k: Counter({("A", "ID4"): 3, (None, None): 1})}
    winners = {k: (0.9, ("A", "ID.4"))}
    policy = {"True": 0.95, "False": 0.8}
    assert audit(truth, winners, {}, policy) == {"missing": 1, "below_threshold": 3}
    assert audit(truth, winners, {"F"}, policy) == {"missing": 1, "format": 3}


def test_route_uses_original_family(monkeypatch):
    pytest.importorskip("duckdb")
    from research.decode_v09 import Decoder, Previous, Refreshed

    def init(self):
        self.lookup = {"ABCDEFGH": True}
        self.fields = {}

    monkeypatch.setattr(Previous, "__init__", init)
    monkeypatch.setattr(Refreshed, "load_pairs", lambda self: None)
    monkeypatch.setattr(Previous, "decode", lambda self, prefix: "old")
    monkeypatch.setattr(Refreshed, "decode", lambda self, prefix: "new")
    decoder = Decoder()
    assert decoder.decode("ABCDEFGH0X") == "old"
    assert decoder.decode("ABCDEFGJ0X") == "new"
