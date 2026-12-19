"""Deterministic registry validation and ranked evidence summary; no network access."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

TYPES = {"full_vin", "vin10", "vin11", "vin_pattern", "chassis_prefix", "type_approval", "model_catalog", "aggregate_catalog", "mixed"}
RIGHTS = {"permitted", "uncertain", "restricted"}
STATES = {"verified_documentation", "verified_sample", "measured_full", "lead_only"}
REQUIRED = {"source_id", "name", "publisher", "jurisdiction", "url", "identifier_type", "evidence_state", "rights", "has_individual_full_vin", "schema_fields", "verification", "novelty_priority", "next_step"}


def validate(data: Any) -> list[dict[str, Any]]:
    if not isinstance(data, dict) or data.get("schema_version") != "0.3":
        raise ValueError("schema_version must be 0.3")
    entries = data.get("sources")
    if not isinstance(entries, list):
        raise ValueError("sources must be a list")
    ids: set[str] = set()
    for i, item in enumerate(entries):
        if not isinstance(item, dict):
            raise ValueError(f"source {i}: expected object")
        missing = REQUIRED - item.keys()
        if missing:
            raise ValueError(f"source {i}: missing {sorted(missing)}")
        sid = item["source_id"]
        if not isinstance(sid, str) or not sid or sid in ids:
            raise ValueError(f"source {i}: duplicate or invalid source_id")
        ids.add(sid)
        if item["identifier_type"] not in TYPES or item["evidence_state"] not in STATES:
            raise ValueError(f"source {sid}: invalid evidence type/state")
        if not isinstance(item["url"], str) or not item["url"].startswith("https://"):
            raise ValueError(f"source {sid}: HTTPS URL required")
        rights = item["rights"]
        if not isinstance(rights, dict) or any(rights.get(k) not in RIGHTS for k in ("research", "training", "redistribution")):
            raise ValueError(f"source {sid}: rights statuses required")
        if item["has_individual_full_vin"] not in (True, False, None):
            raise ValueError(f"source {sid}: invalid full VIN evidence")
        if not isinstance(item["schema_fields"], list) or not all(isinstance(x, str) for x in item["schema_fields"]):
            raise ValueError(f"source {sid}: invalid schema_fields")
        if not isinstance(item["novelty_priority"], int) or not 0 <= item["novelty_priority"] <= 5:
            raise ValueError(f"source {sid}: novelty_priority must be 0..5")
        if not isinstance(item["verification"], dict) or not item["verification"].get("method"):
            raise ValueError(f"source {sid}: verification method required")
        if item["rights"]["training"] == "permitted" and not item.get("rights_evidence_url"):
            raise ValueError(f"source {sid}: permitted training requires rights evidence")
    return entries


def summarize(entries: list[dict[str, Any]]) -> dict[str, Any]:
    by_type: dict[str, int] = {}
    by_evidence: dict[str, int] = {}
    for item in entries:
        by_type[item["identifier_type"]] = by_type.get(item["identifier_type"], 0) + 1
        by_evidence[item["evidence_state"]] = by_evidence.get(item["evidence_state"], 0) + 1
    ranked = sorted(entries, key=lambda x: (-x["novelty_priority"], x["source_id"]))
    return {"source_count": len(entries), "by_identifier_type": dict(sorted(by_type.items())), "by_evidence_state": dict(sorted(by_evidence.items())), "training_rights_permitted_count": sum(x["rights"]["training"] == "permitted" for x in entries), "priority_order": [x["source_id"] for x in ranked]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("registry", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    entries = validate(json.loads(args.registry.read_text(encoding="utf-8")))
    result = json.dumps(summarize(entries), indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(result, encoding="utf-8")
    else:
        print(result, end="")


if __name__ == "__main__":
    main()
