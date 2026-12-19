"""Extract technical observations from trusted local snapshots for private review."""

from pathlib import Path
import zipfile
import openpyxl
import pyarrow as pa
import pyarrow.parquet as pq
from .positions_v26 import OUT
from .markets_v13 import PINS, RAW
from .catalog_storage import sha
from .us_import import public, compile_key, SHA


def epa():
    fields = {
        0: "model_year",
        3: "make",
        4: "model",
        7: "litres",
        10: "hp",
        11: "cylinders_rotors",
        12: "engine",
        14: "transmission",
        15: "gears",
        18: "drive",
        22: "axle_ratio",
    }
    records = []
    for i in range(8):
        name = f"epa{i}"
        path = RAW / name
        if sha(path) != PINS[name][1]:
            raise ValueError(name)
        with path.open("rb") as f:
            book = openpyxl.load_workbook(f, read_only=True, data_only=True)
            it = book.active.iter_rows(max_col=23, values_only=True)
            header = next(it)
            if (
                header[18] != "Drive System Description"
                or header[22] != "Axle Ratio"
                or header[12] != "Engine Code"
            ):
                raise ValueError("EPA schema drift")
            for row in it:
                if row[3] and row[4] and str(row[0]) == str(2027 - i):
                    records.append(
                        {
                            key: str(row[j]).strip() if row[j] is not None else None
                            for j, key in fields.items()
                        }
                    )
            book.close()
    if len(records) != 33525:
        raise ValueError(len(records))
    pq.write_table(pa.Table.from_pylist(records), OUT / "epa.parquet")


def vpic():
    path = Path("data/raw/v.zip")
    if sha(path) != SHA:
        raise ValueError("NHTSA digest mismatch")
    codes = {
        "31": "city",
        "77": "state",
        "76": "company",
        "75": "country",
        "135": "turbo",
    }
    lookup = {"country": {}, "turbo": {}}
    wmis = {}
    eligible = set()
    links = []
    rules = []
    table = None
    with zipfile.ZipFile(path) as z, z.open(z.namelist()[0]) as f:
        for line in f:
            if line.startswith(b"COPY vpic."):
                table = line.split()[1].decode().split(".")[1]
            elif line.startswith(b"\\."):
                table = None
            elif table in (
                "wmi",
                "wmi_vinschema",
                "vinschema",
                "pattern",
                "country",
                "turbo",
            ):
                r = line.decode().rstrip("\r\n").split("\t")
                if table in lookup:
                    lookup[table][r[0]] = r[1]
                elif table == "wmi" and public(r[8]):
                    wmis[r[0]] = r[1]
                elif table == "vinschema" and r[5] != "t":
                    eligible.add(r[0])
                elif table == "wmi_vinschema" and r[3].isdigit():
                    links.append(r[1:5])
                elif (
                    table == "pattern"
                    and r[3] in codes
                    and r[4] != r"\N"
                    and compile_key(r[2]) is not None
                ):
                    rules.append((r[1], r[2], codes[r[3]], r[4]))
    links = [
        dict(
            wmi=wmis[w],
            schema_id=s,
            first_year=int(lo),
            last_year=int(hi) if hi.isdigit() else None,
        )
        for w, s, lo, hi in links
        if w in wmis and s in eligible
    ]
    active = {r["schema_id"] for r in links}
    records = [
        dict(
            schema_id=s,
            pattern=k,
            attribute=a,
            raw_value=v,
            decoded=lookup[a].get(v) if a in lookup else v,
        )
        for s, k, a, v in rules
        if s in active
    ]
    for name, items in [("rules", records), ("links", links)]:
        pq.write_table(pa.Table.from_pylist(items), OUT / (name + ".parquet"))
    print(len(records), len(links), lookup["turbo"], flush=True)


if __name__ == "__main__":
    OUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    vpic()
    epa()
