"""Record once before evaluation. Refuse drift on replay."""

import json
from pathlib import Path
from .ranker_v07 import sha

LOCK = Path("research/reports/data/v23-lock.json")
ROOT = Path("data/processed")


def snapshot():
    files = ["v07/" + s for s in ("train.parquet", "fit.parquet", "split.json")]
    for version in ("v08", "v09"):
        files.extend(
            version + "/" + s for s in ("catboost.pkl", "policy.json", "masks.pkl")
        )
    for version in ("v21", "v22"):
        files.extend(
            version + "/" + s for s in ("family.cbm", "policy.json", "catalog.json")
        )
    files.append("v22/explore.json")
    paths = [ROOT / f for f in files] + [Path("research/reports/R10-archives.json")]
    paths.extend(
        Path("research") / (s + ".py")
        for s in (
            "family_v21",
            "family_v22",
            "rank_v20",
            "ranker_v07",
            "year_v13",
            "rolling_v09",
            "hybrid_v08",
            "decode_v08",
            "decode_v09",
            "eval_v20",
            "eval_v21",
            "cohorts",
        )
    )
    return dict(
        artifacts={str(p): sha(p) for p in paths},
        source_commit="5dc93f744d0eac0257521ee8c0901fa3e4ce6240",
        cohort="UA July-August 2026, R10 pinned snapshots, exclude prior VINs through June, exclude mixed segments",
        primary="v22 standalone, coverage >=80% and precision >=97% on evaluable family answers. No tuning.",
        secondary="v18 exact and projected, v21 augmented rescored, v22 default and both pooled settings. Same v22 family labels. NZ stays sealed.",
    )


def verify():
    if json.loads(LOCK.read_text()) != snapshot():
        raise ValueError("Frozen inputs changed")


if __name__ == "__main__":
    with LOCK.open("x") as f:
        json.dump(snapshot(), f, indent=2)
        f.write("\n")
