"""Bounded, aggregate-only inspection of an explicitly approved CSV URL.

No raw records or identifiers are written to disk or stdout. Requires HTTPS
and a registry source entry with an exact `sample_url`.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from urllib.request import Request, urlopen

from research.source_registry_v03 import validate

NULL_TOKENS = {"", "[c]", "[x]", "[z]", "null", "none", "n/a"}


def summarize_csv_prefix(data: bytes, expected_columns: list[str], max_rows: int = 100) -> dict:
    if not isinstance(data, bytes) or max_rows <= 0:
        raise ValueError("data must be bytes and max_rows positive")
    last_line = data.rfind(b"\n")
    if last_line < 0:
        raise ValueError("no complete CSV header line")
    prefix = data[: last_line + 1]
    try:
        rows = csv.reader(io.StringIO(prefix.decode("utf-8-sig"), newline=""), strict=True)
        header = next(rows)
    except (UnicodeError, csv.Error, StopIteration) as exc:
        raise ValueError("cannot read CSV header") from exc
    if not header or len(header) != len(set(header)):
        raise ValueError("empty or duplicate CSV columns")
    nonempty = {column: 0 for column in header}
    suppressed = {column: 0 for column in header}
    row_count = 0
    for row in rows:
        if row_count >= max_rows:
            break
        if len(row) != len(header):
            raise ValueError("CSV row width does not match header")
        for column, value in zip(header, row):
            token = value.strip().casefold()
            if token not in NULL_TOKENS:
                nonempty[column] += 1
            if token in {"[c]", "[x]", "[z]"}:
                suppressed[column] += 1
        row_count += 1
    return {
        "sample_rows": row_count,
        "sample_is_full_dataset": False,
        "sample_method": "first complete CSV rows from bounded HTTP prefix; nonrandom",
        "column_names": header,
        "expected_columns_present": sorted(set(expected_columns) & set(header)),
        "expected_columns_missing": sorted(set(expected_columns) - set(header)),
        "nonempty_by_column": nonempty,
        "suppressed_by_column": suppressed,
        "sample_prefix_sha256": hashlib.sha256(prefix).hexdigest(),
        "sample_complete_bytes": len(prefix),
    }


def fetch_bounded_prefix(url: str, max_bytes: int = 1024 * 1024) -> tuple[bytes, int]:
    if not url.startswith("https://") or not 1024 <= max_bytes <= 4 * 1024 * 1024:
        raise ValueError("HTTPS and 1 KiB..4 MiB limit required")
    req = Request(url, headers={"Range": f"bytes=0-{max_bytes - 1}", "User-Agent": "VINNet-Research/0.3 research CSV audit"})
    with urlopen(req, timeout=25) as response:
        if response.status not in {200, 206}:
            raise ValueError(f"unexpected HTTP response: {response.status}")
        data = response.read(max_bytes)
        return data, response.status


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=Path("research/source_registry_v03.json"))
    parser.add_argument("--source", required=True)
    parser.add_argument("--max-bytes", type=int, default=1024 * 1024)
    parser.add_argument("--max-rows", type=int, default=100)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    entries = validate(json.loads(args.registry.read_text(encoding="utf-8")))
    entry = next((x for x in entries if x["source_id"] == args.source), None)
    if not entry or not entry.get("sample_url"):
        parser.error("source not present or no verified sample_url")
    data, status = fetch_bounded_prefix(entry["sample_url"], args.max_bytes)
    result = summarize_csv_prefix(data, entry["schema_fields"], args.max_rows)
    result.update({"source_id": entry["source_id"], "http_status": status, "bytes_fetched": len(data), "full_download": False})
    result_text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(result_text, encoding="utf-8")
    else:
        print(result_text, end="")


if __name__ == "__main__":
    main()
