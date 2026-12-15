"""Explicit opt-in dataset download (never invoked automatically).

Examples:
  python -m research.download carscom_hf
  python -m research.download drom_hf
  python -m research.download craigslist_kaggle
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SOURCES = json.loads((ROOT / "research" / "sources.json").read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=[s["id"] for s in SOURCES if s["host"] != "government"])
    parser.add_argument("--directory", type=Path, default=ROOT / "data" / "raw")
    args = parser.parse_args()
    source = next(s for s in SOURCES if s["id"] == args.source)
    target = args.directory / args.source
    target.mkdir(parents=True, exist_ok=True)

    if source["host"] == "huggingface":
        from huggingface_hub import snapshot_download

        snapshot_download(
            repo_id=source["dataset_id"],
            repo_type="dataset",
            local_dir=str(target),
            allow_patterns=["*.parquet", "*.csv", "*.csv.gz", "*.jsonl", "*.md", "*.txt"],
        )
    elif source["host"] == "kaggle":
        import kagglehub

        downloaded = kagglehub.dataset_download(source["dataset_id"])
        print(f"Kaggle cache directory: {downloaded}")
        print("Profile a file directly from that directory; do not commit raw data.")
    print(f"Source: {source['url']}")
    print("Before using data to train/distribute, review rights and provenance.")


if __name__ == "__main__":
    main()
