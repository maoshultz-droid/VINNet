"""VIN10 only. Discard all nontechnical fields and the serial suffix."""

from collections import Counter
import csv, hashlib, io, json, re, sys, zipfile
from pathlib import Path
import requests
import pyarrow.parquet as pq
from .intake_v04 import review_dir, grouped, upload
from .prefix_v06 import KAGGLE, clean, sha, SOURCES, partial_csv

OUT = review_dir("v14")
NY = "https://data.ny.gov/resource/"
FIELDS = {
    "copart": "vin make modelGroup year trim engine transmission fuelType bodyStyle modelDetail",
    "iaai": "vin make model year series engine transmission fuelType bodyStyle",
    "usa": "vin brand model year",
    "dmv": "vin make model_year body_type fuel_type",
    "inspection": "vin make_code model_name model_year fuel_type vehicle_transmission_type hybrid",
}
URLS = {k: KAGGLE + "rebrowser/" + k + "-dataset" for k in ("iaai", "copart")}
URLS["usa"] = KAGGLE + "doaaalsenani/usa-cers-dataset"
for k, resource in [("dmv", "w4pv-hbkt"), ("inspection", "vezn-fmmk")]:
    URLS[k] = (
        NY + resource + ".csv?$select=" + ",".join(FIELDS[k].split()) + "&$limit=500000"
    )
COLUMNS = {
    "copart": "vin10 make model year grade engine transmission fuel body detail",
    "iaai": "vin10 make model year grade engine transmission fuel body",
    "usa": "vin10 make model year",
    "dmv": "vin10 make year body fuel",
    "inspection": "vin10 make model year fuel transmission hybrid",
}


URLS["es"], FIELDS["es"] = SOURCES["spain"]
COLUMNS["es"] = "vin10 make model type propulsion cc power tare max_weight seats"


def project(values):
    v = values[0].strip().upper()
    if (
        not re.fullmatch("[A-HJ-NPR-Z0-9]{10}[A-HJ-NPR-Z0-9*]{7}", v)
        or "XXXX" in v[:10]
        or len(set(v[:10])) < 4
    ):
        return None
    labels = clean(values[1:])
    if not labels or not labels[0]:
        return None
    return (v[:10], *labels)


def build(k):
    OUT.mkdir(parents=True, exist_ok=True)
    url = URLS[k]
    with requests.get(url, stream=True, timeout=120) as response:
        response.raise_for_status()
        limit = (192 if k == "es" else 100) << 20
        data = response.raw.read(limit, decode_content=True)
        if k != "es" and len(data) >= limit:
            raise ValueError("Response too large")
    groups = Counter()
    rejected = 0
    stream = io.BytesIO(data)
    if k == "es":
        old = json.loads(Path("research/reports/data/v06-receipt.json").read_text())[
            "manifest"
        ]["sources"]["spain"]
        if hashlib.sha256(data[: 96 << 20]).hexdigest() != old["sha256"]:
            raise ValueError("Spanish archive changed")
        offset = len(partial_csv(data[: 96 << 20]).getbuffer())
        stream = partial_csv(data)
        header = stream.readline()
        stream.seek(offset)
        stream = io.BytesIO(header + stream.read())
        names = [None]
    elif url.startswith(KAGGLE):
        archive = zipfile.ZipFile(stream)
        names = sorted(name for name in archive.namelist() if name.endswith(".csv"))
    else:
        names = [None]
    for name in names:
        with io.TextIOWrapper(
            archive.open(name) if name else stream, encoding="utf-8-sig", newline=""
        ) as src:
            rd = csv.reader(src)
            header = next(rd)
            if FIELDS[k].split()[0] not in header:
                continue
            idx = [header.index(field) for field in FIELDS[k].split()]
            for row in rd:
                item = None
                if len(row) == len(header):
                    if k in ("copart", "iaai"):
                        item = clean([row[i] for i in idx[1:]])
                        if item and not all(item[:2]):
                            item = None
                    else:
                        item = project([row[i] for i in idx])
                if item:
                    groups[item] += 1
                else:
                    rejected += 1
    print(k, len(groups), groups.total(), rejected, flush=True)
    if not groups:
        raise ValueError("No accepted records")
    table = grouped(COLUMNS[k].split()[int(k in ("copart", "iaai")) :], groups)
    path = OUT / (k + ".parquet")
    pq.write_table(table, path, compression="zstd")
    report = dict(
        source=dict(
            url=url,
            sha256=hashlib.sha256(data).hexdigest(),
            accepted=groups.total(),
            rejected=rejected,
            fields=FIELDS[k].split()[int(k in ("copart", "iaai")) :],
        ),
        file=dict(sha256=sha(path), columns=table.column_names, rows=len(table)),
    )
    (OUT / (k + ".json")).write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    for k in sys.argv[1:]:
        build(k)
