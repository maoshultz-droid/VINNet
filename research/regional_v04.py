"""Project vehicle attributes in memory, discard incident and participant fields."""
import hashlib
import io
import json
import re
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import ijson
import requests

ROOT = Path("data/staging/v4/ru")
BASE = "https://dtp-stat.ru"
FIELDS = ["brand", "model", "year", "category"]


def project(v):
    row = tuple(str(v.get(k) or "").strip() for k in FIELDS)
    if any(len(s) > 140 or re.search(r"[A-HJ-NPR-Z0-9]{17}|\d{7}|@|https?://", s, re.I) for s in row):
        return None
    return row


def collect(link):
    name = Path(link).name.split(".")[0]
    dst = ROOT / (name + ".json")
    if dst.exists():
        return
    try:
        response = requests.get(BASE + link, timeout=65)
        response.raise_for_status()
        counts = Counter()
        rejected = 0
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            member, = archive.namelist()
            with archive.open(member) as f:
                for vehicle in ijson.items(f, "features.item.properties.vehicles.item"):
                    row = project(vehicle)
                    if row is None:
                        rejected += 1
                    else:
                        counts[row] += 1
            if not counts and (name != "sirius" or json.loads(archive.read(member))["features"] != []):
                raise ValueError("Empty projection")
        result = dict(url=BASE + link, sha256=hashlib.sha256(response.content).hexdigest(),
                      bytes=len(response.content), rejected=rejected,
                      groups=[[*k, n] for k,n in sorted(counts.items())])
        dst.with_suffix(".tmp").write_text(json.dumps(result, ensure_ascii=False))
        dst.with_suffix(".tmp").replace(dst)
        print(name, sum(counts.values()), flush=True)
    except (requests.RequestException, ValueError, zipfile.BadZipFile, ijson.JSONError) as exc:
        print(name, type(exc).__name__, flush=True)


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    index = requests.get(BASE + "/opendata/", timeout=40)
    index.raise_for_status()
    links = sorted(set(re.findall(r'href="(/media/opendata/[a-z0-9-]+\.geojson\.zip)"', index.text)))
    if not links:
        raise ValueError("No regional archives")
    (ROOT.parent / "links.json").write_text(json.dumps(links))
    with ThreadPoolExecutor(4) as workers:
        list(workers.map(collect, links))
