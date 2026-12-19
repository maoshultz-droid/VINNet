"""Bounded NZTA holdout audit. Never persist source records or identifiers."""
import csv
import hashlib
import io
import json
import re
from collections import Counter

import requests

URL = ("https://hub.arcgis.com/api/v3/datasets/7b4df667d5014f1a93e6050b31d18407_0/"
       "downloads/data?format=csv&spatialRefId=4326&where=1%3D1")
FIELDS = "MAKE MODEL VIN11 CHASSIS7 BODY_TYPE CC_RATING GROSS_VEHICLE_MASS POWER_RATING TRANSMISSION_TYPE MOTIVE_POWER".split()


def audit(data):
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    if not set(FIELDS).issubset(reader.fieldnames):
        raise ValueError("Unexpected NZTA schema")
    prefixes, makes, models = set(), set(), set()
    present = Counter()
    total = valid = 0
    for row in reader:
        if None in row or None in row.values():
            raise ValueError("Invalid row")
        total += 1
        present.update(k for k in FIELDS if row[k].strip())
        vin = row["VIN11"].strip().upper()
        if re.fullmatch("[A-HJ-NPR-Z0-9]{11}", vin) and "XXXX" not in vin:
            prefixes.add(vin)
            valid += 1
        if row["MAKE"]:
            makes.add(row["MAKE"])
            if row["MODEL"]:
                models.add((row["MAKE"], row["MODEL"]))
    return dict(url=URL, split="nz_holdout", method="first complete lines, nonrandom",
                bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), rows=total,
                valid_length_charset_no_XXXX=valid, unique_vin11=len(prefixes),
                families8=len({v[:8] for v in prefixes}), wmis=len({v[:3] for v in prefixes}),
                makes=len(makes), pairs=len(models), nonempty=present)


if __name__ == "__main__":
    limit = 8 << 20
    with requests.get(URL, headers={"Range": f"bytes=0-{limit-1}", "Accept-Encoding": "identity"},
                      stream=True, timeout=60) as r:
        r.raise_for_status()
        data = r.raw.read(limit, decode_content=True)
    print(json.dumps(audit(data[:data.rindex(b"\n")+1]), indent=2))
