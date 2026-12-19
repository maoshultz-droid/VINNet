"""Bounded viewer audit; first rows are not a representative random sample."""
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import polars as pl
from research.profile import profile_dataset

def get(endpoint, **params):
    url = "https://datasets-server.huggingface.co/" + endpoint + "?" + urlencode(params)
    for attempt in range(4):
        try:
            with urlopen(url, timeout=60) as response:
                return json.load(response)
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)

def main():
    source = sys.argv[1]
    registry = json.loads(Path("research/sources.json").read_text())
    repo = next(s["dataset_id"] for s in registry if s["id"] == source)
    splits = get("splits", dataset=repo)["splits"]
    split = next((s for s in splits if s["split"] == "train"), splits[0])
    params = {k: split[k] for k in ("dataset", "config", "split")}
    rows = []
    for offset in range(0, 10000, 100):
        batch = get("rows", **params, offset=offset, length=100)["rows"]
        rows.extend(item["row"] for item in batch)
        if len(batch) < 100:
            break
    if not rows:
        raise RuntimeError("No rows returned")
    # Keep only scalar columns; raw rows stay on ephemeral runner.
    clean = [{k: str(v) if v is not None else None for k,v in row.items()
              if not isinstance(v, (list, dict))} for row in rows]
    temp = Path("data/staging") / (source + ".parquet")
    temp.parent.mkdir(parents=True, exist_ok=True)
    pl.from_dicts(clean, infer_schema_length=None).write_parquet(temp)
    report = profile_dataset(temp)
    report.update(source=source, dataset=repo, config=params["config"],
                  split=params["split"], sampling="first up to 10000 rows; nonrandom")
    target = Path("data/reports") / (source + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    temp.unlink()
    print("Aggregate report written:", target)

if __name__ == "__main__":
    main()
