"""Aggregate agreement with public partial vPIC responses, not OEM ground truth."""

import json
from .us_probes import PROBES, CACHE
from .years import us_year
from .cohorts import REPORT


def run():
    rows = json.loads(CACHE.read_text())
    pairs = [
        (us_year(PROBES[i]), int(x["ModelYear"])) for i, x in rows if x["ModelYear"]
    ]
    errors = [abs(a - b) for a, b in pairs if a is not None]
    result = dict(
        requested=len(PROBES),
        responses=len(rows),
        known=len(pairs),
        answered=len(errors),
        exact=errors.count(0),
        near=sum(e <= 1 for e in errors),
        mae=sum(errors) / len(errors) if errors else None,
        error_codes=[x["ErrorCode"] for _, x in rows],
        confidence=None,
    )
    (REPORT / "R13-US.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    run()
