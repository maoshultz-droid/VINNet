"""R12. Train-only cross-fitting over WMI and descriptor subsets."""

from collections import Counter, defaultdict
from itertools import combinations
from math import log2
import hashlib
import json
import sqlite3
import time

from .cohorts import OUT, REPORT, connect

ROOT = OUT.parent / "r12"
MASKS = [
    "".join(map(str, c)) for n in range(1, 5) for c in combinations(range(4, 9), n)
]
FIELDS = ("make", "model")


def index(rows, field):
    out = defaultdict(Counter)
    for family, make, model, n in rows:
        out[family][(make, model)[field]] += n
    return out


def entropy(c):
    n = c.total()
    return sum(x * log2(n / x) for x in c.values()) / n


def project(values, mask):
    grouped = defaultdict(Counter)
    support = Counter()
    for family, c in values.items():
        key = "".join(family[int(i) - 1] for i in mask)
        grouped[key].update(c)
        support[key] += 1
    return grouped, support


def relevance(values):
    total = Counter()
    for c in values.values():
        total.update(c)
    h = entropy(total)
    result = {}
    for mask in MASKS[:15]:
        groups, _ = project(values, mask)
        result[mask] = (
            h - sum(entropy(c) * c.total() for c in groups.values()) / total.total()
        )
    return dict(
        n=total.total(),
        bits=round(h, 6),
        gain={k: round(v, 6) for k, v in result.items()},
        interaction={
            k: round(result[k] - result[k[0]] - result[k[1]], 6)
            for k in result
            if len(k) == 2
        },
    )


def rules(values, mask, minimum=20, min_families=2):
    groups, support = project(values, mask)
    result = {}
    for key, c in groups.items():
        n = c.total()
        if n < minimum or support[key] < min_families:
            continue
        label, count = c.most_common(1)[0]
        if count * 100 >= 95 * n:
            result[key] = (label, n, round(count / n, 6))
    return result


def learn(values):
    # Entire eight-character families held out within training. Cap weight
    # of frequent families to avoid letting one pattern determine the ranking.
    folds = {k: hashlib.sha256(k.encode()).digest()[0] % 3 for k in values}
    scores = defaultdict(Counter)
    for fold in range(3):
        train = {k: v for k, v in values.items() if folds[k] != fold}
        valid = {k: v for k, v in values.items() if folds[k] == fold}
        if not train or not valid:
            continue
        for mask in MASKS:
            table = rules(train, mask)
            if not table:
                continue
            for family, c in valid.items():
                key = "".join(family[int(i) - 1] for i in mask)
                if key in table:
                    label = table[key][0]
                    scores[mask]["families"] += 1
                    scores[mask]["correct"] += min(20, c.total()) * c[label] / c.total()
                    scores[mask]["n"] += min(20, c.total())
    candidates = []
    for mask, stats in scores.items():
        good, n = stats["correct"], stats["n"]
        if stats["families"] >= 3 and good >= 0.90 * n:
            candidates.append((good - 9 * (n - good), len(mask), mask))
    return [m for _, _, m in sorted(candidates, reverse=True)[:4]]


def fit():
    ROOT.mkdir(exist_ok=True, parents=True)
    db = connect()
    rows = db.execute(f"""SELECT family,make,model,count(*) FROM '{OUT}/train.parquet'
        GROUP BY ALL ORDER BY 1,2,3""").fetchall()
    digest = hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode()).hexdigest()
    if digest != "2e631dfc87507c473e3b59732b8314c9fb5cb719d860773c09ca55b5be8bdb1d":
        raise ValueError("Training aggregates differ from approved R10 cohort")
    groups = defaultdict(list)
    for row in rows:
        groups[row[0][:3]].append(row)
    stats = {}
    for method in ["wmi", "exact", "r10", "adaptive"]:
        con = sqlite3.connect(ROOT / (method + ".db"))
        con.execute("DROP TABLE IF EXISTS rules")
        con.execute(
            "CREATE TABLE rules(wmi TEXT PRIMARY KEY, payload TEXT) WITHOUT ROWID"
        )
        counts = Counter()
        for wmi, part in groups.items():
            payload = {}
            for i, field in enumerate(FIELDS):
                values = index(part, i)
                masks = [""] if method == "wmi" else ["45678"]
                if method in ("r10", "adaptive") and field == "make":
                    masks.append("")
                if method == "adaptive" and len(values) >= 4:
                    masks += learn(values)
                tables = {}
                for m in masks:
                    t = (
                        rules(values, m, 5, 1)
                        if m in ("", "45678")
                        else rules(values, m)
                    )
                    if t:
                        tables[m] = t
                        counts[field + ":123" + m] += len(t)
                payload[field] = tables
            con.execute(
                "INSERT INTO rules VALUES (?,?)",
                (wmi, json.dumps(payload, ensure_ascii=False, separators=(",", ":"))),
            )
        con.commit()
        con.execute("VACUUM")
        con.close()
        stats[method] = dict(
            bytes=(ROOT / (method + ".db")).stat().st_size, rules=counts
        )
        print(method, stats[method]["bytes"], flush=True)
    # Group make uncertainty by WMI and model uncertainty by known make.
    # These label-conditioned summaries are descriptive only.
    brands = defaultdict(list)
    for row in rows:
        brands[row[1]].append(row)

    def describe(data, i):
        return {
            k: relevance(index(v, i))
            for k, v in data.items()
            if sum(row[-1] for row in v) >= 10000
        }

    info = {"make_by_wmi": describe(groups, 0), "model_by_make": describe(brands, 1)}
    (REPORT / "R12-information.json").write_text(
        json.dumps(info, indent=2, ensure_ascii=False) + "\n"
    )
    return stats


if __name__ == "__main__":
    start = time.monotonic()
    result = fit()
    result["seconds"] = time.monotonic() - start
    (REPORT / "R12-fit.json").write_text(json.dumps(result, indent=2) + "\n")
