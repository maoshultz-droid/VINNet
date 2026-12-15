"""Standard library only. Prefix rules never read a serial suffix."""

import json
import sqlite3
from pathlib import Path


def predict(tables, family):
    for mask, choices in tables.items():
        key = "".join(family[int(i) - 1] for i in mask)
        if key in choices:
            return choices[key], mask
    return (None, None, None), None


def load_rules(path):
    with sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True) as con:
        return {
            k: json.loads(v) for k, v in con.execute("SELECT wmi,payload FROM rules")
        }


def bucket(prediction):
    (label, n, share), mask = prediction
    if label is None:
        return "unknown"
    kind = "WMI" if not mask else ("exact" if mask == "45678" else "backoff")
    support = sum(n >= x for x in (10, 30, 100, 500))
    strength = sum(share >= x for x in (0.97, 0.98, 0.99, 1.0))
    return f"{kind}/{support}/{strength}"


def infer(lookup, family, allowed=None):
    tables = lookup.get(family[:3], {})
    make = predict(tables.get("make", {}), family)
    model = predict(tables.get("model", {}), family)
    if allowed is not None and bucket(model) not in allowed:
        model = ((None, None, None), None)
    return [make, model]


class Masks:
    def __init__(self, root, strict=False):
        self.lookup = load_rules(root / "adaptive.db")
        config = json.loads((root / "policy.json").read_text())
        self.families = set((root / "families.txt").read_text().splitlines())
        self.allowed = set(config["allowed"]) if strict else None
        self.calibration = config["calibration"]

    def decode(self, family):
        from .offline import field

        results = {}
        for k, pred in zip(("make", "model"), infer(self.lookup, family, self.allowed)):
            (value, n, share), mask = pred
            if value is None:
                results[k] = field()
                continue
            out = field(
                value, "UA-MVS R12 positions 123" + mask, support=n, share=share
            )
            group_key = ("seen/" if family in self.families else "novel/") + bucket(
                pred
            )
            group = self.calibration[k].get(group_key)
            if group and group["n"] >= 200:
                out.update(
                    confidence=group["correct"] / group["n"],
                    calibration_n=group["n"],
                    calibration_group=group_key,
                )
            results[k] = out
        return results
