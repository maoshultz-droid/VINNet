import sqlite3
import json
import pytest
from research.feedback_v18 import Queue, correction


def test_review_only(tmp_path):
    q = Queue(tmp_path / "test.sqlite")
    full = "WVWZZZ1K08" + "1234567"
    token = q.issue(full, "UA", {"make": "VW", "model": None})
    assert not q.path.exists()
    payload = dict(
        token=token, verdict="correct", changes={"model": "Golf Plus", "cc": "1598"}
    )
    assert q.submit(payload) == dict(status="pending", training=False)
    with pytest.raises(LookupError):
        q.submit(payload)
    with sqlite3.connect(q.path) as db:
        row = db.execute(
            "select family,p10,changes,status,training from feedback"
        ).fetchone()
    assert row[:2] == (full[:8], full[9])
    assert json.loads(row[2]) == {"model": "GOLF PLUS", "cc": 1598}
    assert row[3:] == ("pending", 0)
    assert full.encode() not in q.path.read_bytes()


@pytest.mark.parametrize(
    "value",
    [
        "",
        "test@example.com",
        "1234567890",
        "WVWZZZ1K08" + "1234567",
        "1HG CM82 60 3A 123456",
        None,
        False,
    ],
)
def test_privacy(value):
    with pytest.raises(ValueError):
        correction("model", value)


def test_validation(tmp_path):
    q = Queue(tmp_path / "feedback.sqlite")
    t = q.issue("ABCDEFGH0X", "US_PASSENGER", {"make": "HONDA"})
    for edits in (
        {"make": "honda"},
        {"cc": "1999"},
        {"model_year": "1600"},
        {"contact": "test"},
        {},
    ):
        with pytest.raises(ValueError):
            q.submit(dict(token=t, verdict="correct", changes=edits))
    assert q.submit(dict(token=t, verdict="confirm", changes={}))["training"] is False
