"""Optimistic empirical 97% exact-precision limits at fixed descriptor granularity."""

from collections import Counter, defaultdict
import json
from .ceiling_v20 import bound
from .specialists_v25 import connect, rows, FIELDS, OUT


def run():
    report = {}
    with connect() as db:
        for field in FIELDS:
            groups = defaultdict(Counter)
            for f, c, value, _, n in rows(db, field, 4):
                groups[f, c][(value,)] += n
            report[field] = bound(groups.values())
    print(report)
    (OUT / "bounds.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    run()
