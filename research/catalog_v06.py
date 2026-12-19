"""Secondary markets with no usable VIN field. Retain only technical tuples."""
import csv
import hashlib
import io
import json
import zipfile
from collections import Counter
import sys

import pyarrow.parquet as pq
import requests

from .prefix_v06 import ROOT, KAGGLE, clean, sha
from .intake_v04 import grouped

CATALOGS = {
    "au": ("nelgiriyewithana/australian-vehicle-prices",
           "Brand|Model|Year|Transmission|Engine|DriveType|FuelType|CylindersinEngine|BodyType|Doors|Seats"),
    "ae": ("alikalwar/uae-used-car-prices-and-features-10k-listings",
           "Make|Model|Year|Body Type|Cylinders|Transmission|Fuel Type"),
    "ar": ("francrubio/argentina-dnrpa-inscrip-iniciales-autos",
           "automotor_marca_descripcion|automotor_modelo_descripcion|automotor_anio_modelo|automotor_tipo_descripcion|automotor_origen")
}


def build(key):
    ROOT.mkdir(parents=True, exist_ok=True)
    ref, spec = CATALOGS[key]
    fields = spec.split("|")
    url = KAGGLE+ref
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    counts = Counter()
    rejected = 0
    with zipfile.ZipFile(io.BytesIO(r.content)) as archive:
        files = [n for n in archive.namelist() if n.lower().endswith(".csv")]
        for member in files:
            with archive.open(member) as raw, io.TextIOWrapper(raw,encoding="utf-8-sig",errors="replace",newline="") as f:
                reader = csv.reader(f)
                header = next(reader)
                indices = [header.index(field) for field in fields]
                for row in reader:
                    if len(row)!=len(header):
                        rejected+=1
                        continue
                    labels = clean([row[i] for i in indices])
                    if labels and all(labels[:2]):
                        counts[labels]+=1
                    else:
                        rejected+=1
    table = grouped(["make","model",*fields[2:]],counts)
    path = ROOT/(key+".parquet")
    pq.write_table(table,path,compression="zstd")
    result = dict(source=dict(url=url, fields=fields, bytes=len(r.content),sha256=hashlib.sha256(r.content).hexdigest(),
                              method="CSV members",members=len(files),accepted=sum(counts.values()),rejected=rejected),
                  file=dict(rows=len(table),columns=table.column_names,bytes=path.stat().st_size,sha256=sha(path),
                            nonempty={k:len(table)-table[k].null_count for k in table.column_names}))
    (ROOT/(key+".json")).write_text(json.dumps(result,indent=2))


if __name__=="__main__":
    build(sys.argv[1])
