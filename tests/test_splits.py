from datetime import date
from research.splits import split, eligible, COLUMNS


def test_time_and_family():
    def row(y, key):
        return dict(dict.fromkeys(COLUMNS), vin=key, first_seen=date(y,1,1),
                    source=["listing"])
    rows = [row(2025,"a"*8+"1"),row(2026,"a"*8+"2"),row(2026,"b"*8+"3")]
    assert not eligible(rows[0])
    assert [x["group"] for x in split(rows)] == ["train","temporal","unseen"]
