"""Optional read-only descriptor tables for the single inference worker."""

from collections import Counter
from contextvars import ContextVar
from functools import lru_cache
from hashlib import sha256
import json
import sqlite3

from .stage_runtime import ROOT, ARTIFACTS

ACTIVE = ContextVar("runtime_index", default=None)
NAME = "descriptor-v1.sqlite"


def fingerprint(root):
    digest = sha256()
    for folder, names in ARTIFACTS.items():
        for name in names.split():
            digest.update(sha256((root / folder / name).read_bytes()).digest())
    return digest.hexdigest()


def key(value):
    return json.dumps(value, separators=(",", ":"))


class Table:
    def __init__(self, db, name):
        self.get = lru_cache(maxsize=256)(self._get)
        self.db, self.name = db, name

    def _get(self, descriptor):
        row = self.db.execute(
            "SELECT v FROM entries WHERE t=? AND k=?", (self.name, key(descriptor))
        ).fetchone()
        if row is None:
            return None
        total, best, items = json.loads(row[0])
        return total, tuple(best), Counter({tuple(pair): n for pair, n in items})

    def __contains__(self, descriptor):
        return self.get(descriptor) is not None


def table(name, build):
    db = ACTIVE.get()
    return build() if db is None else Table(db, name)


def connect(root=ROOT):
    path = root / NAME
    if not path.exists():
        return None
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        if db.execute("SELECT digest FROM metadata").fetchone() != (fingerprint(root),):
            raise ValueError("Rebuild the descriptor index for these artifacts")
        return db
    except Exception:
        db.close()
        raise


def write(db, name, mapping):
    db.executemany(
        "INSERT INTO entries VALUES (?,?,?)",
        (
            (name, key(k), key((n, best, list(counts.items()))))
            for k, (n, best, counts) in mapping.items()
        ),
    )


def build():
    import duckdb
    from .technical_v11 import base, lookup
    from .year_v13 import index, records

    dest = ROOT / NAME
    temp = dest.with_suffix(".tmp")
    temp.touch(exist_ok=False, mode=0o600)
    db = sqlite3.connect(temp)
    try:
        db.execute(
            "CREATE TABLE entries(t TEXT,k TEXT,v TEXT,PRIMARY KEY(t,k)) WITHOUT ROWID"
        )
        db.execute("CREATE TABLE metadata(digest TEXT)")
        db.execute("INSERT INTO metadata VALUES (?)", (fingerprint(ROOT),))
        write(db, "train", base.index(base.read("train")))

        def combined():
            return list(base.read("train")) + list(base.read("fit"))

        write(db, "refresh", base.index(combined()))
        write(db, "stack", index(combined()))
        with duckdb.connect() as source:
            for field in ("fuel", "cc"):
                write(db, field, lookup(source, field))
            write(db, "year", index(records(source, 0) + records(source, 1)))
        db.commit()
    finally:
        db.close()
    temp.replace(dest)


if __name__ == "__main__":
    build()
