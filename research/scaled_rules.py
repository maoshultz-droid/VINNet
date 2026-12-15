"""Build separate local R10 artifacts without modifying the v0.1 baseline."""

import json
import shutil
import sqlite3

from .learning import OUT, REPORT, connect, estimate, one
from .offline import field


def build(percent):
    db = connect()
    db.execute(f"CREATE VIEW training AS SELECT * FROM '{OUT}/train.parquet'")
    total = one(db, "SELECT count(*) FROM training")
    if total != 4200463 or percent not in (95, 98):
        raise ValueError("Unexpected cohort or threshold")
    estimate(db, total)
    root = OUT / f"model{percent}"
    root.mkdir(exist_ok=True)
    shutil.copyfile(OUT.parent / "wmi.db", root / "wmi.db")
    tmp = root / "new.db"
    shutil.copyfile(OUT.parent / "rules.db", tmp)
    con = sqlite3.connect(tmp)
    try:
        with con:
            con.execute("DELETE FROM rules WHERE field IN ('make','model')")
            for table, name, cut in [
                ("brand", "make", 95),
                ("variant", "model", percent),
                ("fallback", "make", 95),
            ]:
                rows = db.execute(f"""SELECT prefix,label,support,agreement FROM {table}
                    WHERE agreement >= {cut}/100.0 ORDER BY prefix""").fetchall()
                con.executemany(
                    "INSERT INTO rules VALUES(?,?,?)",
                    (
                        (
                            p,
                            name,
                            json.dumps(
                                field(
                                    label,
                                    f"UA-MVS 2021-24 prefix {len(p)}",
                                    support=n,
                                    share=share,
                                ),
                                ensure_ascii=False,
                            ),
                        )
                        for p, label, n, share in rows
                    ),
                )
        con.execute("VACUUM")
    finally:
        con.close()
    tmp.replace(root / "rules.db")
    print(root, (root / "rules.db").stat().st_size)


if __name__ == "__main__":
    build(95)
    build(json.loads((REPORT / "R10-threshold.json").read_text())["selected"])
