"""R13. No registration year at inference. No model-year targets in UA."""

from collections import Counter, defaultdict
import json
import time
import resource

from .year_data import ROOT, DATA, connect
from .cohorts import REPORT
from .years import cycles, estimate


def train(db):
    db.execute(f"""CREATE VIEW train AS SELECT family,code,y FROM '{DATA}'
        WHERE cohort='train' AND y IS NOT NULL AND make IS NOT NULL AND model IS NOT NULL""")
    windows = {
        k: (lo, hi, n)
        for k, lo, hi, n in db.sql("""SELECT family,quantile_disc(y,.01),
        quantile_disc(y,.99),count(*) FROM train GROUP BY 1 HAVING count(*)>=20 ORDER BY 1""").fetchall()
    }
    modes = {}
    by_wmi = defaultdict(Counter)
    for family, code, y, n, n_total in db.sql("""WITH g AS (
        SELECT family,code,y,count(*) AS n FROM train GROUP BY ALL)
        SELECT *,sum(n) OVER (PARTITION BY family,code) FROM g ORDER BY 1,2,3""").fetchall():
        c = by_wmi[family[:3]]
        c["total"] += n
        dist = min((abs(y - v) for v in cycles(code)), default=999)
        c["aligned"] += n * (dist <= 1)
        if n_total >= 5 and n / n_total >= 0.60:
            modes[family + code] = (y, n_total, n / n_total)
    evidence = {k: v for k, v in by_wmi.items() if v["total"] >= 500}
    compatible = sorted(
        k for k, c in evidence.items() if c["aligned"] >= 0.85 * c["total"]
    )
    return dict(windows=windows, modes=modes, compatible=compatible), evidence


def evaluate(db, data, cohort, method):
    metrics = defaultdict(Counter)
    for family, code, truth, n in db.sql(f"""SELECT family,code,y,count(*) FROM '{DATA}'
            WHERE cohort='{cohort}' AND y IS NOT NULL GROUP BY ALL""").fetchall():
        y, kind, _ = estimate(data, family, code, method)
        for key in ("all", kind):
            c = metrics[key]
            c["known"] += n
            if y is not None:
                c["answered"] += n
                error = abs(y - truth)
                c["abs_error"] += n * error
                c["exact"] += n * (error == 0)
                c["near"] += n * (error <= 1)
                c["cycle_errors"] += n * (error >= 25)
    out = {}
    for k, c in metrics.items():
        n = c["answered"]
        out[k] = dict(
            c,
            coverage=n / c["known"],
            correct_fraction=c["exact"] / c["known"],
            accuracy=c["exact"] / n if n else None,
            within_one=c["near"] / n if n else None,
            mae=c["abs_error"] / n if n else None,
        )
    return out


def run():
    start = time.monotonic()
    db = connect()
    data, evidence = train(db)
    cal = evaluate(db, data, "calibration", "hybrid")
    data["confidence"] = {
        k: v["accuracy"]
        for k, v in cal.items()
        if k != "all" and v.get("answered", 0) >= 200
    }
    path = ROOT / "year.json"
    path.write_text(json.dumps(data, separators=(",", ":")))
    test = {
        method: evaluate(db, data, "test", method)
        for method in ["window", "filtered", "hybrid"]
    }
    hybrid = test["hybrid"]
    ece = (
        sum(
            abs(hybrid[k]["exact"] - hybrid[k]["answered"] * p)
            for k, p in data["confidence"].items()
        )
        / hybrid["all"]["answered"]
    )
    report = dict(
        wmis=evidence,
        compatible=data["compatible"],
        windows=len(data["windows"]),
        modes=len(data["modes"]),
        calibration=cal,
        test=test,
        group_ece=ece,
        bytes=path.stat().st_size,
        seconds=time.monotonic() - start,
        peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    (REPORT / "R13.json").write_text(json.dumps(report, indent=2) + "\n")
    for m in test:
        print(m, test[m]["all"])


if __name__ == "__main__":
    run()
