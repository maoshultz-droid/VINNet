"""VIN intake. Only grouped technical labels and first ten characters persist."""
import csv
import hashlib
import io
import json
import re
import struct
import sys
import zipfile
import zlib
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import requests

from .catalog_storage import sha

ROOT = Path("data/staging/v6")
KAGGLE = "https://www.kaggle.com/api/v1/datasets/download/"
SOURCES = {
    "listings": (KAGGLE+"jpayne/852k-used-car-listings", "Vin Make Model Year"),
    "auction": (KAGGLE+"dominiklavcel/copart-and-iaai-car-auctions-dataset",
                "vin make model year engine_volume cylinders fuel_type transmission drive_type"),
    "spain": (KAGGLE+"anrodon/spain-car-registrations-microdata-2015-to-2024",
              "BASTIDOR_ITV MARCA_ITV MODELO_ITV COD_TIPO COD_PROPULSION_ITV CILINDRADA_ITV POTENCIA_ITV TARA PESO_MAX NUM_PLAZAS"),
    "ny": ("https://data.ny.gov/resource/vezn-fmmk.csv?$select=vin,make_code,model_name,model_year&$limit=250000",
           "vin make_code model_name model_year"),
}


def partial_csv(data):
    if data[:4]!=b"PK\x03\x04" or struct.unpack_from("<H",data,8)[0]!=8:
        raise ValueError("Expected deflated ZIP")
    n,m=struct.unpack_from("<HH",data,26)
    block=zlib.decompressobj(-15).decompress(data[30+n+m:], 1200<<20)
    return io.BytesIO(block[:block.rindex(b"\n")+1])


def clean(values):
    labels=tuple(x.strip().upper() for x in values)
    if any(len(x)>120 or re.search(r"[A-Z0-9]{17}|[0-9]{9}|@|https?://|�",x,re.I) for x in labels):
        return None
    return labels


def project(values):
    vin=values[0].strip().upper()
    if not re.fullmatch("[A-HJ-NPR-Z0-9]{17}",vin) or "XXXX" in vin or len(set(vin))<4:
        return None
    labels=clean(values[1:])
    if not labels:
        return None
    return (vin[:10],*labels),hashlib.sha256(vin.encode()).digest()


def build(key):
    ROOT.mkdir(parents=True,exist_ok=True)
    url, spec=SOURCES[key]
    fields=spec.split()
    limit=96<<20 if key=="spain" else 240<<20
    with requests.get(url,stream=True,timeout=120,headers={"Accept-Encoding":"identity"}) as response:
        response.raise_for_status()
        data=response.raw.read(limit,decode_content=True)
    print(key,"received",len(data),flush=True)
    if key=="spain":
        stream=partial_csv(data)
    elif key=="ny":
        stream=io.BytesIO(data)
    else:
        archive=zipfile.ZipFile(io.BytesIO(data))
        name={"listings":"tc20171021.csv","auction":"final_dataset.csv"}[key]
        stream=archive.open(name)
    groups,seen,rejected=Counter(),set(),Counter()
    csv.field_size_limit(2<<20)
    with io.TextIOWrapper(stream,encoding="utf-8-sig",errors="replace",newline="") as f:
        reader=csv.reader(f)
        header=next(reader)
        indices=[header.index(k) for k in fields]
        for row in reader:
            if len(row)!=len(header):
                rejected["width"]+=1
                continue
            value=project([row[i] for i in indices])
            if not value:
                rejected["screen"]+=1
                continue
            group,digest=value
            groups[group]+=1
            seen.add(digest)
    if not groups:
        raise ValueError("Empty projection")
    columns=["vin10","make","model",*fields[3:]]
    table=pa.table({**{name:pa.array([r[i] or None for r in groups],type=pa.string())
                       for i,name in enumerate(columns)},"occurrences":list(groups.values())})
    path=ROOT/(key+".parquet")
    pq.write_table(table,path,compression="zstd")
    result=dict(source=dict(url=url,fields=fields,bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),
                method={"spain":"96 MiB ZIP prefix, complete lines","ny":"first 250000 rows"}.get(key,name if key in ("listings","auction") else "CSV"),
                accepted=sum(groups.values()),unique_screened=len(seen),rejected=rejected),
                file=dict(rows=len(table),columns=table.column_names,bytes=path.stat().st_size,sha256=sha(path),
                          nonempty={k:len(table)-table[k].null_count for k in columns}))
    (ROOT/(key+".json")).write_text(json.dumps(result,indent=2))


if __name__=="__main__":
    build(sys.argv[1])
