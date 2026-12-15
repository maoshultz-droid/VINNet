"""Compare only published partial API examples with local US rule results."""

from collections import Counter
import json
from pathlib import Path
from .us_probes import CACHE, PROBES, fetch
from .us_rules import USRules, FIELDS
from .years import us_year


def same(a, b):
    try:
        return abs(float(a) - float(b)) < 0.01
    except ValueError:
        return a.strip().casefold() == b.strip().casefold()


HOLDOUT = (
    "2HGFC2F5*JH",
    "4T1G11AK*MU",
    "1G1BE5SM*H7",
    "3VW2K7AJ*FM",
    "WBA3A5C5*DF",
    "5NPD84LF*JH",
    "JM1BM1V7*E1",
    "1FA6P8TH*J5",
)
EXTRA = CACHE.with_name("us-holdout.json")


def run(path=CACHE, descriptors=PROBES, report_name="R14"):
    report = {}
    rules = USRules()
    probes = json.loads(path.read_text())
    for k in ["Make", "ModelYear", *FIELDS.values()]:
        c = Counter(known=0, answered=0, match=0, unverified=0, disagree=0)
        for i, x in probes:
            p = descriptors[i]
            y = us_year(p)
            local = rules.decode(p, y, "US")
            local["ModelYear"] = str(y) if y else ""
            a, b = local.get(k, ""), x.get(k, "")
            c["known"] += int(bool(b))
            c["answered"] += int(bool(a))
            if a and b:
                c["match" if same(a, b) else "disagree"] += 1
            if a and not b:
                c["unverified"] += 1
        report[k] = c
    rules.close()
    Path(f"research/reports/{report_name}.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )
    for k, c in report.items():
        print(k, *c.values())


if __name__ == "__main__":
    run()
    if not EXTRA.exists():
        fetch(HOLDOUT, EXTRA)
    run(EXTRA, HOLDOUT, "R14-holdout")
