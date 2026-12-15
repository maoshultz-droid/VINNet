from research.international import drom_window


def test_ignore_edges_and_reject_wrong_width():
    row = [""] * 58
    row[21] = "*" * 17
    row[23] = "frame"
    data = ("partial\n" + ",".join(row) + "\nshort\npartial").encode()
    result = drom_window(data, False)
    assert result == dict(
        rows=1, present=1, masks=1, valid=0, unique=0, body=1, rejected=1
    )
