"""Unified offline UA API. Use trusted local artifacts only."""

import json
import re
import sys
import duckdb
import joblib
import numpy as np
from catboost import CatBoostClassifier
from . import runtime_index
from .catalog_build import GOLF, VW
from .decode_v10 import Decoder as Previous
from .technical_v11 import OUT, base, lookup
from .specialists_v11 import generate

CATALOG = {
    "GOLF": [
        (f"Golf {i}", start, end, f"golf-{i}-{start}{end}-{article}")
        for i, start, end, article in GOLF
    ]
    + [("Golf 7", 2012, 2019, "golf-7-20122019-20035")],
    "PASSAT": [
        ("Passat B1", 1973, 1980, "passat-b1-19731980-19534"),
        ("Passat B2", 1980, 1988, "passat-b2-19801988-19537"),
        ("Passat B3", 1988, 1993, "passat-b3-19881993-19540"),
        ("Passat B4", 1993, 1997, "passat-b4-19931997-19543"),
        ("Passat B5", 1996, 2005, "passat-b5-19962005-19546"),
        ("Passat B6", 2005, 2010, "passat-b6-20052010-19549"),
        ("Passat B7", 2010, 2014, "passat-b7-20102014-20036"),
    ],
    "POLO": [
        ("Polo 1", 1975, 1981, "polo-1-1975-1981-19070"),
        ("Polo 2", 1981, 1994, "polo-2-19811994-19143"),
        ("Polo 3", 1994, 2001, "polo-3-19942001-19147"),
        ("Polo 4", 2001, 2009, "polo-iv-20012009-19150"),
        ("Polo 5", 2009, 2017, "polo-5-20092017-20044"),
    ],
}


def generation(make, model, year, catalog=CATALOG):
    if make != "VOLKSWAGEN" or type(year) != int:
        return None, None
    entries = catalog.get(model, [])
    matches = [
        (name, VW + slug) for name, start, end, slug in entries if start <= year <= end
    ]
    if len(matches) == 1 and year < entries[-1][2]:
        return matches[0]
    return None, None


def prefix_of(vin):
    if (
        not isinstance(vin, str)
        or not vin.isascii()
        or not re.fullmatch("[A-HJ-NPR-Z0-9]{10}(?:[A-HJ-NPR-Z0-9]{7})?", vin.upper())
    ):
        raise ValueError("Expected VIN10 or VIN17")
    return vin[:10].upper()


def best(table, model, cutoff, prefix, options=base.candidates):
    candidates = list(options(table, prefix[:8], prefix[9], True))
    if candidates:
        labels, x = zip(*candidates)
        p = model.predict_proba(np.asarray(x, dtype=np.float32), thread_count=1)[:, 1]
        i = int(p.argmax())
        if p[i] >= cutoff:
            return labels[i][1]
    return None


class Decoder:
    def __init__(self):
        self.previous = Previous()
        self.cutoff = json.loads((OUT / "specialist_policy.json").read_text())["cutoff"]
        self.specialists = (
            joblib.load(OUT / "specialists.pkl") if self.cutoff <= 1 else {}
        )
        self.technical = {}
        policy = json.loads((OUT / "tech_policy.json").read_text())
        with duckdb.connect() as db:
            for field in ("fuel", "cc"):
                model = CatBoostClassifier().load_model(str(OUT / (field + ".cbm")))
                self.technical[field] = (
                    runtime_index.table(field, lambda: lookup(db, field)),
                    model,
                    policy[field]["cutoff"],
                )

    def decode(self, vin, year=None):
        prefix = prefix_of(vin)
        if year is not None and (type(year) != int or not 1886 <= year <= 2100):
            raise ValueError("Expected integer manufacture year")
        result = self.previous.decode(prefix)
        make = result["make"]
        if result["model"] is None and make in self.specialists:
            result["model"] = best(
                *self.specialists[make], self.cutoff, prefix, generate
            )
        for field, args in self.technical.items():
            result[field] = best(*args, prefix)
        result["generation_hint"], result["generation_source"] = generation(
            make, result["model"], year
        )
        return dict(version="1.1", market="UA", **result)


def main(decoder_class=Decoder):
    decoder = decoder_class()
    for line in sys.stdin:
        try:
            item = json.loads(line)
            if not isinstance(item, dict):
                raise ValueError
            result = decoder.decode(item.get("vin"), item.get("year"))
        except ValueError:
            result = {"error": "invalid request"}
        print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
