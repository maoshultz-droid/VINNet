"""VINNet catalog v1. Matching labels never establishes fitted equipment."""

import hashlib
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

VERSION = "1"
BRANDS = {
    "VW": "VOLKSWAGEN",
    "ФОЛЬКСВАГЕН": "VOLKSWAGEN",
    "ШКОДА": "SKODA",
    "ŠKODA": "SKODA",
    "МЕРСЕДЕС-БЕНЦ": "MERCEDES-BENZ",
    "MERCEDES BENZ": "MERCEDES-BENZ",
    "ТОЙОТА": "TOYOTA",
    "БМВ": "BMW",
    "РЕНО": "RENAULT",
    "ФОРД": "FORD",
    "VAZ": "ВАЗ",
    "GAZ": "ГАЗ",
    "ZAZ": "ЗАЗ",
    "UAZ": "УАЗ",
    "SSANGYONG": "SSANG YONG",
}
MODELS = {
    "VOLKSWAGEN": {"ГОЛЬФ": "GOLF", "ПАССАТ": "PASSAT"},
    "BMW": {
        "750 LI": "750LI",
        "M 550D": "M550D",
        "525 TDS": "525TDS",
        "740 D": "740D",
        "325 TD": "325TD",
    },
    "TOYOTA": {"RAV4": "RAV-4", "RAV 4": "RAV-4"},
    "DODGE": {"RAM-1500": "RAM 1500"},
    "HONDA": {"CRV": "CR-V", "CR V": "CR-V"},
    "MAZDA": {"CX5": "CX-5", "CX 5": "CX-5"},
    "CHRYSLER": {"LE BARON": "LEBARON"},
}
LEVELS = {
    "make": None,
    "model": "make",
    "generation": "model",
    "facelift": "generation",
    "variant": "generation",
}


def clean(x):
    return " ".join(unicodedata.normalize("NFKC", x).upper().split())


def canonical(brand, model):
    name = clean(brand)
    name = BRANDS.get(name, name)
    label = clean(model)
    return name, MODELS.get(name, {}).get(label, label)


def stable(level, parent, label):
    if (
        level not in LEVELS
        or (parent.split(":")[0] if parent else None) != LEVELS[level]
    ):
        raise ValueError("Invalid parent")
    if not clean(label):
        raise ValueError("Empty catalog name")
    digest = hashlib.sha256(
        json.dumps([VERSION, parent, clean(label)], ensure_ascii=False).encode()
    ).hexdigest()
    return level + ":" + digest[:24]


def pair(brand, model):
    brand, model = canonical(brand, model)
    b = stable("make", None, brand)
    return b, stable("model", b, model)


def compatible(spec, known):
    return all(
        spec.get(k) is None or v is None or spec[k] == v for k, v in known.items()
    )


def compact(label):
    return re.sub(r"[ .-]", "", clean(label))


class Catalog:
    def __init__(self, path):
        self.db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
        if self.db.execute("PRAGMA user_version").fetchone()[0] != int(VERSION):
            self.db.close()
            raise ValueError("Wrong catalog version")

    def close(self):
        self.db.close()

    def resolve(self, brand, model):
        if not brand or not model or not clean(brand) or not clean(model):
            return None
        b, m = pair(brand, model)
        row = self.db.execute("SELECT label FROM node WHERE id=?", (m,)).fetchone()
        if row:
            return dict(id=m, model=row[0], method="canonical")
        if "." in model or not any(c.isalpha() for c in model):
            return None
        candidates = self.db.execute(
            "SELECT id,label FROM node WHERE parent=? AND compact=?",
            (b, compact(model)),
        ).fetchall()
        if len(candidates) == 1 and "." not in candidates[0][1]:
            return dict(
                id=candidates[0][0], model=candidates[0][1], method="unique_format"
            )
        return None

    def candidates(self, brand, model, year, **known):
        match = self.resolve(brand, model)
        if not match or not year:
            return []
        out = []
        for gid, label, source, start, end in self.db.execute(
            'SELECT id,label,source,start,end FROM node WHERE parent=? AND level=? AND ? BETWEEN start AND end',
            (match["id"], "generation", year),
        ):
            options = []
            for vid, raw in self.db.execute(
                'SELECT id,spec FROM node WHERE parent=? AND level=? AND ? BETWEEN start AND end',
                (gid, "variant", year),
            ):
                attrs = json.loads(raw)
                if compatible(attrs, known):
                    options.append(dict(id=vid, attributes=attrs))
            updates = [
                dict(id=uid, label=label, year=lo)
                for uid, label, lo in self.db.execute(
                    "SELECT id,label,start FROM node WHERE parent=? AND level='facelift' AND ? BETWEEN start AND end",
                    (gid, year),
                )
            ]
            out.append(
                dict(
                    facelift_examples=updates,
                    id=gid,
                    generation=label,
                    source=source,
                    interval=[start, end],
                    compatible_examples=options,
                )
            )
        return sorted(out, key=lambda item: item["interval"])


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("make")
    parser.add_argument("model")
    parser.add_argument("--year", type=int)
    parser.add_argument("--db", type=Path, default=Path("data/processed/catalog.db"))
    args = parser.parse_args()
    catalog = Catalog(args.db)
    try:
        print(
            json.dumps(
                dict(
                    match=catalog.resolve(args.make, args.model),
                    generation_candidates=catalog.candidates(
                        args.make, args.model, args.year
                    ),
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
    finally:
        catalog.close()


if __name__ == "__main__":
    main()
