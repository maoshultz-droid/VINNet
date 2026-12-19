"""Fixed non-serial partial descriptors only. Never submit user records."""

import requests
import json
import time
from pathlib import Path
from .years import us_year

# US passenger-car examples only. Check digit withheld, serial not provided.
PROBES = (
    "1HGCM826*3A",
    "1HGFA165*8L",
    "1HGCV1F3*JA",
    "4T1BE46K*7U",
    "4T1BF1FK*FU",
    "5YJ3E1EA*KF",
    "1G1ZE5ST*HF",
    "1N4AL3AP*FC",
    "KMHD84LF*HU",
    "JTDKN3DU*D0",
    "WVWZZZ1K*8W",
    "3FA6P0H7*HR",
)
URL = "https://vpic.nhtsa.dot.gov/api/vehicles/DecodeVinValues/"
CACHE = Path("data/processed/probes.json")


def fetch(probes=PROBES, cache=CACHE):
    out = []
    for i, p in enumerate(probes):
        r = requests.get(URL + p, params={"format": "json"}, timeout=20)
        if r.status_code == 429:
            break
        if r.ok:
            x = r.json()["Results"][0]
            out.append([i, x])
            print(
                i,
                x["ModelYear"],
                us_year(p),
                x["Make"],
                x["Model"],
                x["ErrorCode"],
                flush=True,
            )
        time.sleep(1.1)
    cache.write_text(json.dumps(out))


if __name__ == "__main__":
    fetch()
