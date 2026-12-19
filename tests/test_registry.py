import io
import zipfile
from research.discover import sample
from research.registry import KEEP


def test_bounded_headers():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("test.csv", "model;year\n"+"x;2020\n"*102)
    assert sample(b.getvalue())["rows"] == 100
    assert not {"PERSON", "N_REG_NEW", "REG_ADDR_KOATUU"} & set(KEEP)
