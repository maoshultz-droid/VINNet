"""US-only public pattern subset. No automatic use outside US context."""

from functools import lru_cache
from pathlib import Path
import re
import sqlite3

FILE = Path("data/processed/us.db")
FIELDS = {
    14: "Doors",
    34: "Series",
    109: "Trim2",
    110: "Series2",
    5: "BodyClass",
    9: "EngineCylinders",
    11: "DisplacementCC",
    12: "DisplacementCI",
    13: "DisplacementL",
    15: "DriveType",
    18: "EngineModel",
    24: "FuelTypePrimary",
    28: "Model",
    37: "TransmissionStyle",
    38: "Trim",
    63: "TransmissionSpeeds",
    71: "EngineHP",
}


@lru_cache(maxsize=32768)
def compile_key(key):
    if not re.fullmatch(r"(?:[A-Z0-9*|]|\[[A-Z0-9-]+\])+", key):
        return None
    try:
        return re.compile(
            "^" + key.replace("1-A", "1A").replace("|", r"\|").replace("*", ".")
        )
    except re.error:
        return None


def priority(item):
    lo, stamp, key, pid, _ = item
    return (
        -lo,
        tuple(-ord(c) for c in stamp.ljust(26, "0")),
        len(key.replace("*", "")),
        key.replace("[", "").replace("]", ""),
        pid,
    )


def choose(items):
    ranked = sorted(items, key=priority)
    if not ranked:
        return None
    first = ranked[0]
    if any(priority(r) == priority(first) and r[-1] != first[-1] for r in ranked[1:]):
        return None
    return first[-1]


class USRules:
    def __init__(self, path=FILE):
        self.db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)

    def checksum_exception(self, vin):
        import hashlib

        return bool(
            self.db.execute(
                "SELECT 1 FROM exceptions WHERE digest=?",
                (hashlib.sha256(vin.encode()).digest(),),
            ).fetchone()
        )

    def close(self):
        self.db.close()

    def decode(self, vin, year, market):
        if (
            market != "US"
            or year is None
            or not 1980 <= year <= 2027
            or len(vin) < 11
            or vin[2] == "9"
        ):
            return {}
        w = vin[:3]
        key = vin[3:8] + "|" + vin[9:17]
        matches = {}
        for lo, ts, k, pid, e, val in self.db.execute(
            """SELECT lo,stamp,k,id,e,val FROM link l JOIN rule r ON l.s=r.s
                WHERE l.w=? AND ? BETWEEN lo AND hi""",
            (w, year),
        ):
            pattern = compile_key(k)
            if pattern and pattern.match(key):
                matches.setdefault(e, []).append((lo, ts, k, pid, val))
        if not matches:
            return {}
        engine = choose(matches.get(18, []))
        if engine:
            for e, val, ts, pid in self.db.execute(
                "SELECT e,val,stamp,id FROM engine WHERE name=?",
                (engine.strip().upper(),),
            ):
                matches.setdefault(e, []).append((50, ts, "", pid, val))
        codes = {e: choose(items) for e, items in matches.items()}
        codes[29] = str(year)
        if codes.get(28):
            specs = {}
            for pid, is_key, e, value, stamp in self.db.execute(
                """
                SELECT pid,iskey,e,val,stamp FROM sm JOIN ss USING(s)
                JOIN tags USING(make,vehicle) JOIN sp USING(s) JOIN attrs USING(pid)
                LEFT JOIN sy USING(s) WHERE w=? AND model=? AND (y=? OR y IS NULL)
                """,
                (w, codes[28], year),
            ):
                specs.setdefault(pid, []).append((is_key, e, value, stamp))
            for pid, rows in specs.items():
                keys = [(e, v) for k, e, v, _ in rows if k]
                if keys and all(
                    str(codes.get(e, "")).casefold() == v.casefold() for e, v in keys
                ):
                    for k, e, v, stamp in rows:
                        if not k and e not in codes:
                            matches.setdefault(e, []).append((-100, stamp, "", pid, v))
        out = {}
        for e, items in matches.items():
            val = choose(items)
            if val in (None, "", r"\N"):
                continue
            if e in (5, 15, 24, 28, 37):
                row = self.db.execute(
                    "SELECT name FROM dictionary WHERE e=? AND id=?", (e, val)
                ).fetchone()
                if not row:
                    continue
                if e == 28:
                    brands = {
                        x[0]
                        for x in self.db.execute(
                            "SELECT brand FROM maker WHERE model=?", (val,)
                        )
                    }
                    if len(brands) == 1:
                        out["Make"] = brands.pop()
                val = row[0]
            out[FIELDS[e]] = val
        if "Model" not in out:
            brands = {
                x[0] for x in self.db.execute("SELECT brand FROM maker WHERE w=?", (w,))
            }
            if len(brands) == 1:
                out["Make"] = brands.pop()
        # Fixed constants from vpic.conversion, never evaluate source SQL.
        factors = {11: 1.0, 12: 16.387064, 13: 1000.0}
        sources = sorted(
            (priority(min(matches[e], key=priority))[:2], e)
            for e in factors
            if FIELDS[e] in out
        )
        for _, e in sources:
            try:
                cc = float(out[FIELDS[e]]) * factors[e]
            except ValueError:
                continue
            for target, factor in factors.items():
                out.setdefault(FIELDS[target], str(cc / factor))
        return out
