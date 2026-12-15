import polars as pl
from research.audit import summarize


def test_counts():
    v = "a"*17
    result = summarize(pl.DataFrame({"VIN":[v, v.upper()+" ", None, "*", "-"],
                                    "year":[2001, 2002, None, None, None]}), "VIN")
    assert result["extra"] == result["possible_mask"] == 1
    assert result["present"] == 3
    assert result["conflicts"] == {"year":1}
    assert result["makes"] is None
