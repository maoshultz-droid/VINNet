"""Validate actual offline outputs, warm latency and confidence reliability."""

import json
import time
from collections import Counter, defaultdict

from .mask_fit import FIELDS, ROOT, OUT, REPORT, connect
from .mask_runtime import Masks
from .offline import Decoder


def replay():
    db = connect()
    cases = db.execute(f"""SELECT DISTINCT v,u.make,u.model
        FROM '{OUT}/buckets/bucket=*/*.parquet' b JOIN '{OUT}/unique*.parquet' u
        ON sha256(b.v)=u.key WHERE b.period='test' AND cohort='test'
        AND NOT class_conflict""").fetchall()
    ref = json.loads((REPORT / "R12.json").read_text())
    result = {
        "additional_bytes": sum(
            (ROOT / x).stat().st_size
            for x in ["adaptive.db", "policy.json", "families.txt"]
        )
    }
    for mode in ["adaptive", "strict"]:
        d = Decoder(masks=Masks(ROOT, strict=mode == "strict"))
        counts = Counter()
        reliability = {k: defaultdict(Counter) for k in FIELDS}
        times = []
        try:
            for i, (v, make, model) in enumerate(cases):
                start = time.perf_counter_ns()
                fields = d.decode(v, "UA")["fields"]
                if i >= 100:
                    times.append(time.perf_counter_ns() - start)
                if all(fields[k]["value"] is not None for k in FIELDS):
                    counts["answers"] += 1
                    counts["correct"] += int(
                        (fields["make"]["value"], fields["model"]["value"])
                        == (make, model)
                    )
                for key, truth in zip(FIELDS, (make, model)):
                    f = fields[key]
                    if truth is None or f["confidence"] is None:
                        continue
                    c = reliability[key][f["calibration_group"]]
                    c["n"] += 1
                    c["correct"] += int(f["value"] == truth)
                    c["expected"] += f["confidence"]
        finally:
            d.close()
        metrics = ref[mode]["all"]
        if len(cases) != metrics["joint"]["n"] or any(
            metrics["joint"][k] != counts[k] for k in ["answers", "correct"]
        ):
            raise ValueError("offline replay mismatch")
        times.sort()
        stats = {}
        for key, groups in reliability.items():
            n = sum(c["n"] for c in groups.values())
            stats[key] = dict(
                scored=n,
                eligible=metrics[key]["evaluated"],
                group_ece=sum(
                    abs(c["expected"] - c["correct"]) for c in groups.values()
                )
                / n
                if n
                else None,
            )
        result[mode] = dict(
            n=len(cases),
            joint=counts,
            reliability=stats,
            p50_ms=times[len(times) // 2] / 1e6,
            p95_ms=times[int(len(times) * 0.95)] / 1e6,
        )
        print(mode, result[mode], flush=True)
    (REPORT / "R12-replay.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    replay()
