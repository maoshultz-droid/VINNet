"""Compare local services without logging descriptors or response contents."""

import random
import statistics
import sys
import time

import pyarrow.parquet as pq
import requests

from .stage_runtime import ROOT


def run(ports):
    data = pq.read_table(
        ROOT / "v07/test.parquet", columns=["family", "p10"]
    ).to_pydict()
    keys = sorted(set(zip(data["family"], data["p10"])))
    cases = [
        dict(market="UA", vin=f + "0" + c)
        for f, c in random.Random(17).sample(keys, 500)
    ]
    cases += [
        dict(market="US_PASSENGER", vin="1HGCM8260" + "3A" + str(i).zfill(6))
        for i in range(100)
    ]
    baseline = None
    with requests.Session() as client:
        client.trust_env = False
        for port in ports:
            results = []
            times = []
            for case in cases:
                start = time.perf_counter()
                response = client.post(
                    f"http://127.0.0.1:{port}/api/v1/decode", json=case, timeout=30
                )
                response.raise_for_status()
                result = response.json()
                if case["market"] == "UA":
                    times.append((time.perf_counter() - start) * 1000)
                del result["feedback_token"], result["elapsed_ms"]
                results.append(result)
            print(
                port, "UA median/p95 ms", statistics.median(times), sorted(times)[474]
            )
            if baseline is None:
                baseline = results
            elif results != baseline:
                raise ValueError(
                    f"{sum(a != b for a,b in zip(results,baseline))} mismatches"
                )
            else:
                print(len(results), "matching responses")


if __name__ == "__main__":
    run([int(port) for port in sys.argv[1:]])
