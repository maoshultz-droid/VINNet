from research.years import cycles, us_year, estimate


def test_cycles():
    assert cycles("A") == [1980, 2010]
    assert cycles("Y") == [2000]
    assert cycles("0") == cycles("I") == cycles("U") == []
    assert us_year("A" * 10) == 2010
    assert us_year("A" * 6 + "1" + "A" * 3) == 1980
    assert us_year("") is None


def test_ambiguity_and_fallback():
    family = "ABCD" * 2
    data = dict(modes={}, compatible=["ABC"], windows={family: (1980, 2014, 100)})
    assert estimate(data, family, "A")[0] is None
    data["windows"][family] = (2008, 2011, 100)
    assert estimate(data, family, "A")[0] == 2010
    data["compatible"] = []
    assert estimate(data, family, "A")[0] is None
    data["modes"][family + "A"] = (2009, 8, 0.75)
    assert estimate(data, family, "A")[0] == 2009
    assert estimate(data, "ZZZ", "A")[0] is None
