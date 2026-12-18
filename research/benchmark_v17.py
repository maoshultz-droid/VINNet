"""Sequential localhost benchmark using only descriptor prefixes for UA."""

import json, random, time, statistics, math
from pathlib import Path
import requests
import pyarrow.parquet as pq

ROOT = Path("data/processed")
ARTIFACTS = {
    "": "us.db wmi.db",
    "v07": "split.json train.parquet fit.parquet",
    "v08": "policy.json fields.parquet technical.json catboost.pkl masks.pkl",
    "v09": "policy.json catboost.pkl masks.pkl",
    "v10": "combined.json make.pkl pair.pkl",
    "v11": "specialist_policy.json fields.parquet tech_policy.json cc.cbm fuel.cbm",
    "v12": "confidence.json engines.parquet fields.parquet tech_policy.json manufacture_year.cbm labels.json pair.pt",
    "v13": "policy.json year.cbm",
    "v14": "pair.cbm",
    "v15": "stack.cbm",
    "v16": "policy.json sweep.json asia.cbm na.cbm eu.cbm",
}


def bench(client, requests_list):
    times = []
    for data in requests_list:
        start = time.perf_counter()
        r = client.post("http://127.0.0.1:3000/api/v1/decode", json=data, timeout=20)
        r.raise_for_status()
        result = r.json()
        times.append((time.perf_counter() - start) * 1000)
        assert result["market"] == data["market"] and data["vin"] not in r.text
    return dict(
        n=len(times),
        median_ms=round(statistics.median(times), 2),
        p95_ms=round(sorted(times)[math.ceil(0.95 * len(times)) - 1], 2),
        per_second=round(1000 / statistics.mean(times), 1),
    )


def run():
    files = [
        ROOT / folder / name for folder, s in ARTIFACTS.items() for name in s.split()
    ]
    report = dict(data_bytes=sum(p.stat().st_size for p in files), files=len(files))
    pairs = pq.read_table(
        ROOT / "v07/test.parquet", columns=["family", "p10"]
    ).to_pydict()
    keys = sorted(set(zip(pairs["family"], pairs["p10"])))
    rows = [
        dict(market="UA", vin=f + "0" + c)
        for f, c in random.Random(17).sample(keys, 500)
    ]
    us = [
        dict(market="US_PASSENGER", vin="1HGCM8260" + "3A" + str(i).zfill(6))
        for i in range(100)
    ]
    with requests.Session() as client:
        client.trust_env = False
        for name, data in (("UA", rows), ("US_synthetic", us)):
            bench(client, data[:5])
            report[name] = bench(client, data)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
