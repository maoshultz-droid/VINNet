import pytest

pytest.importorskip("ijson")
pytest.importorskip("openpyxl")
from research.intake_v04 import WA, read_csv
from research.regional_v04 import project
from research.sales_v04 import project as sale


def test_no_incident_or_owner_fields():
    assert project(dict(brand="TEST", model="M", participants=[1], address="removed")) == ("TEST","M","","")
    assert project(dict(brand="TEST", model="test@example.org")) is None


def test_wa_prefix_only(tmp_path):
    p = tmp_path/"sample.csv"
    header = ",".join(WA)+"\n"
    p.write_text(header + "ABCDE12345,TEST,M,2021,EV,0\n"*2)
    assert read_csv(p,WA)["occurrences"].to_pylist() == [2]
    p.write_text(header+"ABCDE123456,TEST,M,2021,EV,0\n")
    with pytest.raises(ValueError):
        read_csv(p, WA)


def test_sales_no_serial_or_seller():
    prefix = "ABCDE12345"
    r = dict(vin=prefix+"6"*7,year="2012",make="TEST",model="M",trim="",body="",transmission="",seller="drop")
    assert sale(r) == (prefix,"2012","TEST","M","","","")
    assert sale(dict(r, vin=prefix)) is None
