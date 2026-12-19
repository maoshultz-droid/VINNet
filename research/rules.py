"""Train local aggregate rules only from the R06 manifest."""
import hashlib
import json
import sqlite3
from collections import Counter,defaultdict
from pathlib import Path

import pyarrow.parquet as pq

from .offline import ROOT,FIELDS,field


def generate(rows):
    counts = defaultdict(Counter)
    for row in rows:
        if row["group"] != "train":
            continue
        for k in FIELDS:
            if row[k]:
                counts[row["family"],k][row[k]] += 1
                if k == "make":
                    counts[row["family"][:3],k][row[k]] += 1
    for (prefix,k),c in sorted(counts.items()):
        label,n = c.most_common(1)[0]
        if c.total() >= 5 and n/c.total() >= .95:
            payload = field(label,f"UA-MVS 2025 prefix {len(prefix)}",
                            [x for x,_ in c.most_common(4)[1:]],c.total(),n/c.total())
            yield prefix,k,json.dumps(payload,ensure_ascii=False)


def build():
    path = ROOT/"split.parquet"
    if hashlib.sha256(path.read_bytes()).hexdigest() != json.loads(
            Path("research/reports/R06.json").read_text())["sha256"]:
        raise ValueError("unapproved training manifest")
    with sqlite3.connect(ROOT/"rules.db") as db:
        db.execute("DROP TABLE IF EXISTS rules")
        db.execute("CREATE TABLE rules(mask TEXT,field TEXT,payload TEXT,PRIMARY KEY(mask,field)) WITHOUT ROWID")
        db.executemany("INSERT INTO rules VALUES(?,?,?)",generate(pq.read_table(path).to_pylist()))
        print(db.execute("SELECT field,length(mask),count(*) FROM rules GROUP BY 1,2").fetchall())


if __name__ == "__main__":
    build()
