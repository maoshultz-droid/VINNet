"""UA research API with historical field reliability."""

import json
import duckdb
from .api_v11 import CATALOG, generation, prefix_of, main
from .confidence_v12 import OUT, Raw, bucket, estimate, FIELDS

GENERATIONS = {
    **CATALOG,
    "JETTA": [
        ("Jetta 1", 1979, 1984, "jetta-1-19791984-19640"),
        ("Jetta 2", 1984, 1992, "jetta-2-19841992-19643"),
    ],
    "SCIROCCO": [
        ("Scirocco 1", 1974, 1980, "scirocco-1-19741980-19647"),
        ("Scirocco 2", 1981, 1992, "scirocco-2-19811992-19651"),
        ("Scirocco 3", 2008, 2017, "scirocco-3-20082017-19654"),
    ],
    "SHARAN": [("Sharan 1", 1995, 2010, "sharan-1-19952010-19713")],
    "TOUAREG": [("Touareg 1", 2002, 2010, "touareg-1-20022010-19716")],
    "TOURAN": [("Touran 1", 2003, 2015, "touran-1-20032015-19719")],
    "CADDY": [("Caddy 1", 1982, 1992, "caddy-i-19821992-19678")],
}


class Decoder(Raw):
    def __init__(self):
        super().__init__()
        self.cal = json.loads((OUT / "confidence.json").read_text())
        with duckdb.connect() as db:
            self.profiles = {
                (f, c, fuel, cc): n
                for f, c, fuel, cc, n in db.execute(
                    f"SELECT * FROM '{OUT}/engines.parquet'"
                ).fetchall()
            }

    def decode(self, vin, year=None):
        r = super().decode(vin, year)
        p = prefix_of(vin)
        key = p[:8], p[9]
        group = bucket(self.counts[key])
        r["version"] = "1.2"
        r["generation_hint"], r["generation_source"] = generation(
            r["make"], r["model"], year, GENERATIONS
        )
        r["engine_profile_support"] = self.profiles.get((*key, r["fuel"], r["cc"]))
        r["confidence"] = {
            field: estimate(self.cal[field], group) if r.get(field) is not None else None
            for field in FIELDS
        }
        r["confidence"].update(generation_hint=None, engine_code=None)
        r["year_status"] = "experimental" if r.get("manufacture_year") else "unknown"
        return r


if __name__ == "__main__":
    main(Decoder)
