from research.us_rules import choose, compile_key, USRules
from research.us_import import public


def test_patterns_and_access():
    assert compile_key("A*[3-6]|X").match("AB5|X2")
    assert not compile_key("A*[3-6]|X").match("AB5XX2")
    assert compile_key("#*") is None
    assert compile_key("[^]") is None
    assert public("2026-12-01") and not public("2027-01-01")
    assert not public(r"\N")


def test_order_and_unknown():
    old = (2000, "2020", "AB", 1, "first")
    later = (2010, "2015", "A*", 2, "second")
    assert choose([old, later]) == "second"
    assert choose([old, (*old[:-1], "conflict")]) is None
    assert choose([]) is None
    assert USRules.decode(None, "A" * 11, 2010, "JP") == {}
    assert USRules.decode(None, "A" * 11, None, "US") == {}


def test_link_date_and_dictionary(tmp_path):
    import sqlite3

    p = tmp_path / "small.db"
    with sqlite3.connect(p) as db:
        db.executescript("""
        CREATE TABLE link(w,s,lo,hi);
        CREATE TABLE rule(id,s,k,e,val,stamp);
        CREATE TABLE maker(w,brand);
        CREATE TABLE dictionary(e,id,name);
        INSERT INTO link VALUES ('ABC',1,2000,2005);
        INSERT INTO rule VALUES (1,1,'DE',5,'2','2000');
        INSERT INTO dictionary VALUES (5,'2','Coupe');
        """)
    decoder = USRules(p)
    try:
        assert not decoder.decode("ABCDE" + "A" * 6, 1999, "US")
        assert not decoder.decode("ABCDE" + "A" * 6, 2006, "US")
        assert decoder.decode("ABCDE" + "A" * 6, 2005, "US") == {"BodyClass": "Coupe"}
    finally:
        decoder.close()
