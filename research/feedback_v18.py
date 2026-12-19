"""Private, opt-in feedback queue. No training or network access."""

from collections import OrderedDict
import json
from pathlib import Path
import re
import secrets
import sqlite3
import time
import unicodedata

DB = Path("data/reports/feedback-v18.sqlite")
COMMON = {"make", "model", "body", "fuel"}
MARKETS = {
    "UA": COMMON | {"manufacture_year", "cc"},
    "US_PASSENGER": COMMON
    | {"model_year", "displacement_cc", "transmission", "trim", "series"},
}


def correction(key, value):
    if not isinstance(value, str):
        raise ValueError
    value = " ".join(unicodedata.normalize("NFKC", value).upper().split())
    compact = re.sub(r"[^A-Z0-9]", "", value)
    if (
        not re.fullmatch(r"[\w .()/+-]{1,48}", value)
        or not any(c.isalnum() for c in value)
        or re.search("[A-HJ-NPR-Z0-9]{17}", compact)
        or len(re.sub(r"\D", "", value)) >= 8
    ):
        raise ValueError
    if key in {"manufacture_year", "model_year", "cc", "displacement_cc"}:
        lo, hi = (1886, 2100) if key.endswith("year") else (1, 20000)
        if not value.isdecimal() or not lo <= int(value) <= hi:
            raise ValueError
        return int(value)
    return value


class Queue:
    def __init__(self, path=DB):
        self.path = path
        self.pending = OrderedDict()

    def issue(self, prefix, market, fields):
        now = time.monotonic()
        while self.pending and (
            len(self.pending) >= 512 or next(iter(self.pending.values()))[0] <= now
        ):
            self.pending.popitem(last=False)
        token = secrets.token_urlsafe(24)
        self.pending[token] = (
            now + 1800,
            prefix[:8],
            prefix[9],
            market,
            {k: fields.get(k) for k in sorted(MARKETS[market])},
        )
        return token

    def submit(self, data):
        if not isinstance(data, dict) or set(data) != {"token", "verdict", "changes"}:
            raise ValueError
        token, verdict, changes = data["token"], data["verdict"], data["changes"]
        if (
            not isinstance(token, str)
            or token not in self.pending
            or self.pending[token][0] <= time.monotonic()
        ):
            raise LookupError
        _, family, p10, market, original = self.pending[token]
        if not isinstance(changes, dict) or not set(changes) <= MARKETS[market]:
            raise ValueError
        if verdict not in ("confirm", "correct") or bool(changes) != (
            verdict == "correct"
        ):
            raise ValueError
        if verdict == "confirm" and not any(original.values()):
            raise ValueError
        edits = {k: correction(k, v) for k, v in changes.items()}
        if any(str(v) == str(original[k]).upper() for k, v in edits.items()):
            raise ValueError
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path.touch(mode=0o600, exist_ok=True)
        db = sqlite3.connect(self.path)
        try:
            with db:
                db.execute("""CREATE TABLE IF NOT EXISTS feedback(
                    id INTEGER PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP,
                    family TEXT, p10 TEXT, market TEXT, version TEXT, verdict TEXT,
                    original TEXT, changes TEXT, status TEXT DEFAULT 'pending',
                    training INTEGER DEFAULT 0 CHECK(training=0))""")
                db.execute(
                    """INSERT INTO feedback(family,p10,market,version,verdict,original,changes)
                    VALUES(?,?,?,'1.8',?,?,?)""",
                    (
                        family,
                        p10,
                        market,
                        verdict,
                        json.dumps(original),
                        json.dumps(edits),
                    ),
                )
        finally:
            db.close()
        del self.pending[token]
        return {"status": "pending", "training": False}
