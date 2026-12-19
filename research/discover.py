"""Inspect bounded public international listing archives, emit only headers and counts."""
import csv
import io
import json
import zipfile
from itertools import islice

import requests

SEARCH = {
    "CN": ("chinese cars", "otabekrazzoqov/chinese-used-cars-dataset"),
    "JP": ("japan used car", "digillex/japanese-used-car-auction-dataset"),
    "KR": ("korea used cars", "automarketapicom/south-korea-used-cars-encar-delisted"),
    "DE": ("germany used cars", "wspirat/germany-used-cars-dataset-2023"),
    "IN": ("india used cars", "sujay1844/used-car-prices"),
    "UA": ("ukraine cars", "antfarol/car-sale-advertisements"),
}


def sample(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if not names:
            return dict(error="No CSV")
        with z.open(names[0]) as f:
            data = f.read(262144).decode("utf-8-sig", errors="replace")
        reader = csv.reader(io.StringIO(data), delimiter=";" if data.splitlines()[0].count(";") > data.splitlines()[0].count(",") else ",")
        fields = next(reader)
        rows = list(islice(reader, 100))
        return dict(columns=fields, rows=len(rows), csv_files=len(names),
                    ragged=sum(len(x)!=len(fields) for x in rows))


def scan():
    base = "https://www.kaggle.com/api/v1/datasets/"
    for region, (term, ref) in SEARCH.items():
        result = dict(region=region, url="https://www.kaggle.com/datasets/"+ref)
        try:
            entries = requests.get(base+"list", params={"search":term}, timeout=20).json()
            meta = next(x for x in entries if x["ref"] == ref)
            rev = meta["currentVersionNumber"]
            result.update(revision=rev, license=meta["licenseName"], bytes=meta["totalBytes"],
                          evidence=meta["title"]+" / "+meta["subtitle"])
            with requests.get(base+"download/"+ref, params={"datasetVersionNumber":rev},
                              stream=True, timeout=30) as r:
                result["http"] = r.status_code
                r.raise_for_status()
                result.update(sample(r.raw.read(16000000)))
        except Exception as exc:
            result["error"] = type(exc).__name__
        yield result


if __name__ == "__main__":
    print(json.dumps(list(scan()), indent=2, ensure_ascii=False))
