"""Inventory and pin public Ukrainian MVS ZIPs without extracting raw rows."""

import csv
import hashlib
import json
import zipfile
from pathlib import Path

import requests

from .registry import BASE

ROOT = Path("data/raw/r10")
PIN = Path("research/reports/R10-archives.json")


def local(entry):
    year = entry["year"]
    if year in (2025, 2026):
        return ROOT.parent / f"reestrTZ{year}.zip"
    return ROOT / (entry["id"] + ".zip")


def fetch(entry):
    path = local(entry)
    if not path.exists():
        tmp = path.with_suffix(".part")
        with requests.get(entry["url"], stream=True, timeout=90) as r:
            r.raise_for_status()
            with tmp.open("wb") as out:
                for block in r.iter_content(262144):
                    out.write(block)
        if tmp.stat().st_size != entry["bytes"]:
            raise ValueError(entry["id"])
        tmp.replace(path)
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if entry.get("sha256", digest) != digest:
        raise ValueError("snapshot mismatch")
    entry["sha256"] = digest
    members = []
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            with z.open(info) as f:
                lines = [f.readline() for _ in range(100)]
            try:
                b"".join(lines).decode("utf-8-sig")
                enc = "utf-8-sig"
            except UnicodeDecodeError:
                enc = "cp1251"
            fields = next(csv.reader([lines[0].decode(enc)], delimiter=";"))
            members.append(dict(name=info.filename, encoding=enc, columns=fields))
    entry["members"] = members
    print(
        entry["id"][:8],
        entry["year"],
        [(m["name"], m["encoding"], len(m["columns"])) for m in members],
        flush=True,
    )


def inventory():
    ROOT.mkdir(parents=True, exist_ok=True)
    if PIN.exists():
        entries = json.loads(PIN.read_text())
    else:
        r = requests.get(
            "https://data.gov.ua/api/3/action/package_show",
            params={"id": BASE.split("/")[-1]},
            timeout=30,
        )
        r.raise_for_status()
        meta = r.json()["result"]
        entries = [
            dict(
                year=int(a["name"][-4:]),
                id=a["id"],
                url=a["url"],
                bytes=a["size"],
                modified=a["last_modified"],
                license=meta["license_title"],
            )
            for a in meta["resources"]
        ]
    for entry in sorted(entries, key=lambda x: -x["year"]):
        fetch(entry)
        (ROOT / "inventory.json").write_text(
            json.dumps(entries, ensure_ascii=False, indent=2) + "\n"
        )


if __name__ == "__main__":
    inventory()
