import pytest

pytest.importorskip("xlrd")
pytest.importorskip("ijson")
pytest.importorskip("openpyxl")

from research.intake_v04 import upload
from research.markets_v05 import cell, china, union
from research.quality_v05 import label


def test_sql_is_read_as_data():
    line = "INSERT INTO `car_info` VALUES ('1','2','3','4','X, Y','trim','brand','factory','series','0','1','2','2017');"
    row, = china(["DROP TABLE car_info;",line])
    assert row["full_name"]=="X, Y" and row["year_raw"]=="2017"
    assert row["model"]=="series"
    with pytest.raises(ValueError):
        list(china(["INSERT INTO `car_info` VALUES ('1');"]))


def test_no_unit_coalescing():
    t=union([{"L":1},{"kWh":2}])
    assert t.to_pylist()==[{"L":1,"kWh":None},{"L":None,"kWh":2}]


def test_japanese_text_and_exact_labels():
    assert cell("Ｋ１５Ｂ")=="K15B"
    assert cell("0001")=="0001"
    assert label(" ＴＯＹＯＴＡ ","Model   X")==("TOYOTA","MODEL X")
    assert label(None,"X") is None


def test_private_review_gate():
    with pytest.raises(ValueError):
        upload(dict(version="0.5",training=True))
    with pytest.raises(ValueError):
        upload(dict(version="0.5",split="review_only",training=False,redistribution=False,
                    files={"../other":{}}))
