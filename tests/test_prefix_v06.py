import io
import zipfile

import pytest

pytest.importorskip("ijson")
pytest.importorskip("openpyxl")
from research.prefix_v06 import project, partial_csv
from research.intake_v04 import review_dir, upload


def test_serial_never_in_group():
    a=project(["ABCDE12345"+"6"*7, "test", "Model"])
    b=project(["ABCDE12345"+"7"*7, "test", "Model"])
    assert a[0]==b[0]==("ABCDE12345","TEST","MODEL")
    assert a[1]!=b[1]


def test_bad_identifier_and_shifted_fields():
    assert project(["A"*17,"make"]) is None
    assert project(["ABCDE12345"+"6"*7,"test@example.org"]) is None
    assert project(["ABCDE12345"+"6"*7,"ABCDE12345"+"7"*7]) is None


def test_partial_archive():
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("test.csv",b"header\nrow\npartial")
    assert partial_csv(buf.getvalue()).read()==b"header\nrow\n"
    with pytest.raises(ValueError):
        partial_csv(b"bad header")


def test_review_destinations():
    assert [review_dir(k).name for k in ["v04","v05","v06"]]==["v4","v5","v6"]
    with pytest.raises(ValueError):
        upload(dict(version="0.6",split="review_only",training=False,redistribution=False,files={"kr":{}}))
