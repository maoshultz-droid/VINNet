from collections import Counter
from research.mask_fit import MASKS, learn, relevance, rules
from research.mask_runtime import infer, bucket, predict, Masks
from research.mask_eval import score, select
from research.offline import Decoder
import json
import sqlite3


def test_limits_and_projection():
    assert len(MASKS) == 30
    assert all(set(m) <= set("45678") for m in MASKS)
    group = {"AAAX0000": Counter(x=30)}
    assert not rules(group, "4")
    group["AAAX0001"] = Counter(y=2)
    assert not rules(group, "4")
    group["AAAX0000"] = Counter(x=38)
    assert rules(group, "4")["X"] == ("x", 40, 0.95)
    assert not learn({"AAAX0000": Counter(x=1000)})


def test_information():
    values = {
        "AAA" + a + b + "000": Counter({str(a == b): 20}) for a in "01" for b in "01"
    }
    info = relevance(values)
    assert info["gain"]["4"] == 0 and info["interaction"]["45"] == 1


def test_order_and_unknowns():
    ruleset = {"45678": {"ABCDE": ("exact", 10, 1)}, "48": {"AE": ("partial", 40, 1)}}
    assert predict(ruleset, "AAAABCDE")[0][0] == "exact"
    lookup = {"AAA": {"model": ruleset}}
    assert infer(lookup, "AAAAXXXE")[1][0][0] == "partial"
    assert infer(lookup, "AAAAXXXE", set())[1][0][0] is None
    result = score([("AAAAXXXE", None, "partial", False, 1)], lookup)
    assert result["unseen"]["joint"]["precision"] is None
    assert result["unseen"]["model"]["correct"] == 1
    assert not select({"a": dict(paired=99, joint=99)}, 0.9)


def test_runtime(tmp_path):
    row = ["brand", 200, 1.0]
    key = "novel/" + bucket((row, "4"))
    for name in ["rules", "wmi", "adaptive"]:
        with sqlite3.connect(tmp_path / (name + ".db")) as con:
            if name == "adaptive":
                con.execute("CREATE TABLE rules(wmi,payload)")
                con.execute(
                    "INSERT INTO rules VALUES (?,?)",
                    ("ABC", json.dumps({"make": {"4": {"D": row}}})),
                )
            else:
                con.execute("CREATE TABLE rules(mask,field,payload)")
                con.execute("CREATE TABLE wmi(code,manufacturer,make)")
    (tmp_path / "families.txt").write_text("")
    (tmp_path / "policy.json").write_text(
        json.dumps({"calibration": {"make": {key: {"n": 200, "correct": 198}}}})
    )
    d = Decoder(tmp_path, masks=Masks(tmp_path))
    v = "ABCD" * 4 + "1"
    assert d.decode(v, "UA")["fields"]["make"]["confidence"] == 0.99
    assert d.decode(v, "US")["fields"]["make"]["value"] is None
    assert d.decode(v, "JP")["fields"]["make"]["value"] is None
    d.close()
