"""Frozen R08 rules, later UA events. No tuning or persisted rows."""
import json
import resource
import time
from collections import Counter
from datetime import date, datetime

import pyarrow.parquet as pq

from .canonical import OUT, merge
from .offline import Decoder, FIELDS
from .registry import FORMAT, events


def run():
    start = time.monotonic()
    old = set(pq.read_table(OUT/"vehicles.parquet",columns=["vin"])["vin"].to_pylist())
    train = {r["family"] for r in pq.read_table(OUT/"split.parquet",
             columns=["family","group"]).to_pylist() if r["group"] == "train"}
    d = Decoder()
    counts = Counter()
    scores = {g:{k:Counter(known=0,answered=0,correct=0) for k in FIELDS}
              for g in ("seen","unseen")}
    for row in events(2026, 3000000):
        counts["scanned"] += 1
        when = datetime.strptime(row["D_REG"],"%d.%m.%y").date()
        if not date(2026,6,1) <= when < date(2026,7,1):
            continue
        if row["KIND"] != "ЛЕГКОВИЙ":
            continue
        v = row["VIN"].strip().upper()
        if not FORMAT.fullmatch(v) or "XXXX" in v or len(set(v)) < 4:
            continue
        if v in old:
            counts["excluded_previous_or_repeat"] += 1
            continue
        old.add(v)
        row.update(date=when,source="UA-MVS",revision="2026",id=0)
        truth = merge(v,[row])
        group = "seen" if v[:8] in train else "unseen"
        counts[group] += 1
        pred = d.decode(v,"UA")["fields"]
        for k in FIELDS:
            if truth[k] is not None:
                c = scores[group][k]
                c["known"] += 1
                c["answered"] += int(pred[k]["value"] is not None)
                c["correct"] += int(pred[k]["value"] == truth[k])
        if counts["seen"] + counts["unseen"] == 10000:
            break
    d.close()
    print(json.dumps(dict(counts=counts, scores=scores,seconds=time.monotonic()-start,
                          peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),indent=2))


if __name__ == "__main__":
    run()
