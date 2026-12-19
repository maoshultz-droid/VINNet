"""Project power only for the existing UA development window."""

from .ua_refresh import (
    inputs,
    requests,
    io,
    zipfile,
    csv,
    pa,
    hashlib,
    duckdb,
    KIND,
    VALID,
)
from .technical_v24 import OUT


def project():
    entry = next(e for e in inputs() if e["year"] == 2026)
    response = requests.get(entry["url"], timeout=120)
    response.raise_for_status()
    if hashlib.sha256(response.content).hexdigest() != entry["sha256"]:
        raise ValueError("Archive revision changed")
    (member,) = entry["members"]
    cols = "VIN D_REG POWER_KWT KIND TOTAL_WEIGHT".split()
    OUT.mkdir(exist_ok=True, mode=0o700)
    with (
        zipfile.ZipFile(io.BytesIO(response.content)) as archive,
        archive.open(member["name"]) as f,
        duckdb.connect(config={"threads": 2}) as db,
    ):
        reader = csv.open_csv(
            f,
            read_options=csv.ReadOptions(
                encoding=member["encoding"], block_size=4194304
            ),
            parse_options=csv.ParseOptions(delimiter=";", newlines_in_values=True),
            convert_options=csv.ConvertOptions(
                include_columns=cols, column_types={k: pa.string() for k in cols}
            ),
        )
        db.register("incoming", reader)
        db.execute(f"""COPY (WITH src AS (SELECT upper(trim(VIN)) v,trim(KIND) kind,
        try_cast(TOTAL_WEIGHT AS double) kg, trim(POWER_KWT) raw_kw,
        try_strptime(trim(D_REG),['%d.%m.%y','%d.%m.%Y','%Y-%m-%d'])::date AS day FROM incoming)
        SELECT sha256(v) token,raw_kw,try_cast(replace(raw_kw,',','.') AS double) kw
        FROM src WHERE day BETWEEN '2026-02-01' AND '2026-05-31' AND ({KIND}) IN ('car','light_proxy') AND {VALID})
        TO '{OUT}/power.parquet' (FORMAT PARQUET)""")


if __name__ == "__main__":
    project()
