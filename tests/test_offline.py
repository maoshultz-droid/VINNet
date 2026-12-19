import socket
import sqlite3
from research.offline import Decoder, checksum
from research.rules import generate


def test_offline(tmp_path,monkeypatch):
    monkeypatch.setattr(socket, "socket", lambda *a: (_ for _ in ()).throw(AssertionError()))
    with sqlite3.connect(tmp_path/"wmi.db") as db:
        db.execute("CREATE TABLE wmi(code,manufacturer,make)")
        db.execute("INSERT INTO wmi VALUES('ABC','vendor','brand')")
    v = "ABCD"*4+"1"
    row = dict(group="train",family=v[:8],make="test",body=None,model=None,fuel=None)
    assert not list(generate([row]*4+[dict(row,group="unseen")]))
    with sqlite3.connect(tmp_path/"rules.db") as db:
        db.execute("CREATE TABLE rules(mask,field,payload)")
        db.executemany("INSERT INTO rules VALUES(?,?,?)",generate([row]*5))
    d = Decoder(tmp_path)
    assert d.decode(v,"UA")["fields"]["make"]["value"] == "test"
    assert d.decode(v,"UA")["checksum"] == "unknown"
    assert d.decode(v,"JP")["fields"]["manufacturer"]["status"] == "unknown"
    assert d.decode(v)["fields"]["make"]["alternatives"] == ["brand"]
    assert not d.decode("I"*17)["valid_format"]
    assert d.decode(v,"US")["checksum"] in ("pass","fail")
    assert checksum("0"*17) and not checksum("0"*16+"1")
    d.close()
