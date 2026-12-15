import sqlite3
import pytest
from research.catalog import Catalog, compatible, pair, stable, canonical
from research.catalog_build import add_reference


def test_stable_alias():
    assert pair("vw", "гольф") == pair("Volkswagen", "Golf")
    assert pair("Škoda", "Fabia") == pair("шкода", "fabia")
    assert pair("ВАЗ", "2101") == pair("VAZ", "2101")
    assert pair("Lada", "2101") != pair("VAZ", "2101")
    assert canonical("Volkswagen", "Golf Variant") != canonical("VW", "Golf")
    assert pair("BMW", "750 LI") == pair("bmw", "750LI")
    with pytest.raises(ValueError):
        stable("variant", pair("VW", "Golf")[0], "trim")


def test_ambiguity(tmp_path):
    path = tmp_path / "catalog.db"
    b, m = pair("VW", "Golf")
    with sqlite3.connect(path) as c:
        c.executescript(
            "PRAGMA user_version=1;CREATE TABLE node(id,parent,level,label,compact,start,end,source,spec);"
        )
        for label, compact in [("Golf", "GOLF"), ("A-B", "AB"), ("AB", "AB")]:
            c.execute(
                "INSERT INTO node VALUES(?,?,'model',?,?,NULL,NULL,NULL,NULL)",
                (pair("VW", label)[1], b, label, compact),
            )
        add_reference(c, m)
    cat = Catalog(path)
    try:
        assert cat.resolve("VW", "A B") is None
        assert len(cat.candidates("VW", "Golf", 2003)) == 2
        assert not cat.candidates("VW", "Golf", 2003, gearbox="manual")[0][
            "compatible_examples"
        ]
        assert cat.candidates("VW", "Golf", 1989)[0]["facelift_examples"]
        assert not cat.candidates("VW", "Golf", 2020)
        assert not compatible({"drive": "AWD"}, {"drive": "FWD"})
    finally:
        cat.close()
