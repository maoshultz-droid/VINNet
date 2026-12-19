"""Measure decoder separately from data loading. Never emit input keys."""
import hashlib
import json
import math
import subprocess
import sys
import time
from pathlib import Path

from .offline import Decoder, ROOT


def latency():
    d = Decoder()
    times = []
    for i,line in enumerate(sys.stdin):
        start = time.perf_counter_ns()
        d.decode(line,"UA")
        if i >= 100:
            times.append(time.perf_counter_ns()-start)
    d.close()
    times.sort()
    print(json.dumps(dict(n=len(times),peak_KiB=int(Path("/proc/self/status").read_text().split("VmHWM:")[1].split()[0]),
                          **{f"p{p}_ms":times[math.ceil(len(times)*p/100)-1]/1e6
                             for p in (50,95,99)})))


def evaluate():
    import pyarrow.parquet as pq
    path = ROOT/"split.parquet"
    if hashlib.sha256(path.read_bytes()).hexdigest() != json.loads(
            Path("research/reports/R06.json").read_text())["sha256"]:
        raise ValueError("wrong manifest")
    groups = {r["key"]:r["group"] for r in pq.read_table(path).to_pylist()
              if r["group"] != "train"}
    data = pq.read_table(ROOT/"vehicles.parquet").to_pylist()
    d = Decoder()
    sample = []
    scores = {"temporal":{}, "unseen":{}}
    for row in data:
        v = row["vin"]
        group = groups.pop(hashlib.sha256(v.encode()).hexdigest(),None)
        if not group:
            continue
        sample.append(v)
        for k,field in d.decode(v,"UA")["fields"].items():
            counts = scores[group].setdefault(k, dict(known=0,answered=0,correct=0,outputs=0))
            value = field["value"]
            counts["outputs"] += int(value is not None)
            if row.get(k) is not None:
                counts["known"] += 1
                counts["answered"] += int(value is not None)
                counts["correct"] += int(value == row[k])
    d.close()
    if groups:
        raise ValueError("missing evaluation vehicles")
    for fields in scores.values():
        for counts in fields.values():
            n, a, c = counts["known"], counts["answered"], counts["correct"]
            counts.update(accuracy=c/n if n else None, coverage=a/n if n else None,
                          conditional=c/a if a else None)
    worker = subprocess.run([sys.executable,"-m","research.benchmark","worker"],
                            input="\n".join(sample[:100]+sample),text=True,
                            capture_output=True,check=True)
    print(json.dumps(dict(quality=scores,latency=json.loads(worker.stdout),
                          bytes={f:(ROOT/f).stat().st_size for f in ("rules.db","wmi.db")}),
                     indent=2))


if __name__ == "__main__":
    latency() if sys.argv[1:] == ["worker"] else evaluate()
