"""Run only against an isolated local decoder, without feedback submissions."""

import json
import math
import random
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests


def request(case):
    start = time.perf_counter()
    with requests.Session() as client:
        client.trust_env = False
        try:
            r = client.post(
                "http://127.0.0.1:3039/api/v1/decode", json=case, timeout=10
            )
            r.raise_for_status()
            result = r.json()
            del result["elapsed_ms"], result["feedback_token"]
        except (requests.RequestException, KeyError, ValueError):
            return None, None
    return result, (time.perf_counter() - start) * 1000


def run():
    from .ranker_v07 import read

    keys = sorted(set((f, c) for f, c, *_ in read("test")))
    cases = [
        dict(market="UA", vin=f + "0" + c)
        for f, c in random.Random(19).sample(keys, 500)
    ]
    cases += [
        dict(market="US_PASSENGER", vin="1HGCM8260" + "3A" + str(i).zfill(6))
        for i in range(100)
    ]
    random.Random(19).shuffle(cases)
    baseline = [request(case)[0] for case in cases]
    if None in baseline:
        raise RuntimeError("reference failed")
    results = []
    for clients in (1, 4, 8, 16, 32):
        start = time.perf_counter()
        with ThreadPoolExecutor(clients) as pool:
            rows = list(pool.map(request, cases * 2))
        elapsed = time.perf_counter() - start
        times = sorted(t for _, t in rows if t is not None)
        mismatches = sum(
            a is not None and a != b for (a, _), b in zip(rows, baseline * 2)
        )
        results.append(
            dict(
                clients=clients,
                requests=len(rows),
                errors=len(rows) - len(times),
                mismatches=mismatches,
                success_rps=round(len(times) / elapsed, 1),
                **{
                    f"p{q}_ms": (
                        round(times[math.ceil(q * len(times) / 100) - 1], 2)
                        if times
                        else None
                    )
                    for q in (50, 95, 99)
                },
            )
        )
        print(results[-1], flush=True)
    Path("data/reports/load19.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    run()
