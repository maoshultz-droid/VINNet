from research.canonical import MAP, merge, normalize


def test_conflict():
    row = dict.fromkeys(MAP.values())
    row.update(source="a", revision="1", date=1, id=0, MODEL="foo")
    result = merge("key", [row, dict(row, MODEL="bar", source="b", id=1)])
    assert result["conflicts"] == ["model"] and result["model"] is None
    assert result["evidence"] == [0,1]
    assert normalize("power_kw","100,5") == 100.5
    assert normalize("year","-") is None
    assert normalize("displacement_cc","2.5") is None
